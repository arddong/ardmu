# arddong 아드뮤(ArdMusic) 재생 엔진 = Pulse v7 pulse_core 에서 pygame·librosa 를 뺀 사본
"""
Pulse Next — Core
AudioEngine / Track / PlaylistManager / ffmpeg 변환
"""
import hashlib
import json
import logging
import logging.handlers
import os
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, asdict
from pathlib import Path


AUDIO_EXTS = {'.mp3', '.wav', '.ogg', '.flac', '.m4a', '.aac', '.webm'}
NEEDS_CONV  = {'.m4a', '.aac', '.webm'}

def data_dir(default: Path) -> Path:
    """맥 설치판(.app) 안은 DMG 에서 켜면 읽기 전용 = 사용자 Application Support 로. 그 밖은 그대로."""
    if os.environ.get('PULSE_STORE'):          # 설치 폴더에 못 쓰는 PC = pulse_app 이 고른 사용자 폴더 (10-26)
        return Path(os.environ['PULSE_STORE'])
    if sys.platform == 'darwin' and getattr(sys, 'frozen', False):
        return Path.home() / 'Library' / 'Application Support' / 'Pulse'
    return default


BASE_DIR    = Path(__file__).parent
STORAGE     = data_dir(BASE_DIR / 'storage')
AUDIO_DIR   = STORAGE / 'audio'
EMG_DIR     = STORAGE / 'emergency'
PL_DIR      = STORAGE / 'playlists'
CACHE_DIR     = STORAGE / 'cache'
LOGS_DIR      = STORAGE / 'logs'
SEEKCACHE_DIR = STORAGE / 'seekcache'
LAST_PL       = PL_DIR / '_last.json'
AUTOSAVE_F  = PL_DIR / 'autosave.json'
SITUATION_F = STORAGE / 'situations.json'

for _d in (AUDIO_DIR, EMG_DIR, PL_DIR, CACHE_DIR, LOGS_DIR, SEEKCACHE_DIR):
    _d.mkdir(parents=True, exist_ok=True)


# ─────────────────────────────────────────────────────────────────
# 로거
# ─────────────────────────────────────────────────────────────────
def setup_logger() -> logging.Logger:
    logger = logging.getLogger('pulse')
    if logger.handlers:
        return logger
    logger.setLevel(logging.DEBUG)
    try:
        fh = logging.handlers.RotatingFileHandler(
            LOGS_DIR / 'session.log',
            maxBytes=5 * 1024 * 1024,
            backupCount=3,
            encoding='utf-8',
        )
        fh.setFormatter(logging.Formatter(
            '%(asctime)s [%(levelname)-7s] %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S',
        ))
        logger.addHandler(fh)
    except Exception:
        logger.addHandler(logging.NullHandler())
    return logger


# ─────────────────────────────────────────────────────────────────
# 캐시 정리
# ─────────────────────────────────────────────────────────────────
def cleanup_old_cache(current_path: str = '', max_age_days: int = 7) -> int:
    """오래된 캐시 mp3 제거. 현재 재생 파일 보호. 삭제 건수 반환."""
    now = time.time()
    removed = 0
    try:
        for f in CACHE_DIR.glob('*.mp3'):
            if str(f) == current_path:
                continue
            try:
                if (now - f.stat().st_mtime) / 86400 > max_age_days:
                    f.unlink()
                    removed += 1
            except Exception:
                pass
    except Exception:
        pass
    return removed


# ─────────────────────────────────────────────────────────────────
# ffmpeg 탐색 / m4a 변환
# ─────────────────────────────────────────────────────────────────
def find_ffmpeg() -> str | None:
    ff = shutil.which('ffmpeg')
    if ff:
        return ff
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def ensure_ffmpeg() -> str | None:
    ff = find_ffmpeg()
    if ff:
        return ff
    try:
        subprocess.check_call(
            [sys.executable, '-m', 'pip', 'install', 'imageio-ffmpeg', '-q'],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def cached_mp3_path(src: str) -> Path:
    """원본 경로 → CACHE_DIR 내 고유 mp3 경로 (경로 MD5 8자 해시로 충돌 방지)."""
    import hashlib
    h = hashlib.md5(str(Path(src).resolve()).encode('utf-8')).hexdigest()[:8]
    return CACHE_DIR / f'{Path(src).stem}_{h}.mp3'


# 소리 파일 형식 — soundfile 이 바로·정확히 여는 것만 그대로 튼다 (2026-10-25 점검 #2·#7)
NATIVE_EXTS = {'.wav', '.flac', '.aif', '.aiff', '.ogg', '.oga'}
# Pulse 가 받는 소리·영상 파일 (영상은 소리만 꺼낸다)
AUDIO_EXTS_ALL = NATIVE_EXTS | {'.mp3', '.m4a', '.aac', '.wma', '.opus', '.mp2', '.ac3', '.amr', '.webm',
                                '.mp4', '.mov', '.mkv', '.avi', '.3gp', '.m4v', '.wmv', '.caf', '.alac', '.ape', '.wv'}


def decoded_cache_path(src: str) -> Path:
    """원본(경로·크기·수정시각)마다 하나인 WAV 사본 경로."""
    st = Path(src).stat()
    h = hashlib.md5(f'{Path(src).resolve()}|{st.st_size}|{int(st.st_mtime)}'.encode('utf-8')).hexdigest()[:10]
    return CACHE_DIR / f'{Path(src).stem[:40]}_{h}.wav'


def decode_to_wav(src: str, timeout_sec: int = 600) -> str | None:
    """ffmpeg 로 처음부터 끝까지 디코딩한 16bit WAV 사본 (MP3 VBR 도 실제 길이 그대로). 이미 있으면 바로."""
    try:
        dst = decoded_cache_path(src)
    except OSError:
        return None
    if dst.exists() and dst.stat().st_size > 1024:
        return str(dst)
    ff = find_ffmpeg()
    if not ff:
        return None
    tmp = dst.with_suffix('.part.wav')
    try:
        # -ac 2 = 5.1 등 다채널도 스테레오로 (스테레오 장치는 6채널 스트림을 못 연다, 2026-10-25 형식 시험)
        r = subprocess.run([ff, '-nostdin', '-v', 'error', '-y', '-i', src, '-vn', '-map', '0:a:0',
                            '-ac', '2', '-acodec', 'pcm_s16le', str(tmp)],
                           capture_output=True, timeout=timeout_sec,
                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if r.returncode == 0 and tmp.exists() and tmp.stat().st_size > 1024:
            os.replace(tmp, dst)
            return str(dst)
        logging.warning(f"디코딩 실패 {src}: {r.stderr.decode('utf-8', 'replace')[-200:]}")
    except Exception as e:
        logging.warning(f"디코딩 실패 {src}: {e}")
    try:
        tmp.unlink()
    except OSError:
        pass
    return None


def playable_path(src: str, convert: bool = True) -> str | None:
    """실제로 열 경로. 바로 열리는 형식 = 원본, 그 밖 = WAV 사본 (없으면 convert=True 일 때 지금 만든다)."""
    if Path(src).suffix.lower() in NATIVE_EXTS:
        try:
            import soundfile as _sf
            if _sf.info(src).channels <= 2:
                return src
        except Exception:
            pass                       # 이상한 wav(코덱 등) = 아래에서 사본으로
    try:
        c = decoded_cache_path(src)
    except OSError:
        return None
    if c.exists() and c.stat().st_size > 1024:
        return str(c)
    if not convert:
        return None
    with _DEC_G:                                   # 같은 곡을 두 줄기가 함께 풀면 이름 바꾸기가 부딪힌다 (WinError 32)
        lk = _DEC_LOCKS.setdefault(str(c), threading.Lock())
    with lk:
        if c.exists() and c.stat().st_size > 1024:
            return str(c)
        return decode_to_wav(src)


_DEC_G, _DEC_LOCKS = threading.Lock(), {}


def convert_to_cache(src: str, ffmpeg: str, timeout_sec: int = 900) -> str | None:
    """src → CACHE_DIR/*.mp3.  캐시 hit 시 즉시 반환, 실패/timeout 시 None.
    broken 캐시(size<1KB) 자동 삭제. timeout_sec 초과 시 프로세스 강제 kill."""
    dst = cached_mp3_path(src)
    if dst.exists():
        if dst.stat().st_size < 1024:
            try: dst.unlink()
            except Exception: pass
        else:
            return str(dst)

    t0   = time.time()
    proc = None
    try:
        proc = subprocess.Popen(
            [ffmpeg, '-i', src, '-codec:a', 'libmp3lame', '-q:a', '2', str(dst), '-y'],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        try:
            proc.wait(timeout=timeout_sec)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            _cleanup_dst(dst)
            return None   # 호출자가 timeout 여부 로그 처리

        elapsed = time.time() - t0
        if proc.returncode == 0 and dst.exists() and dst.stat().st_size >= 1024:
            return str(dst)
        _cleanup_dst(dst)
        return None
    except Exception:
        if proc:
            try: proc.kill(); proc.wait()
            except Exception: pass
        _cleanup_dst(dst)
        return None


def _cleanup_dst(dst: Path):
    try:
        if dst.exists(): dst.unlink()
    except Exception: pass


# ─────────────────────────────────────────────────────────────────
# ffmpeg seek cache — deep seek 시 UI block 없이 즉시 재생
# ─────────────────────────────────────────────────────────────────
def _seek_hash(src: str) -> str:
    import hashlib
    return hashlib.md5(str(Path(src).resolve()).encode('utf-8')).hexdigest()[:8]


def seek_cache_path(src: str, pos_int: int) -> Path:
    """seek cache 경로: SEEKCACHE_DIR/{stem}_{hash8}_{pos_int:06d}.mp3"""
    return SEEKCACHE_DIR / f'{Path(src).stem}_{_seek_hash(src)}_{pos_int:06d}.mp3'


def make_seek_cache(src: str, pos_sec: float, ffmpeg: str,
                    t_sec: int = 120, timeout_sec: int = 30) -> str | None:
    """ffmpeg fast seek로 seek cache mp3 생성. 캐시 hit 시 즉시 반환."""
    pos_int = int(pos_sec)
    dst = seek_cache_path(src, pos_int)
    if dst.exists() and dst.stat().st_size >= 1024:
        return str(dst)
    proc = None
    try:
        # MP3 소스: stream copy로 재인코딩 없이 즉시 생성 (~0.2s)
        # 다른 포맷: libmp3lame 인코딩
        src_ext = Path(src).suffix.lower()
        codec_args = (['-codec:a', 'copy']
                      if src_ext == '.mp3'
                      else ['-codec:a', 'libmp3lame', '-q:a', '4'])
        proc = subprocess.Popen(
            [ffmpeg, '-ss', str(pos_int), '-i', src,
             '-t', str(t_sec)] + codec_args + [str(dst), '-y'],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        try:
            proc.wait(timeout=timeout_sec)
        except subprocess.TimeoutExpired:
            proc.kill(); proc.wait(); _cleanup_dst(dst); return None
        if proc.returncode == 0 and dst.exists() and dst.stat().st_size >= 1024:
            return str(dst)
        _cleanup_dst(dst)
        return None
    except Exception:
        if proc:
            try: proc.kill(); proc.wait()
            except Exception: pass
        _cleanup_dst(dst)
        return None


def cleanup_old_seek_caches(src: str, keep_path: str = ''):
    """해당 원본 파일의 seek cache 전체 삭제. keep_path 파일은 보존."""
    h = _seek_hash(src)
    stem = Path(src).stem
    keep = str(Path(keep_path).resolve()) if keep_path else ''
    try:
        for f in SEEKCACHE_DIR.glob(f'{stem}_{h}_*.mp3'):
            if keep and str(f.resolve()) == keep:
                continue
            try: f.unlink()
            except Exception: pass
    except Exception:
        pass


def convert_to_mp3(src: str, ffmpeg: str) -> str | None:
    dst = Path(src).with_suffix('.mp3')
    if dst.exists():
        return str(dst)
    try:
        r = subprocess.run(
            [ffmpeg, '-i', src, '-codec:a', 'libmp3lame', '-q:a', '2', str(dst), '-y'],
            capture_output=True, timeout=180,
        )
        return str(dst) if r.returncode == 0 and dst.exists() else None
    except Exception:
        return None


# ─────────────────────────────────────────────────────────────────
# Track
# ─────────────────────────────────────────────────────────────────
@dataclass
class Track:
    path: str
    title:    str   = ''
    duration: float = 0.0
    artist:   str   = ''
    album:    str   = ''
    bpm:      float = 0.0
    key:      str   = ''
    rating:   int   = 0      # 0~5
    bitrate:  int   = 0      # kbps
    sample_rate: int = 0     # Hz
    channels: int   = 0
    file_size: int  = 0      # bytes
    added:    str   = ''     # YYYY-MM-DD HH:MM
    genre:    str   = ''     # 장르 (Arena 비주얼 매핑용)
    year:     str   = ''     # 발매 연도

    def __post_init__(self):
        if not self.title:
            self.title = Path(self.path).stem
        if not self.added:
            self.added = time.strftime('%Y-%m-%d %H:%M')
        if not self.file_size:
            try:
                self.file_size = Path(self.path).stat().st_size
            except Exception:
                pass
        if not self.duration or not self.bitrate:
            try:
                from mutagen import File as MFile
                f = MFile(self.path)
                # `if f:` 는 안 된다 = 태그 없는 WAV 는 길이(태그 수) 0 이라 거짓 → 곡 길이 0 → 진행바·남은 시간·전체 시간·눌러 이동이
                #   전부 멈췄다 (2026-10-25 arddong "시간은 흐르는데 진행표가 안 흘러가고 남은 시간과 전체 시간을 알 수 없다")
                if f is not None:
                    if not self.duration:
                        self.duration = float(f.info.length)
                    if not self.bitrate and hasattr(f.info, 'bitrate'):
                        self.bitrate = int(f.info.bitrate // 1000)
                    if not self.sample_rate and hasattr(f.info, 'sample_rate'):
                        self.sample_rate = int(f.info.sample_rate)
                    if not self.channels and hasattr(f.info, 'channels'):
                        self.channels = int(f.info.channels)
                    # ID3 태그에서 아티스트/앨범 추출
                    tags = f.tags
                    if tags:
                        if not self.artist:
                            for k in ('TPE1', 'artist', 'Author', '©ART'):
                                v = tags.get(k)
                                if v:
                                    self.artist = str(v[0]) if hasattr(v, '__iter__') and not isinstance(v, str) else str(v)
                                    break
                        if not self.album:
                            for k in ('TALB', 'album', '©alb'):
                                v = tags.get(k)
                                if v:
                                    self.album = str(v[0]) if hasattr(v, '__iter__') and not isinstance(v, str) else str(v)
                                    break
                        if not self.genre:
                            for k in ('TCON', 'genre', '©gen'):
                                v = tags.get(k)
                                if v:
                                    self.genre = str(v[0]) if hasattr(v, '__iter__') and not isinstance(v, str) else str(v)
                                    break
                        if not self.year:
                            for k in ('TDRC', 'TYER', 'date', '©day'):
                                v = tags.get(k)
                                if v:
                                    self.year = str(v[0])[:4] if hasattr(v, '__iter__') and not isinstance(v, str) else str(v)[:4]
                                    break
            except Exception:
                pass


# ─────────────────────────────────────────────────────────────────
# AudioEngine
# ─────────────────────────────────────────────────────────────────
# v3 sounddevice 엔진 의존성
import sounddevice as sd
import soundfile as sf
import numpy as np
import platform
import os as _os
_TEST_SILENT = _os.environ.get('PULSE_TEST_SILENT') == '1'   # 시험 스크립트만 켠다 (Pulse 본체는 안 켠다)


class AudioEngine:
    """
    sounddevice와 링 버퍼를 기반으로 하는 고성능 오디오 엔진.
    백그라운드 스레드에서 청크 단위 디코딩을 수행하여 끊김 없는 재생을 지원합니다.
    """

    def __init__(self, buffer_seconds: int = 4):
        # Windows WASAPI 우선 — 기본 디바이스를 WASAPI hostapi 기본 출력으로 설정
        # (extra_settings에 문자열 X — WasapiSettings 객체만 가능, 여기선 미사용)
        if platform.system() == "Windows":
            try:
                apis = sd.query_hostapis()
                wasapi_idx = next((i for i, a in enumerate(apis) if 'WASAPI' in a.get('name', '')), None)
                if wasapi_idx is not None:
                    default_out = apis[wasapi_idx].get('default_output_device', -1)
                    if default_out >= 0:
                        sd.default.device = (sd.default.device[0], default_out)
                        logging.info(f"WASAPI 기본 출력으로 설정: device={default_out}")
            except Exception as e:
                logging.warning(f"WASAPI 설정 실패 (계속 진행): {e}")

        # --- 상태 변수 ---
        self._stream = None
        self._current_path: str = ""
        self._samplerate: int = 44100
        self._channels: int = 2
        self._total_samples: int = 0
        self._device_index: int = sd.default.device[1] # 기본 출력 장치

        # --- 재생 상태 플래그 ---
        self._is_playing: bool = False
        self._is_paused: bool = False
        self._end_of_stream_flag = threading.Event()

        # --- 링 버퍼 관련 ---
        self._buffer_seconds = buffer_seconds
        self._ring_buffer: np.ndarray = np.array([], dtype=np.float32)
        self._read_pos: int = 0
        self._write_pos: int = 0
        self._played_samples: int = 0   # 누적 재생 샘플 수 (position 계산용 — read_pos는 ring buffer 인덱스라 부정확)
        self._buffer_lock = threading.Lock()

        # --- 스레딩 관련 ---
        self._decoder_thread = None
        self._stop_event = threading.Event()
        self._seek_request_sample = -1  # -1은 seek 요청 없음을 의미
        # STOP 램프 (stop() 이 켜고 콜백이 0 까지 내린다)
        self._mute_req = False
        self.meter = (0.0, 0.0)      # 아드뮤 레벨미터 = 지금 스피커로 나가는 L·R RMS (0..1, 볼륨 뒤)
        self.scope = np.zeros(4096, np.float32)   # 아드뮤 스펙트럼 = 최근에 나간 소리 (모노, 볼륨 뒤)
        self.scope2 = np.zeros((4096, 2), np.float32)   # 같은 소리 두 채널 그대로 = 지금 LUFS 를 잰다
        self._ramp_len = 1
        self._ramp_left = 0
        self._muted_evt = threading.Event()

        # --- 볼륨 및 페이드 관련 ---
        self._volume: float = 1.0
        self._fader_thread = None
        self._fader_lock = threading.Lock()

    # --- Public Interface (기존 인터페이스 유지) ---

    def load_and_play(self, path: str, loops: int = 0, start: float = 0.0) -> bool:
        """오디오 파일을 로드하고 즉시 재생을 시작합니다."""
        self._fade_gen = getattr(self, '_fade_gen', 0) + 1   # 앞 곡에서 돌던 페이드가 새 곡 크기를 건드리지 않게
        if self._is_playing:
            self.stop()

        try:
            # 1. 바로 열리는 형식(wav·flac·ogg·aiff)은 그대로, 나머지(mp3·m4a·aac·wma·opus·영상 속 소리…)는 디코딩한 WAV 사본으로
            #    = MP3 VBR 길이 오류로 중간에 끊기던 것 · m4a 를 GO 때 통째 디코딩해 화면이 멈추던 것 (2026-10-25 점검 #2·#7)
            open_path = playable_path(path)
            file_handle = sf.SoundFile(open_path or path)
            logging.info(f"'{path}' 파일을 soundfile으로 열었습니다." + (f" (사본 {Path(open_path).name})" if open_path and open_path != path else ''))
        except Exception as e_sf:
            logging.warning(f"soundfile으로 '{path}' 열기 실패: {e_sf}. ffmpeg 사본으로 재시도합니다.")
            alt = decode_to_wav(path) if Path(path).exists() and Path(path).stat().st_size > 0 else None
            try:
                if not alt:
                    raise RuntimeError('사본 못 만듦 (0바이트·깨진 파일)')
                file_handle = sf.SoundFile(alt)
                logging.info(f"'{path}' = ffmpeg 사본으로 열었습니다.")
            except Exception as e_ff:
                logging.error(f"'{path}' 열기 실패: {e_ff}")
                return False

        self._current_path = path
        self._loops = loops   # -1 = 무한 반복 (비상 BGM). 전에는 받기만 하고 안 썼다 → 비상 BGM 이 한 번 돌고 멈췄다
        self._samplerate = file_handle.samplerate
        self._channels = file_handle.channels
        self._total_samples = file_handle.frames

        # 링 버퍼 초기화 (4~8초 분량)
        buffer_size = self._samplerate * self._buffer_seconds
        self._ring_buffer = np.zeros((buffer_size, self._channels), dtype=np.float32)
        self._read_pos = 0
        self._write_pos = 0
        self._played_samples = int(start * self._samplerate)  # seek 시작 위치 반영

        # 상태 초기화
        self._stop_event.clear()
        self._end_of_stream_flag.clear()
        self._is_paused = False
        self._seek_request_sample = int(start * self._samplerate)

        # 디코딩 스레드 시작
        self._decoder_thread = threading.Thread(target=self._decoder_loop, args=(file_handle,), daemon=True)
        self._decoder_thread.start()

        # 오디오 스트림 시작 — WASAPI auto_convert로 sample rate mismatch 자동 처리
        try:
            extra = None
            try:
                # 디바이스가 WASAPI hostapi에 속하면 auto_convert 활성화
                dev_info = sd.query_devices(self._device_index)
                api = sd.query_hostapis(dev_info['hostapi']).get('name', '')
                if 'WASAPI' in api:
                    extra = sd.WasapiSettings(auto_convert=True)
            except Exception:
                pass
            self._stream = sd.OutputStream(
                samplerate=self._samplerate,
                channels=self._channels,
                device=self._device_index,
                callback=self._callback,
                dtype='float32',
                extra_settings=extra,
            )
            self._stream.start()
            self._is_playing = True
            logging.info(f"재생 시작: {path} (장치: {self._device_index}, sr={self._samplerate}, auto_convert={extra is not None})")
            return True
        except Exception as e:
            logging.error(f"OutputStream 생성 실패 (1차): {e}")
            # fallback — extra_settings 없이 + device default rate
            try:
                dev_info = sd.query_devices(self._device_index)
                fallback_sr = int(dev_info.get('default_samplerate', 48000))
                logging.info(f"fallback OutputStream sr={fallback_sr}")
                # 파일 rate 가 장치와 다르면 이 길로는 못 튼다 (전엔 없는 self._buffer 를 건드려 오류, 2026-10-25 점검 #9)
                #   = 실패로 돌려 「재생 실패」 알림이 뜨게. 보통은 위 WASAPI auto_convert 가 rate 를 맞춘다
                if fallback_sr != self._samplerate:
                    raise RuntimeError(f'장치 rate {fallback_sr} ≠ 파일 rate {self._samplerate}')
                self._stream = sd.OutputStream(
                    samplerate=fallback_sr,
                    channels=self._channels,
                    device=self._device_index,
                    callback=self._callback,
                    dtype='float32',
                )
                self._stream.start()
                self._is_playing = True
                logging.info(f"재생 시작 (fallback): {path}")
                return True
            except Exception as e2:
                logging.error(f"OutputStream 생성 실패 (2차): {e2}")
                self.stop()
                return False

    def load_seek_cache(self, cache_path, original_path, offset, loops=0) -> bool:
        logging.warning("load_seek_cache 기능은 현재 구현되지 않았습니다.")
        # 이 기능은 복잡한 캐시 파일 파싱이 필요하므로 별도 구현이 필요합니다.
        # 현재는 단순히 원본 파일을 재생하는 것으로 대체할 수 있습니다.
        return self.load_and_play(original_path, loops, start=offset)

    def seek(self, seconds: float) -> bool:
        """재생 위치를 초 단위로 이동합니다."""
        if not self._is_playing:
            return False

        sample_position = int(seconds * self._samplerate)
        # 곡 끝 몇 초 = 디코더가 이미 끝까지 읽고 빠져 탐색 요청을 받을 쪽이 없다 → 그 자리부터 다시 연다
        #   (전엔 화면 위치만 바뀌고 소리는 그대로 끝났다 · 끝부분 후렴 다시 틀기, 2026-10-25 점검 #16)
        if (0 <= sample_position < self._total_samples and self._current_path
                and not (self._decoder_thread and self._decoder_thread.is_alive())):
            vol, loops, paused = float(self._volume), getattr(self, '_loops', 0), self._is_paused
            if self.load_and_play(self._current_path, loops=loops, start=seconds):
                self.set_volume(vol)
                if paused:
                    self.pause()
                return True
            return False
        if 0 <= sample_position < self._total_samples:
            self._seek_request_sample = sample_position
            self._played_samples = sample_position  # position 즉시 반영 (디코더 처리 전 UI 갱신용)
            logging.info(f"{seconds:.2f}초로 이동 요청.")
            return True
        return False

    def stop(self):
        """재생을 완전히 중지하고 모든 리소스를 해제합니다."""
        if not self._is_playing and not self._stream:
            return

        logging.info("재생 중지 요청.")
        # STOP = 5ms 만에 0 으로 내린 뒤 끈다 (10-28 짚·잼 9차 설계 · 잼 = 「툭 끊으면 PA 에서 '퍽' 소리」)
        #   콜백이 다음 블록부터 램프를 건다. 그 블록이 나갈 때까지만 기다린다(최대 40ms). 일시정지 중이면 이미 무음
        if (self._stream and self._is_playing and not self._is_paused
                and threading.current_thread() is not self._fader_thread):
            self._ramp_len = max(1, int(self._samplerate * 0.005))
            self._ramp_left = self._ramp_len
            self._muted_evt.clear()
            self._mute_req = True
            self._muted_evt.wait(0.04)
        self._is_playing = False
        self._is_paused = False
        self._stop_event.set() # 디코더 스레드에 종료 신호

        # 페이드아웃이 끝나며 fader 스레드 자신이 stop() 을 부르면 자기 join = RuntimeError
        # → 스트림이 안 닫힌 채 남아 다음 곡과 같은 링버퍼를 같이 읽었다 (2026-10-25)
        if (self._fader_thread and self._fader_thread.is_alive()
                and self._fader_thread is not threading.current_thread()):
            self._fader_thread.join(timeout=0.1)

        if self._stream:
            self._stream.stop()
            self._stream.close()
            self._stream = None
        
        if self._decoder_thread and self._decoder_thread.is_alive():
            self._decoder_thread.join(timeout=1.0) # 스레드가 종료될 때까지 대기

        # 상태 초기화
        self._mute_req = False
        self._current_path = ""
        self._total_samples = 0
        self._read_pos = 0
        self._write_pos = 0
        self._played_samples = 0

    def pause(self):
        """재생을 일시 정지합니다."""
        if self._is_playing and not self._is_paused:
            self._is_paused = True
            self._stream.stop()
            logging.info("일시 정지.")

    def resume(self):
        """일시 정지된 재생을 재개합니다."""
        if self._is_playing and self._is_paused:
            self._is_paused = False
            self._stream.start()
            logging.info("재생 재개.")

    def is_busy(self) -> bool:
        """엔진이 재생 중(일시 정지 포함)인지 확인합니다."""
        if self._end_of_stream_flag.is_set():
            # 곡이 끝났으면, 내부적으로 stop()을 호출하여 정리하고 False 반환
            # 이는 외부의 자동 다음 곡 로직을 안전하게 트리거함
            self.stop()
            return False
        # 추가 EOS 감지 = 디코더 종료 + ring buffer 비었으면 = 곡 끝 (= mp3 frames 부정확 대비, 2026-06-04)
        # 이유: mp3는 file_handle.frames가 실제와 다를 수 있어 callback의 `_played_samples >= _total_samples` 조건이 발동 안 함
        if self._is_playing and self._decoder_thread and not self._decoder_thread.is_alive():
            try:
                with self._buffer_lock:
                    available = (self._write_pos - self._read_pos) % self._ring_buffer.shape[0]
                if available == 0:
                    logging.info("곡 재생 완료 (is_busy EOS detect)")
                    self._end_of_stream_flag.set()
                    self.stop()
                    return False
            except Exception:
                pass
        return self._is_playing

    @property
    def is_paused(self) -> bool:
        """일시 정지 상태인지 확인합니다."""
        return self._is_paused

    def position(self) -> float:
        """현재 재생 위치를 초 단위로 반환합니다.
        read_pos는 ring buffer 인덱스(0~buffer_size)라 곡 전체 위치 표현 불가 → 누적 played_samples 사용."""
        if not self._is_playing or self._samplerate <= 0:
            return 0.0
        return self._played_samples / self._samplerate

    def set_volume(self, v: float):
        """볼륨을 0.0에서 1.0 사이 값으로 설정합니다."""
        self._volume = np.clip(v, 0.0, 4.0)   # 아드뮤 = 조용한 곡은 +12dB 까지 올린다 (넘침은 콜백이 자른다)

    def fade_in(self, ms: int):
        """지정된 시간(ms) 동안 볼륨을 0에서 현재 설정된 값으로 올립니다."""
        # 목표 = 지금 정해 둔 크기 그대로. 0(음소거·슬라이더 0)이면 0 으로 둔다
        #   (전엔 0 이면 1.0 으로 올려 음소거 뒤 GO 가 최대 크기로 나갔다, 2026-10-25 점검 #4)
        target_volume = float(self._volume)
        self.set_volume(0.0)
        if target_volume > 0:
            self._start_fader(ms, target_volume)
        else:
            self._fade_gen = getattr(self, '_fade_gen', 0) + 1   # 돌던 페이드 멈춤

    def fade_out(self, ms: int, and_stop: bool = True):
        """지정된 시간(ms) 동안 볼륨을 0으로 내립니다."""
        self._start_fader(ms, 0.0, and_stop)

    # _current_path는 일반 attribute (property X — 같은 이름 충돌)

    # --- 신규 Public Interface ---

    def recover_output(self) -> dict:
        """소리 장치가 빠지거나 바뀌어 재생이 멈췄을 때 = 장치 목록을 새로 읽고 윈도우 기본 출력으로 그 자리부터 다시.
        (전엔 USB 오디오를 뽑으면 위치가 멈춘 채 「재생 중」으로 남고, 다시 꽂아도 목록에 안 보였다, 2026-10-25 점검 #8)"""
        path, pos, loops = self._current_path, self.position(), getattr(self, '_loops', 0)
        vol, paused = float(self._volume), self._is_paused
        try:
            self.stop()
        except Exception:
            pass
        try:
            sd._terminate(); sd._initialize()             # PortAudio 장치 목록 새로
        except Exception as e:
            logging.warning(f"장치 목록 새로 읽기 실패: {e}")
        name = ''
        try:
            apis = sd.query_hostapis()
            w = next((i for i, a in enumerate(apis) if 'WASAPI' in a.get('name', '')), None)
            dev = apis[w].get('default_output_device', -1) if w is not None else -1
            self._device_index = dev if dev >= 0 else None
            name = sd.query_devices(self._device_index)['name'] if self._device_index is not None else '기본'
        except Exception:
            self._device_index = None
        ok = bool(path) and self.load_and_play(path, loops=loops, start=pos)
        if ok:
            self.set_volume(vol)
            if paused:
                self.pause()
        return {'ok': ok, 'device': name, 'position': pos}

    def set_output_device(self, device_index: int) -> dict:
        """출력 장치를 변경합니다.
        반환 키: ok / device (frontend 호환). success / device_name 도 같이 줘서 옛 호출자 안전."""
        try:
            device_info = sd.query_devices(device_index)
            if device_info['max_output_channels'] == 0:
                raise ValueError("선택한 장치는 출력 장치가 아닙니다.")
        except (ValueError, sd.PortAudioError) as e:
            logging.error(f"잘못된 장치 인덱스 {device_index}: {e}")
            return {'ok': False, 'success': False, 'error': str(e)}

        logging.info(f"출력 장치를 {device_index} ({device_info['name']})로 변경합니다.")

        was_playing = self._is_playing
        was_paused = self._is_paused
        current_pos = self.position()
        current_path = self._current_path

        self.stop() # 기존 스트림 정리

        self._device_index = device_index

        restart_ok = True
        if was_playing and current_path:
            restart_ok = self.load_and_play(current_path, start=current_pos)
            if restart_ok and was_paused:
                self.pause()

        return {
            'ok': restart_ok,
            'success': restart_ok,
            'device': device_info['name'],
            'device_name': device_info['name'],
            'device_index': device_index,
        }

    def list_output_devices(self) -> list:
        """사용 가능한 모든 출력 장치 목록을 반환합니다."""
        devices = sd.query_devices()
        output_devices = []
        for i, device in enumerate(devices):
            if device['max_output_channels'] > 0:
                output_devices.append({'id': i, 'name': device['name']})
        return output_devices

    # --- Private Methods ---

    @staticmethod
    def _copy_with_channel_match(dst: np.ndarray, src: np.ndarray) -> None:
        """채널 mismatch 자동 보정 = stereo↔mono downmix/upmix (2026-06-03 fix).

        - dst, src 같은 채널 → 직접 복사
        - src stereo (n,2) → dst mono (n,1): L+R 평균
        - src mono (n,1) → dst stereo (n,2): 양 채널 복제
        """
        if src.shape[1:] == dst.shape[1:]:
            dst[:] = src
        elif src.ndim == 2 and dst.ndim == 2 and src.shape[1] == 2 and dst.shape[1] == 1:
            # stereo → mono
            dst[:, 0] = src.mean(axis=1)
        elif src.ndim == 2 and dst.ndim == 2 and src.shape[1] == 1 and dst.shape[1] == 2:
            # mono → stereo
            dst[:, 0] = src[:, 0]
            dst[:, 1] = src[:, 0]
        else:
            # fallback = 무음 (= 알 수 없는 채널 구성)
            dst.fill(0)

    def _callback(self, outdata: np.ndarray, frames: int, time, status):
        """sounddevice가 오디오 데이터를 요청할 때 호출되는 콜백 함수."""
        if status:
            logging.warning(f"Stream callback status: {status}")

        with self._buffer_lock:
            available_samples = (self._write_pos - self._read_pos) % self._ring_buffer.shape[0]

            if frames > available_samples:
                # 디코더 종료 + buffer 비었으면 = 곡 끝 (= 무한 underflow + auto-next 멈춤 fix, 2026-06-04)
                decoder_done = not (self._decoder_thread and self._decoder_thread.is_alive())
                if 0 < available_samples and decoder_done:
                    # 곡 끝 자투리(한 블록보다 적게 남음) = 남은 것 내보내고 나머지 0 → 곡 끝 표시
                    #   (전엔 「모자람」으로 보고 0 만 내보내며 영원히 재생 중 → GO 거부·자동 다음 안 됨, 2026-10-25 점검 #1)
                    outdata.fill(0)
                    end = self._read_pos + available_samples
                    if end > self._ring_buffer.shape[0]:
                        p1 = self._ring_buffer.shape[0] - self._read_pos
                        self._copy_with_channel_match(outdata[:p1], self._ring_buffer[self._read_pos:])
                        self._copy_with_channel_match(outdata[p1:available_samples], self._ring_buffer[:available_samples - p1])
                    else:
                        self._copy_with_channel_match(outdata[:available_samples], self._ring_buffer[self._read_pos:end])
                    outdata *= self._volume; np.clip(outdata, -1.0, 1.0, out=outdata)
                    if _TEST_SILENT:
                        outdata.fill(0)
                    self._read_pos = end % self._ring_buffer.shape[0]
                    self._played_samples += available_samples
                    if getattr(self, '_loops', 0) != -1 and not self._end_of_stream_flag.is_set():
                        self._end_of_stream_flag.set()
                        logging.info("곡 재생 완료 (끝 자투리 내보냄)")
                    return
                if available_samples == 0 and decoder_done:
                    if not self._end_of_stream_flag.is_set():
                        self._end_of_stream_flag.set()
                        logging.info("곡 재생 완료 (decoder finished + buffer empty)")
                else:
                    # 진짜 underflow = 디코더가 못 따라잡음 (= 1초 1회만 log)
                    now = time.inputBufferAdcTime if hasattr(time, 'inputBufferAdcTime') else 0
                    if not hasattr(self, '_last_underflow_log') or (now - self._last_underflow_log) > 1.0:
                        logging.warning("Buffer underflow!")
                        self._last_underflow_log = now
                outdata.fill(0)
                return

            # 링 버퍼에서 데이터 읽기 (wrap-around 처리)
            read_end = self._read_pos + frames
            if read_end > self._ring_buffer.shape[0]:
                part1_len = self._ring_buffer.shape[0] - self._read_pos
                part2_len = frames - part1_len
                self._copy_with_channel_match(outdata[:part1_len], self._ring_buffer[self._read_pos:])
                self._copy_with_channel_match(outdata[part1_len:], self._ring_buffer[:part2_len])
            else:
                self._copy_with_channel_match(outdata, self._ring_buffer[self._read_pos:read_end])
            
            # 볼륨 적용
            outdata *= self._volume; np.clip(outdata, -1.0, 1.0, out=outdata)
            if self._mute_req:        # STOP 램프 = 최종 출력에 모든 채널 같은 계수로 · 0 도달 뒤엔 계속 0
                k = min(frames, self._ramp_left)
                if k:
                    outdata[:k] *= ((self._ramp_left - np.arange(k)) / self._ramp_len)[:, None]
                    self._ramp_left -= k
                outdata[k:] = 0
                if self._ramp_left == 0:
                    self._muted_evt.set()
            _r = np.sqrt(np.mean(outdata * outdata, axis=0)) if frames else np.zeros(2)
            self.meter = (float(_r[0]), float(_r[1 if len(_r) > 1 else 0]))
            _m = outdata.mean(axis=1) if outdata.ndim > 1 else outdata
            _n = min(len(_m), len(self.scope))
            self.scope = np.concatenate((self.scope[_n:], _m[-_n:].astype(np.float32)))
            _st = outdata if outdata.ndim > 1 and outdata.shape[1] >= 2 else np.repeat(_m.reshape(-1, 1), 2, axis=1)
            self.scope2 = np.concatenate((self.scope2[_n:], _st[-_n:, :2].astype(np.float32)))
            if _TEST_SILENT:          # 시험 중 = 재생은 그대로 돌고 스피커엔 0 (전엔 시험마다 사인파 「삐삐」가 났다, 2026-10-25 arddong)
                outdata.fill(0)

            self._read_pos = (self._read_pos + frames) % self._ring_buffer.shape[0]
            self._played_samples += frames  # 누적 재생 샘플 (position 계산 기준)

            # 곡의 끝에 도달했는지 확인 — 누적 played_samples 기준 (read_pos는 ring buffer 인덱스라 부정확)
            if (self._total_samples > 0 and self._played_samples >= self._total_samples
                    and getattr(self, '_loops', 0) != -1):
                if not self._end_of_stream_flag.is_set():
                    self._end_of_stream_flag.set()
                    logging.info(f"곡 재생 완료 (played={self._played_samples}/{self._total_samples})")

    def _decoder_loop(self, file_handle: sf.SoundFile):
        """백그라운드에서 오디오 파일을 디코딩하여 링 버퍼에 쓰는 스레드 함수."""
        chunk_size = self._samplerate // 2  # 0.5초 분량의 청크
        try:
            while not self._stop_event.is_set():
                # Seek 요청 처리
                if self._seek_request_sample != -1:
                    with self._buffer_lock:
                        target = self._seek_request_sample
                        logging.info(f"디코더: Seek to sample {target}")
                        file_handle.seek(target)
                        # 버퍼를 비우고 포인터를 재설정
                        self._read_pos = 0
                        self._write_pos = 0
                        self._played_samples = target  # callback이 +=frames 누적할 기준점
                        self._seek_request_sample = -1

                # 버퍼에 충분한 공간이 생길 때까지 대기
                with self._buffer_lock:
                    free_space = (self._read_pos - self._write_pos - 1) % self._ring_buffer.shape[0]
                
                if free_space < chunk_size:
                    time.sleep(0.1)
                    continue

                # 파일에서 데이터 읽기 (= mono 파일도 2D 강제 = ring_buffer shape (N, channels)와 일치)
                # 2026-06-04: PINK NOISE/mono wav 디코더 broadcast 에러 fix
                chunk = file_handle.read(chunk_size, always_2d=True)
                if chunk.shape[0] == 0:
                    if getattr(self, '_loops', 0) == -1:
                        file_handle.seek(0)   # 무한 반복 = 처음으로
                        continue
                    # 파일 끝에 도달
                    logging.info("디코딩 완료 (파일 끝).")
                    break
                
                # 링 버퍼에 데이터 쓰기 (wrap-around 처리)
                with self._buffer_lock:
                    write_end = self._write_pos + chunk.shape[0]
                    if write_end > self._ring_buffer.shape[0]:
                        part1_len = self._ring_buffer.shape[0] - self._write_pos
                        part2_len = chunk.shape[0] - part1_len
                        self._ring_buffer[self._write_pos:] = chunk[:part1_len]
                        self._ring_buffer[:part2_len] = chunk[part1_len:]
                    else:
                        self._ring_buffer[self._write_pos:write_end] = chunk
                    
                    self._write_pos = (self._write_pos + chunk.shape[0]) % self._ring_buffer.shape[0]

        except Exception as e:
            logging.error(f"디코더 스레드에서 오류 발생: {e}")
        finally:
            file_handle.close()
            logging.info("디코더 스레드 종료.")
            # 여기서 EOS 를 세우지 않는다 (2026-10-25). 디코더는 링버퍼(4초)만큼 앞서 끝나므로
            # 여기서 세우면 모든 곡의 마지막 약 3.5초가 잘렸다(8초 곡 → 4.55초 실측).
            # 곡 끝 = 디코더 종료 + 버퍼 비움 → _callback / is_busy 가 잡는다 (mp3 frames 부정확도 거기서 처리).

    def _start_fader(self, ms: int, target_volume: float, and_stop: bool = False):
        """페이드 효과를 위한 스레드를 시작합니다."""
        with self._fader_lock:
            # 새 페이드가 시작되면 돌던 페이드는 손을 뗀다 = 세대 번호
            #   (전엔 둘이 같이 돌아 200ms 에 8번 크기가 오르내렸다 · 페이드인 중 엔터, 2026-10-25 점검 #14)
            self._fade_gen = getattr(self, '_fade_gen', 0) + 1
            self._fader_thread = threading.Thread(
                target=self._fader_loop,
                args=(ms, target_volume, and_stop, self._fade_gen),
                daemon=True
            )
            self._fader_thread.start()

    def _fader_loop(self, ms: int, target_volume: float, and_stop: bool, gen: int = 0):
        """볼륨을 점진적으로 조절하는 스레드 함수."""
        start_volume = self._volume
        duration_s = ms / 1000.0
        start_time = time.monotonic()

        while True:
            if gen and gen != getattr(self, '_fade_gen', 0):
                return                      # 더 새 페이드가 맡았다
            elapsed = time.monotonic() - start_time
            if elapsed >= duration_s:
                break

            # 재생이 중지되면 페이드도 중단
            if not self._is_playing:
                return

            progress = elapsed / duration_s
            # dB 직선 페이드 (MultiPlay 처럼 -60dB 를 바닥으로). 진폭 직선은 끝에서 뚝 떨어지게 들린다
            floor = 10 ** (-60 / 20)
            a, b = max(start_volume, floor), max(target_volume, floor)
            new_volume = a * (b / a) ** progress
            self.set_volume(new_volume)
            time.sleep(0.01) # 10ms 간격으로 볼륨 업데이트

        if gen and gen != getattr(self, '_fade_gen', 0):
            return
        self.set_volume(target_volume)
        if and_stop and self._volume == 0.0:
            self.stop()


class PlaylistManager:
    def __init__(self):
        self.tracks: list[Track] = []
        self.current: int = -1

    def add(self, path: str) -> Track | None:
        p = Path(path)
        if p.exists() and p.suffix.lower() in AUDIO_EXTS:
            t = Track(path=str(p))
            self.tracks.append(t)
            return t
        return None

    def add_many(self, paths: list[str]) -> int:
        return sum(1 for p in paths if self.add(p) is not None)

    def remove(self, idx: int):
        if not (0 <= idx < len(self.tracks)):
            return
        self.tracks.pop(idx)
        if self.current >= len(self.tracks):
            self.current = len(self.tracks) - 1
        elif idx < self.current:
            self.current -= 1

    def clear(self):
        self.tracks.clear()
        self.current = -1

    def next_idx(self) -> int:
        if not self.tracks:
            return -1
        return (self.current + 1) % len(self.tracks)

    def prev_idx(self) -> int:
        if not self.tracks:
            return -1
        return max(0, self.current - 1)

    def save(self, path: str):
        Path(path).write_text(
            json.dumps([asdict(t) for t in self.tracks], ensure_ascii=False, indent=2),
            encoding='utf-8',
        )

    def load(self, path: str) -> tuple[int, int]:
        raw = json.loads(Path(path).read_text(encoding='utf-8'))
        self.clear()
        ok = skip = 0
        for d in raw:
            if Path(d['path']).exists():
                self.tracks.append(Track(**d))
                ok += 1
            else:
                skip += 1
        return ok, skip


# ─────────────────────────────────────────────────────────────────
# 상황 버튼 데이터
# ─────────────────────────────────────────────────────────────────
DEFAULT_SITUATIONS = [
    {'name': '입장',      'color': '#6c63ff', 'path': ''},
    {'name': '오프닝',    'color': '#6c63ff', 'path': ''},
    {'name': '1부',       'color': '#6c63ff', 'path': ''},
    {'name': '2부',       'color': '#6c63ff', 'path': ''},
    {'name': '클라이맥스','color': '#6c63ff', 'path': ''},
    {'name': '마무리',    'color': '#6c63ff', 'path': ''},
    {'name': '퇴장',      'color': '#6c63ff', 'path': ''},
    {'name': '기타',      'color': '#6c63ff', 'path': ''},
]


def load_situations() -> list[dict]:
    if SITUATION_F.exists():
        try:
            return json.loads(SITUATION_F.read_text(encoding='utf-8'))
        except Exception:
            pass
    return [dict(s) for s in DEFAULT_SITUATIONS]


def save_situations(data: list[dict]):
    try:
        SITUATION_F.write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8'
        )
    except Exception:
        pass


# ─────────────────────────────────────────────────────────────────
# Show State Broadcaster — UDP 1Hz LAN 방송 (port 57001)
# Pulse → Arena / Lux / Air / Stage 구독
# ─────────────────────────────────────────────────────────────────
class ShowStateBroadcaster:
    """
    Pulse Show State를 UDP 브로드캐스트로 1Hz 방송.

    자동 상태:  playing, paused, pos, dur, volume, track, next (AudioEngine에서 읽음)
    수동 상태:  mode, bpm, energy, section, speech,
                lighting_scene, broadcast_scene, visual_scene (update()로 설정)
    """
    PORT = 57001

    def __init__(self, audio: 'AudioEngine', playlist: 'PlaylistManager'):
        self._audio    = audio
        self._playlist = playlist
        self._running  = False
        self._thread: threading.Thread | None = None
        self._lock     = threading.Lock()

        # 수동 설정 필드 (UI가 update()로 변경)
        self.mode            = "idle"   # idle / play / pause / emergency
        self.bpm             = 0.0
        self.energy          = 0.5      # 0.0~1.0
        self.section         = ""       # intro/verse/chorus/bridge/outro
        self.speech          = False    # 발화 중 여부
        self.lighting_scene  = ""
        self.broadcast_scene = ""
        self.visual_scene    = ""
        self.emergency       = False

    # ── 수동 상태 업데이트 (UI → Broadcaster) ─────────────────────
    def update(self, **kwargs):
        with self._lock:
            for k, v in kwargs.items():
                if hasattr(self, k):
                    setattr(self, k, v)

    # ── 현재 상태 딕셔너리 생성 ───────────────────────────────────
    def _build_state(self) -> dict:
        audio = self._audio
        pl    = self._playlist
        cur   = pl.tracks[pl.current] if 0 <= pl.current < len(pl.tracks) else None
        nxt_i = pl.next_idx()
        nxt   = pl.tracks[nxt_i] if 0 <= nxt_i < len(pl.tracks) else None

        with self._lock:
            return {
                "app":             "pulse",
                "mode":            self.mode,
                "playing":         audio.is_busy() and not audio.is_paused,
                "paused":          audio.is_paused,
                "emergency":       self.emergency,
                "track":           cur.title if cur else "",
                "track_path":      cur.path  if cur else "",
                "next":            nxt.title if nxt else "",
                "pos":             round(audio.position(), 2),
                "dur":             round(cur.duration, 2) if cur else 0.0,
                "volume":          round(audio._volume, 2),
                "bpm":             self.bpm,
                "energy":          self.energy,
                "section":         self.section,
                "speech":          self.speech,
                "lighting_scene":  self.lighting_scene,
                "broadcast_scene": self.broadcast_scene,
                "visual_scene":    self.visual_scene,
                "_ts":             round(time.time(), 3),
            }

    # ── 시작 / 종료 ────────────────────────────────────────────────
    def start(self):
        if self._running:
            return
        self._running = True
        self._thread  = threading.Thread(
            target=self._loop, daemon=True, name="ShowStateBroadcaster"
        )
        self._thread.start()

    def stop(self):
        self._running = False

    # ── 방송 루프 (1Hz) ────────────────────────────────────────────
    def _loop(self):
        import socket
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        logger = setup_logger()
        logger.info(f"[broadcast] ShowStateBroadcaster 시작 (UDP :{self.PORT})")
        try:
            while self._running:
                try:
                    state = self._build_state()
                    data  = json.dumps(state, ensure_ascii=False).encode('utf-8')
                    sock.sendto(data, ('<broadcast>', self.PORT))
                except Exception as e:
                    logger.warning(f"[broadcast] 방송 오류: {e}")
                time.sleep(1.0)
        finally:
            sock.close()
            logger.info("[broadcast] ShowStateBroadcaster 종료")
