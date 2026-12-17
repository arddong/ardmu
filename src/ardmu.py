# arddong 아드뮤(ArdMusic) = 개인용 음원 플레이어. 받은 음원 크기가 제각각이어도 같은 크기로 튼다
import json
import os
import random
import re
import sys
import threading
from pathlib import Path

APP = 'ArdMusic'
VERSION = '0.1.9'
STORE = Path(os.environ.get('ARDMU_STORE') or (Path(os.environ.get('LOCALAPPDATA') or Path.home()) / APP))
(STORE / 'store').mkdir(parents=True, exist_ok=True)
os.environ['PULSE_STORE'] = str(STORE / 'store')      # 엔진 사본이 캐시를 여기에 둔다

sys.path.insert(0, str(Path(__file__).parent))
import numpy as np
import soundfile as sf
import ardmu_core as core
from ardmu_i18n import LANGS, T, get_lang, set_lang, system_lang

# 음원만 받는다 (영상은 아드플 몫)
EXTS = {'.wav', '.flac', '.aif', '.aiff', '.ogg', '.oga', '.mp3', '.m4a', '.aac', '.wma', '.opus',
        '.mp2', '.ac3', '.amr', '.caf', '.ape', '.wv'}
TARGET_LUFS = -14.0
FADE_MS = 3000                    # 페이드 단추 = 3초
STATE_F = STORE / 'state.json'
LEVEL_F = STORE / 'levels.json'
CACHE_LIMIT = 1024 ** 3          # 풀어 둔 WAV 사본은 1GB 까지만 남긴다
SERVER = 'ArdMusic_single_v1'


# ───────── 레벨 (Pulse v7 measure_gain_db 와 같은 방식 + 꼭짓값) ─────────
def _k_weight(sr: int, n: int) -> np.ndarray:
    """BS.1770 K 가중(1.5kHz +4dB 선반 + 38Hz 저역 차단)의 주파수별 세기 |H|². pyloudnorm 과 같은 계수."""
    w = 2 * np.pi * np.fft.rfftfreq(n, 1 / sr) / sr
    z1, z2 = np.exp(-1j * w), np.exp(-2j * w)
    A, w0 = 10 ** (4.0 / 40), 2 * np.pi * 1500.0 / sr
    al, c, s = np.sin(w0) / (2 * (1 / np.sqrt(2))), np.cos(w0), np.sqrt(A)
    b = (A * ((A + 1) + (A - 1) * c + 2 * s * al), -2 * A * ((A - 1) + (A + 1) * c), A * ((A + 1) + (A - 1) * c - 2 * s * al))
    a = ((A + 1) - (A - 1) * c + 2 * s * al, 2 * ((A - 1) - (A + 1) * c), (A + 1) - (A - 1) * c - 2 * s * al)
    h1 = (b[0] + b[1] * z1 + b[2] * z2) / (a[0] + a[1] * z1 + a[2] * z2)
    w0 = 2 * np.pi * 38.0 / sr
    al, c = np.sin(w0) / (2 * 0.5), np.cos(w0)
    h2 = ((1 + c) / 2 - (1 + c) * z1 + (1 + c) / 2 * z2) / ((1 + al) - 2 * c * z1 + (1 - al) * z2)
    return np.abs(h1 * h2) ** 2


def lufs(y: np.ndarray, sr: int) -> float:
    """통합 라우드니스(LUFS). 0.4초 조각을 0.1초씩 밀며 재고 -70 절대·-10 상대 문턱으로 조용한 조각을 뺀다.
    numpy 만 쓴다 = scipy 를 불러오느라 첫 곡이 늦던 것을 없앤다. 값은 pyloudnorm 과 시험으로 견준다."""
    n, hop = int(0.4 * sr), int(0.1 * sr)
    if len(y) < n:
        return float('-inf')
    hw = _k_weight(sr, n)[None, :, None]
    scale = np.full(n // 2 + 1, 2.0); scale[0] = 1.0
    if n % 2 == 0:
        scale[-1] = 1.0
    scale = scale[None, :, None] / (n * n)
    starts = np.arange(0, len(y) - n + 1, hop)
    z = []
    for i in range(0, len(starts), 40):                        # 40조각씩 = 메모리 아낌
        fr = np.stack([y[s:s + n] for s in starts[i:i + 40]])
        z.append(((np.abs(np.fft.rfft(fr, axis=1)) ** 2) * hw * scale).sum(axis=(1, 2)))
    z = np.concatenate(z)
    z = z[z > 0]
    if not len(z):
        return float('-inf')
    lk = -0.691 + 10 * np.log10(z)
    z = z[lk > -70]
    if not len(z):
        return float('-inf')
    z = z[-0.691 + 10 * np.log10(z) > -0.691 + 10 * np.log10(z.mean()) - 10]
    return float(-0.691 + 10 * np.log10(z.mean())) if len(z) else float('-inf')


def measure_level(path: str) -> dict:
    """25·50·75% 지점 20초씩의 LUFS 와 꼭짓값 → 목표까지 올리고 내릴 dB.
    올릴 때는 꼭짓값이 -1dBFS 를 넘지 않는 데까지만 올린다(찌그러짐 방지)."""
    with sf.SoundFile(core.playable_path(path) or path) as f:
        sr, n = f.samplerate, f.frames
        seg = int(20 * sr)
        parts = []
        for frac in (0.25, 0.5, 0.75):
            f.seek(max(0, min(int(n * frac) - seg // 2, max(0, n - seg))))
            parts.append(f.read(seg, always_2d=True, dtype='float32'))
    vals, peak = [], 0.0
    for y in parts:
        if len(y) >= int(0.5 * sr):
            peak = max(peak, float(np.abs(y).max()))
            v = lufs(y, sr)
            if np.isfinite(v) and v > -70:
                vals.append(v)
    if not vals or peak <= 0:
        return {'lufs': None, 'gain_db': 0.0}
    loud = 10 * np.log10(np.mean([10 ** (v / 10) for v in vals]))
    gain = max(-12.0, min(12.0, TARGET_LUFS - loud))
    gain = min(gain, -1.0 - 20 * np.log10(peak))          # 올림 한도 = 꼭짓값 -1dBFS
    return {'lufs': round(float(loud), 2), 'gain_db': round(float(gain), 2)}


class Levels:
    """곡마다 한 번만 잰다. 파일이 바뀌면(크기·수정시각) 다시 잰다."""
    def __init__(self):
        self.lock = threading.Lock()
        try:
            self.d = json.loads(LEVEL_F.read_text(encoding='utf-8'))
        except Exception:
            self.d = {}

    @staticmethod
    def key(path):
        st = Path(path).stat()
        return f'{Path(path).resolve()}|{st.st_size}|{int(st.st_mtime)}'

    def get(self, path) -> dict:
        try:
            k = self.key(path)
        except OSError:
            return {'lufs': None, 'gain_db': 0.0}
        with self.lock:
            if k in self.d:
                return self.d[k]
        try:
            v = measure_level(path)
        except Exception as e:
            v = {'lufs': None, 'gain_db': 0.0, 'error': str(e)[:80]}
        with self.lock:
            self.d[k] = v
            try:
                LEVEL_F.write_text(json.dumps(self.d, ensure_ascii=False), encoding='utf-8')
            except OSError:
                pass
        return v


def prune_cache(keep=(), limit=CACHE_LIMIT) -> int:
    """풀어 둔 WAV 사본이 limit 을 넘으면 오래 안 쓴 것부터 지운다. 지운 개수."""
    keep = {str(Path(k)) for k in keep if k}
    files = [f for f in core.CACHE_DIR.glob('*.wav') if str(f) not in keep]
    files.sort(key=lambda f: f.stat().st_mtime, reverse=True)
    total = sum(Path(k).stat().st_size for k in keep if Path(k).exists())
    removed = 0
    for f in files:
        size = f.stat().st_size
        if total + size > limit:
            try:
                f.unlink(); removed += 1
            except OSError:
                pass
        else:
            total += size
    return removed


def collect(paths) -> list:
    """파일·폴더 목록 → 음원 파일 경로(폴더는 안까지, 이름순)."""
    out = []
    for p in paths:
        p = Path(p)
        if p.is_dir():
            out += sorted(str(f) for f in p.rglob('*') if f.is_file() and f.suffix.lower() in EXTS)
        elif p.is_file() and p.suffix.lower() in EXTS:
            out.append(str(p))
    return out


def pick_next(n: int, cur: int, repeat: str, shuffle: bool, played: set, ended: bool, rng=random) -> int:
    """다음에 틀 줄 번호. 없으면 -1. ended=곡이 스스로 끝남(한 곡 반복은 이때만 같은 곡)."""
    if n <= 0:
        return -1
    if ended and repeat == 'one' and 0 <= cur < n:
        return cur
    if shuffle:
        left = [i for i in range(n) if i not in played and i != cur]
        if not left:
            if repeat != 'all':
                return -1
            left = [i for i in range(n) if i != cur] or [cur]
        return rng.choice(left)
    if cur + 1 < n:
        return cur + 1
    return 0 if repeat == 'all' else -1


def fmt(sec: float) -> str:
    sec = max(0, int(sec))
    return f'{sec // 60}:{sec % 60:02d}'


# ───────── 화면 ─────────
import subprocess
from PyQt5.QtCore import Qt, QSize, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QIcon, QKeySequence, QPainter
from PyQt5.QtNetwork import QLocalServer, QLocalSocket
from PyQt5.QtWidgets import (QAbstractItemView, QApplication, QFileDialog, QHBoxLayout, QLabel, QListWidget,
                             QListWidgetItem, QMenu, QPushButton, QFrame, QComboBox, QSizePolicy, QInputDialog, QShortcut, QSlider, QStyle, QStyledItemDelegate,
                             QVBoxLayout, QWidget)

STYLE = """
QWidget { background:#16181d; color:#e6e8ec; font-family:'Malgun Gothic'; font-size:10pt; }
QLabel#title { font-size:14pt; font-weight:bold; background:transparent; }
QLabel#remain { font-size:24pt; font-weight:bold; background:transparent; }
QLabel#cap { color:#8b93a1; font-size:8pt; background:transparent; }
QFrame#card { background:#1d2129; border-radius:10px; }
QFrame#card * { background:transparent; }
QFrame#nextbox { border:1px dashed #343944; border-radius:8px; }
QFrame#nextbox QLabel { background:transparent; }
QLabel#sub, QLabel#hint { color:#8b93a1; font-size:9pt; }
QLabel#head { color:#aeb5c2; font-weight:bold; }
QListWidget { background:#1d2026; border:1px solid #2a2e37; border-radius:6px; outline:0; }
QListWidget::item { padding:5px 8px; }
QListWidget::item:selected { background:#2b3140; color:#fff; }
QPushButton { background:#262a33; border:1px solid #343944; border-radius:6px; padding:6px 10px; }
QPushButton:hover { background:#303644; }
QPushButton:checked { background:#3b6cf6; border-color:#3b6cf6; color:#fff; }
QPushButton#tr { padding:4px 10px; min-height:26px; min-width:44px; font-size:11pt; }
QPushButton#play { background:#3b6cf6; border-color:#3b6cf6; color:#fff; font-size:14pt; padding:6px 10px; min-height:30px; min-width:92px; border-radius:21px; }
QPushButton#chip { padding:3px 11px; font-size:9pt; border-radius:11px; color:#aeb5c2; }
QPushButton#chip:checked { color:#fff; }
QPushButton#small { padding:3px 9px; font-size:9pt; }
QSlider::groove:horizontal { height:6px; background:#2a2e37; border-radius:3px; }
QFrame#card QSlider::groove:horizontal { height:8px; border-radius:4px; }
QFrame#card QSlider::sub-page:horizontal { border-radius:4px; }
QSlider::sub-page:horizontal { background:#3b6cf6; border-radius:3px; }
QSlider::handle:horizontal { width:14px; margin:-5px 0; background:#e6e8ec; border-radius:7px; }
QScrollBar:vertical { background:transparent; width:10px; margin:2px; }
QScrollBar::handle:vertical { background:#3a4050; border-radius:4px; min-height:28px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background:transparent; }
QMenu { background:#22262e; border:1px solid #343944; }
QMenu::item { padding:6px 18px; }
QMenu::item:selected { background:#3b6cf6; }
QToolTip { background:#22262e; color:#e6e8ec; border:1px solid #343944; }
"""
REPEAT = ['off', 'all', 'one']
REPEAT_TXT = {'off': '반복 끔', 'all': '전체 반복', 'one': '한 곡 반복'}   # 보일 때는 T() 로
SIZE_OPEN, SIZE_MIN_W = (440, 600), 420
METER = 'spec'   # 'spec' = 주파수 막대(기본) · 그 밖 = LevelMeter


def pretty(stem: str) -> str:
    """파일 이름 → 사람이 읽는 곡 이름. 08_festive_1_full_07m42s → 08 · festive 1"""
    s = re.sub(r'_(full|final|mix|master)(?=_|$)', '', stem, flags=re.I)
    s = re.sub(r'[_ ]\d{1,2}m\d{2}s$', '', s)
    m = re.match(r'^(\d{1,3})[_\- .]+(.+)$', s)
    num, s = (m.group(1), m.group(2)) if m else ('', s)
    s = re.sub(r'\s+', ' ', s.replace('_', ' ')).strip() or stem
    return f'{num} · {s}' if num else s


def duration_of(path: str) -> float:
    """곡 길이(초). 못 읽으면 이름의 07m42s, 그것도 없으면 0"""
    try:
        return float(sf.info(path).duration)
    except Exception:
        m = re.search(r'(\d{1,2})m(\d{2})s', Path(path).stem)
        return int(m.group(1)) * 60 + int(m.group(2)) if m else 0.0


DUR, NOW, MARK = Qt.UserRole + 1, Qt.UserRole + 2, Qt.UserRole + 3   # MARK = (시작, 끝) 초 · 끝 0 = 곡 끝까지


class RowDelegate(QStyledItemDelegate):
    """목록 한 줄 = 왼쪽 곡 이름 · 오른쪽 길이. 지금 곡 앞에는 ▶"""
    def paint(self, p, opt, idx):
        if opt.state & QStyle.State_Selected:
            p.fillRect(opt.rect, QColor('#2b3140'))      # 고른 줄 = 길이 칸까지 한 띠로
        o = type(opt)(opt)
        o.rect = opt.rect.adjusted(18, 0, -66, 0)
        super().paint(p, o, idx)
        p.save()
        if idx.data(NOW):
            p.setPen(QColor('#6ea0ff')); p.drawText(opt.rect.adjusted(8, 0, 0, 0), Qt.AlignVCenter | Qt.AlignLeft, '▶')
        d = idx.data(DUR) or 0
        mk = idx.data(MARK)
        if mk:                                           # 시작·끝 지점을 정한 곡 = ✂ 와 실제로 틀 길이
            d = max(0.0, (mk[1] or d) - mk[0])
            p.setPen(QColor('#f0b429'))
            p.drawText(opt.rect.adjusted(0, 0, -10, 0), Qt.AlignVCenter | Qt.AlignRight, '✂ ' + fmt(d))
        elif d:
            p.setPen(QColor('#8b93a1'))
            p.drawText(opt.rect.adjusted(0, 0, -10, 0), Qt.AlignVCenter | Qt.AlignRight, fmt(d))
        p.restore()

    def sizeHint(self, opt, idx):
        s = super().sizeHint(opt, idx); s.setHeight(max(s.height(), 28)); return s


class ElideLabel(QLabel):
    """긴 글은 … 으로 줄인다 = 긴 곡 제목이 창을 밀어 넓히지 않는다. 전체 글은 마우스를 올리면 보인다."""
    def __init__(self, text=''):
        super().__init__()
        self._full = ''
        self.setText(text)

    def setText(self, t):
        self._full = t
        self.setToolTip(t)
        self._fit()

    def text(self):
        return self._full

    def minimumSizeHint(self):
        return QSize(0, super().minimumSizeHint().height())

    def sizeHint(self):
        return QSize(120, super().sizeHint().height())

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit()

    def _fit(self):
        QLabel.setText(self, self.fontMetrics().elidedText(self._full, Qt.ElideRight, max(10, self.width() - 2)))


class PlayList(QListWidget):
    """재생목록. 비어 있으면 무엇을 하는 자리인지 적어 둔다."""
    def paintEvent(self, e):
        super().paintEvent(e)
        if self.count() == 0:
            p = QPainter(self.viewport())
            p.setPen(QColor('#6b7382'))
            p.drawText(self.viewport().rect(), Qt.AlignCenter,
                       T('여기가 재생목록입니다\n\n음원 파일이나 폴더를 끌어다 놓거나\n위의 「열기」를 누르세요'))


class SeekSlider(QSlider):
    """누른 자리로 바로 간다."""
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.maximum() > 0:
            self.setValue(int(self.maximum() * e.x() / max(1, self.width())))
            self.sliderMoved.emit(self.value())
        super().mousePressEvent(e)


class LevelMeter(QWidget):
    """L·R 레벨미터 = -48~0dB · 빨리 오르고 천천히 내림 · 꼭짓값 1초 붙잡기.
    STYLE_M = 'seg'(가로 칸 막대) · 'bar'(가로 둥근 막대) · 'side'(세로 칸 막대)."""
    DB = 48.0
    STYLE_M = 'bar'
    LO, MID, HI = QColor('#3b6cf6'), QColor('#f5b83d'), QColor('#f0524f')   # 아드뮤 파랑 · -12dB 위 노랑 · -3dB 위 빨강

    def __init__(self, audio, style=None):
        super().__init__()
        self.audio = audio; self.style_m = style or self.STYLE_M
        self.lv = [0.0, 0.0]; self.pk = [0.0, 0.0]; self.hold = [0, 0]
        if self.style_m == 'side':
            self.setFixedWidth(46); self.setMinimumHeight(96)
        else:
            self.setFixedHeight(30)
        self.TIP = '레벨미터 = 지금 나가는 소리 크기 (L·R)'; self.setToolTip(T(self.TIP))
        t = QTimer(self); t.timeout.connect(self._step); t.start(33)

    def set_levels(self, l, r):                      # 미리보기·시험용
        self.lv = [l, r]; self.pk = [min(1, l + .06), min(1, r + .04)]; self.update()

    def _step(self):
        if not (self.audio._is_playing and not self.audio._is_paused) and max(self.lv + self.pk) < .005:
            return                                    # is_busy() 는 곡 끝을 처리해 버린다 = 부르지 않는다
        busy = self.audio._is_playing and not self.audio._is_paused
        raw = self.audio.meter if busy else (0.0, 0.0)
        for i in (0, 1):
            v = (20 * np.log10(raw[i]) + self.DB) / self.DB if raw[i] > 1e-5 else 0.0
            v = min(1.0, max(0.0, v))
            self.lv[i] = v if v > self.lv[i] else self.lv[i] * 0.86
            if self.lv[i] >= self.pk[i]:
                self.pk[i], self.hold[i] = self.lv[i], 30
            elif self.hold[i] > 0:
                self.hold[i] -= 1
            else:
                self.pk[i] = max(self.lv[i], self.pk[i] - 0.012)
        self.update()

    def _col(self, x):                               # x = 0..1 자리 → 색
        db = x * self.DB - self.DB
        return self.HI if db > -3 else self.MID if db > -12 else self.LO

    def paintEvent(self, _):
        from PyQt5.QtCore import QRectF
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing, True)
        f = p.font(); f.setPointSizeF(7.5); p.setFont(f)
        dim, txt = QColor('#262a33'), QColor('#8b93a1')
        if self.style_m == 'side':
            h = self.height() - 16; bw, gap, n = 13, 4, 24
            seg = h / n
            for i, x in enumerate((0, bw + gap)):
                for k in range(n):
                    y = 2 + h - (k + 1) * seg
                    on = (k + .5) / n <= self.lv[i]; pk = abs((k + .5) / n - self.pk[i]) < .5 / n
                    p.setPen(Qt.NoPen); p.setBrush(self._col((k + .5) / n) if on or pk else dim)
                    p.drawRoundedRect(QRectF(x, y + 1, bw, seg - 2), 1.5, 1.5)
                p.setPen(txt); p.drawText(QRectF(x, h + 3, bw, 13), Qt.AlignCenter, 'LR'[i])
            sx = 2 * bw + gap + 4
            for db in (0, -12, -24, -48):
                y = 2 + h * (-db) / self.DB
                p.drawText(QRectF(sx, y - 6, 20, 12), Qt.AlignLeft | Qt.AlignVCenter, str(db))
            p.end(); return
        lw, w = 14, self.width() - 14
        bh, gap = 9, 4
        for i in (0, 1):
            y = 3 + i * (bh + gap)
            p.setPen(txt); p.drawText(QRectF(0, y - 2, lw, bh + 4), Qt.AlignLeft | Qt.AlignVCenter, 'LR'[i])
            if self.style_m == 'seg':
                n = 40; seg = w / n
                for k in range(n):
                    c = (k + .5) / n
                    on = c <= self.lv[i]; pk = abs(c - self.pk[i]) < .5 / n
                    p.setPen(Qt.NoPen); p.setBrush(self._col(c) if on or pk else dim)
                    p.drawRoundedRect(QRectF(lw + k * seg, y, seg - 2, bh), 1.5, 1.5)
            else:
                from PyQt5.QtGui import QLinearGradient
                r = QRectF(lw, y, w, bh)
                p.setPen(Qt.NoPen); p.setBrush(dim); p.drawRoundedRect(r, bh / 2, bh / 2)
                g = QLinearGradient(lw, 0, lw + w, 0)
                g.setColorAt(0, self.LO); g.setColorAt(.70, self.LO); g.setColorAt(.80, self.MID)
                g.setColorAt(.93, self.MID); g.setColorAt(1, self.HI)
                if self.lv[i] > .01:
                    p.setBrush(g); p.drawRoundedRect(QRectF(lw, y, max(bh, w * self.lv[i]), bh), bh / 2, bh / 2)
                if self.pk[i] > .01:
                    p.setBrush(QColor('#e6e8ec')); p.drawRoundedRect(QRectF(lw + w * self.pk[i] - 3, y, 3, bh), 1, 1)
        p.end()


class Spectrum(QWidget):
    """주파수 막대(스펙트럼) = 60Hz~16kHz 를 32칸 로그 간격으로 · 빨리 오르고 천천히 내림 · 꼭대기 표시 잠깐 붙잡기."""
    N, DB, FLOOR = 32, 48.0, 60.0                       # 막대 = -60dB(바닥) ~ -12dB(꼭대기)

    def __init__(self, audio):
        super().__init__()
        self.audio = audio; self.style_m = 'spec'
        self.v = np.zeros(self.N); self.pk = np.zeros(self.N); self.hold = np.zeros(self.N)
        self.win = np.hanning(4096).astype(np.float32)
        self.edges = None
        self.ms = 0.0                                  # 지금 나가는 소리 세기 (약 3초 평균) = 소리곰 TubeLufs 처럼 숫자로 본다
        self.setFixedHeight(46)
        self.TIP = '지금 나가는 소리의 주파수 (왼쪽 낮은 소리 → 오른쪽 높은 소리)'; self.setToolTip(T(self.TIP))
        t = QTimer(self); t.timeout.connect(self._step); t.start(33)

    def set_levels(self, l, r):                      # 미리보기·시험용 = 그럴듯한 곡 모양
        x = np.linspace(0, 1, self.N)
        self.v = np.clip(.85 - .55 * x + .12 * np.sin(x * 19) * l, 0, 1); self.pk = np.clip(self.v + .06, 0, 1); self.update()

    def _step(self):
        on = self.audio._is_playing and not self.audio._is_paused   # is_busy() 는 곡 끝을 처리해 버린다 = 부르지 않는다
        if not on and self.v.max() < .005 and self.pk.max() < .005:
            return
        new = np.zeros(self.N)
        if on:
            sr = max(1, self.audio._samplerate)
            if self.edges is None or self.edges[1] != sr:
                f = np.fft.rfftfreq(4096, 1 / sr); e = np.geomspace(60, 16000, self.N + 1)
                self.edges = ([max(1, int(np.searchsorted(f, x))) for x in e], sr)
            vol = max(float(self.audio._volume), 0.05)                 # 소리 크기와 상관없이 곡 모양을 보인다
            sc = self.audio.scope
            st = getattr(self.audio, 'scope2', None)
            if st is not None:                    # 두 채널 · BS.1770 K 가중 = 파일 LUFS 와 같은 잣대
                if getattr(self, 'kw', (None, 0))[1] != sr:
                    self.kw = (_k_weight(sr, 4096) / (4096 * 4096 * float(np.mean(self.win ** 2))), sr)
                X = np.abs(np.fft.rfft(st * self.win[:, None], axis=0)) ** 2
                e = float(((X[1:-1] * 2).T @ self.kw[0][1:-1]).sum() + (X[0] @ np.ones(2)) * self.kw[0][0])
                self.ms += (e - self.ms) * 0.011     # 33ms 마다 · 시정수 약 3초 (단기 라우드니스)
            sp = np.abs(np.fft.rfft(sc * self.win)) / (1024 * vol)
            ix = self.edges[0]
            for k in range(self.N):
                a, b = ix[k], max(ix[k] + 1, ix[k + 1])
                m = float(np.sqrt(np.sum(sp[a:b] ** 2)))          # 칸 안 세기를 합친다 (높은 칸은 넓어 더 받는다)
                new[k] = (20 * np.log10(m) + self.FLOOR) / self.DB if m > 1e-6 else 0
            new = np.clip(new, 0, 1)
        self.v = np.where(new > self.v, new, self.v * 0.88)
        if not on:
            self.ms *= 0.9
        if not on:                             # 멈춤·정지 = 꼭대기 줄도 막대와 함께 내린다
            self.hold[:] = 0; self.pk = np.minimum(self.pk * 0.8, self.pk)
        up = self.v >= self.pk
        self.pk = np.where(up, self.v, np.where(self.hold > 0, self.pk, np.maximum(self.v, self.pk - .015)))
        self.hold = np.where(up, 20, np.maximum(0, self.hold - 1))
        self.update()

    def loud_now(self):
        """지금 나가는 소리의 크기 (두 채널 · K 가중 · 약 3초 평균 = 파일 LUFS 와 같은 잣대)"""
        return None if self.ms < 1e-9 else -0.691 + 10 * np.log10(self.ms)

    def paintEvent(self, _):
        from PyQt5.QtCore import QRectF
        from PyQt5.QtGui import QLinearGradient
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing, True); p.setPen(Qt.NoPen)
        w, h = self.width(), self.height() - 2
        gap = 3; bw = (w - gap * (self.N - 1)) / self.N
        g = QLinearGradient(0, h, 0, 0)
        g.setColorAt(0, QColor('#2f56c9')); g.setColorAt(.65, QColor('#3b6cf6')); g.setColorAt(1, QColor('#7fa3ff'))
        for k in range(self.N):
            x = k * (bw + gap)
            p.setBrush(QColor('#20242c')); p.drawRoundedRect(QRectF(x, 0, bw, h), 2, 2)
            bh = h * self.v[k]
            if bh > 1:
                p.setBrush(g); p.drawRoundedRect(QRectF(x, h - bh, bw, bh), 2, 2)
            if self.pk[k] > .02:
                p.setBrush(QColor('#c9d6ff')); p.drawRoundedRect(QRectF(x, h - h * self.pk[k], bw, 2), 1, 1)
        p.end()


class Player(QWidget):
    ready = pyqtSignal(int, str, float, bool)     # 준비 번호 · 경로 · 게인 dB · 열림

    def __init__(self):
        super().__init__()
        self.audio = core.AudioEngine()
        self.levels = Levels()
        self.cur = None            # 지금 곡 QListWidgetItem
        self.gain_db = 0.0
        self.req = 0               # 준비 번호 (늦게 끝난 앞 요청을 버린다)
        self.loading = False
        self.played = set()        # 섞어 듣기에서 이미 튼 곡
        self.repeat = 'off'
        self.open_h = SIZE_OPEN[1]  # 목록을 편 때의 높이
        self._build()
        self.ready.connect(self._on_ready)
        self.tick = QTimer(self); self.tick.timeout.connect(self._tick); self.tick.start(200)
        self._fill_lists()
        self.set_language(system_lang())   # 첫 실행(기억 파일 없음) = 윈도우 화면 언어를 따른다 · 단추 설명의 {} 도 채운다
        self._load_state()
        threading.Thread(target=prune_cache, daemon=True).start()

    # ── 화면 짜기
    def _build(self):
        self.setWindowTitle(T('아드뮤'))
        self.setAcceptDrops(True)
        self.setMinimumWidth(SIZE_MIN_W)
        self.resize(*SIZE_OPEN)
        ico = Path(__file__).parent / 'ardmu.ico'
        if ico.exists():
            self.setWindowIcon(QIcon(str(ico)))
        self.setStyleSheet(STYLE)
        self.title = ElideLabel(T('재생할 곡이 없습니다')); self.title.setObjectName('title')
        self.sub = ElideLabel(' '); self.sub.setObjectName('sub')
        self.seek = SeekSlider(Qt.Horizontal); self.seek.setRange(0, 0)
        self.seek.sliderMoved.connect(lambda v: self.audio.seek(v / 10))
        self.time = QLabel('0:00 / 0:00'); self.time.setObjectName('sub')

        def btn(text, fn, tip, checkable=False, small=False):
            b = QPushButton(T(text)); b.setToolTip(T(tip)); b.setCheckable(checkable); b.setFocusPolicy(Qt.NoFocus)
            b.KEYS = (text, tip)                  # 언어를 바꾸면 이 두 키로 다시 적는다
            if small:
                b.setObjectName('small')
            b.clicked.connect(fn); return b
        self.b_prev = btn('◀◀', self.prev, '앞 곡'); self.b_prev.setObjectName('tr')
        self.b_play = btn('▶', self.toggle, '재생·멈춤 (Space)'); self.b_play.setObjectName('play')
        self.b_stop = btn('■', self.stop, '정지'); self.b_stop.setObjectName('tr')
        self.b_next = btn('▶▶', lambda: self.next(False), '다음 곡'); self.b_next.setObjectName('tr')
        self.b_fade = btn('페이드', self.fade_stop, '{}초 동안 천천히 줄이고 멈춘다 (F)'); self.b_fade.setObjectName('tr')
        self.b_rep = btn(REPEAT_TXT['off'], self._cycle_repeat, '누를 때마다 반복 끔 → 전체 반복 → 한 곡 반복')
        self.b_shuf = btn('섞기', lambda: (self.played.clear(), self._show_next()), '순서를 섞어 듣는다', True)
        self.b_match = btn('크기 맞춤', self._apply_volume, '곡마다 다른 소리 크기를 같게 맞춘다', True)
        self.b_match.setChecked(True)
        for b in (self.b_rep, self.b_shuf, self.b_match):
            b.setObjectName('chip'); b.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        for b in (self.b_prev, self.b_stop, self.b_next, self.b_fade):
            b.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.vol_lbl = QLabel(T('소리 {}', 80)); self.vol_lbl.setObjectName('sub'); self.vol_lbl.setMinimumWidth(48)
        self.vol = QSlider(Qt.Horizontal); self.vol.setRange(0, 100); self.vol.setValue(80)
        self.vol.setMinimumWidth(50); self.vol.setMaximumWidth(90); self.vol.setFocusPolicy(Qt.NoFocus)   # 좁으면 막대가 줄어든다 (단추 글자는 안 잘림)
        self.vol.valueChanged.connect(self._apply_volume)

        self.head = QLabel(T('재생목록 {}곡', 0)); self.head.setObjectName('head')
        self.lists, self.list_name = {'기본': []}, '기본'     # 차플레이어 폴더 = 행사·순서마다 목록을 따로 둔다
        self.marks, self.sched = {}, []                       # 곡별 시작·끝 지점 · 예약 [(시각, 할 일, 경로)]
        self.cb_list = QComboBox(); self.cb_list.setFocusPolicy(Qt.NoFocus); self.cb_list.setMinimumWidth(84)
        self.cb_list.setToolTip(T('목록 고르기 · 행사·순서마다 따로 (재생 중엔 바꾸지 않는다)'))
        self.cb_list.activated.connect(self._pick_list)
        self.cb_lang = QComboBox(); self.cb_lang.setFocusPolicy(Qt.NoFocus)        # 화면 언어 5개 (12-09 arddong)
        for code, name in LANGS:
            self.cb_lang.addItem(name, code)
        self.cb_lang.activated.connect(lambda i: self.set_language(self.cb_lang.itemData(i)))
        self.b_open = btn('열기', self.open_dialog, '음원 파일을 골라 넣는다 (Ctrl+O)', small=True)
        self.b_clear = btn('비우기', self.clear_list, '재생목록을 모두 비운다', small=True)
        self.b_fold = btn('접기', self.toggle_fold, '재생목록을 접어 창을 작게 한다', small=True)
        self.list = PlayList()
        self.list.setItemDelegate(RowDelegate(self.list))
        self.list.setDragDropMode(QAbstractItemView.InternalMove)
        self.list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.list.setTextElideMode(Qt.ElideRight)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._menu)
        self.list.itemDoubleClicked.connect(self.play_item)
        self.list.model().rowsInserted.connect(self._count)
        self.list.model().rowsRemoved.connect(self._count)
        self.hint = QLabel(T('Space 재생 · N 페이드→다음 대기 · 1~9 바로 · I/O 시작·끝 지점')); self.hint.setWordWrap(True); self.hint.setObjectName('hint')

        # A안 「큐 카드」 = 남은 시간 → 곡 이름 → 재생 → 다음 곡 순으로 눈이 간다 (2026-11-26 3안 비교)
        self.meter = Spectrum(self.audio) if METER == 'spec' else LevelMeter(self.audio)
        self.now_lbl = QLabel(T('지금 재생')); self.now_lbl.setObjectName('cap')
        self.remain = QLabel('—'); self.remain.setObjectName('remain')
        self.remain.setAlignment(Qt.AlignRight | Qt.AlignVCenter); self.time.setAlignment(Qt.AlignRight)
        card = QFrame(); card.setObjectName('card')
        cl = QVBoxLayout(card); cl.setContentsMargins(14, 12, 14, 12); cl.setSpacing(6)
        top = QHBoxLayout(); top.setSpacing(10)
        left = QVBoxLayout(); left.setSpacing(1)
        for x in (self.now_lbl, self.title, self.sub):
            left.addWidget(x)
        self.loud = QLabel(' '); self.loud.setObjectName('cap'); self.loud.setAlignment(Qt.AlignRight)
        self.loud.setToolTip(T('지금 나가는 소리 크기 (약 3초 평균). 목표 {} LUFS ±2 = 초록', f'{TARGET_LUFS:.0f}'))
        right = QVBoxLayout(); right.setSpacing(0); right.addWidget(self.remain); right.addWidget(self.time); right.addWidget(self.loud)
        top.addLayout(left, 1); top.addLayout(right)
        cl.addLayout(top); cl.addWidget(self.meter); cl.addWidget(self.seek)

        row2 = QHBoxLayout(); row2.setSpacing(8); row2.addStretch(1)
        for w in (self.b_prev, self.b_stop, self.b_play, self.b_next, self.b_fade):
            row2.addWidget(w)
        row2.addStretch(1)

        self.next_name = ElideLabel('—'); self.next_dur = QLabel(''); self.next_dur.setObjectName('sub')
        nb = QFrame(); nb.setObjectName('nextbox'); self.nextbox = nb
        nl = QHBoxLayout(nb); nl.setContentsMargins(12, 6, 12, 6); nl.setSpacing(6)
        cap = QLabel(T('다음 ›')); cap.setObjectName('sub'); self.next_cap = cap
        nl.addWidget(cap); nl.addWidget(self.next_name, 1); nl.addWidget(self.next_dur)

        row4 = QHBoxLayout(); row4.setSpacing(6)
        row4.addWidget(self.cb_list); row4.addWidget(self.head); row4.addStretch(1)
        for w in (self.b_open, self.b_clear, self.b_fold):
            row4.addWidget(w)
        row3 = QHBoxLayout(); row3.setSpacing(6)
        for w in (self.b_rep, self.b_shuf, self.b_match):
            row3.addWidget(w)
        row3.addStretch(1); row3.addWidget(self.vol_lbl); row3.addWidget(self.vol)

        lay = QVBoxLayout(self); lay.setContentsMargins(12, 12, 12, 8); lay.setSpacing(8)
        lay.addWidget(card); lay.addLayout(row2); lay.addWidget(nb); lay.addLayout(row4)
        row5 = QHBoxLayout(); row5.setSpacing(6); row5.addWidget(self.hint, 1); row5.addWidget(self.cb_lang)
        lay.addWidget(self.list, 1); lay.addLayout(row3); lay.addLayout(row5)
        self.list.model().rowsInserted.connect(self._show_next)
        self.list.model().rowsRemoved.connect(self._show_next)
        self.list.model().rowsMoved.connect(self._show_next)

        def key(seq, fn):
            QShortcut(QKeySequence(seq), self, activated=fn)
        key(Qt.Key_Space, self.toggle)
        key(Qt.Key_Left, lambda: self._nudge(-5)); key(Qt.Key_Right, lambda: self._nudge(5))
        key(Qt.Key_Up, lambda: self.vol.setValue(self.vol.value() + 5))
        key(Qt.Key_Down, lambda: self.vol.setValue(self.vol.value() - 5))
        key(Qt.Key_Delete, self.remove_selected)
        key(Qt.Key_F, self.fade_stop); key(Qt.Key_N, self.fade_stop)     # N = 차플레이어와 같은 키 (끄고 다음 곡 대기)
        key(Qt.Key_I, lambda: self.set_mark(0)); key(Qt.Key_O, lambda: self.set_mark(1))
        for n in range(1, 10):                              # 1~9 = 그 줄 곡을 바로 (퀵플레이)
            key(getattr(Qt, f'Key_{n}'), lambda n=n: self.play_item(self.list.item(n - 1)))
        self.clock = QTimer(self); self.clock.timeout.connect(self._check_sched); self.clock.start(500)
        key(Qt.Key_Return, lambda: self.play_item(self.list.currentItem()))
        key('Ctrl+O', self.open_dialog)
        for k, fn in ((Qt.Key_MediaPlay, self.toggle), (Qt.Key_MediaTogglePlayPause, self.toggle),
                      (Qt.Key_MediaStop, self.stop), (Qt.Key_MediaPrevious, self.prev),
                      (Qt.Key_MediaNext, lambda: self.next(False))):
            key(k, fn)                         # 키보드의 재생 단추 (창이 앞에 있을 때)

    # ── 목록
    def _count(self, *_):
        self.head.setText(T('재생목록 {}곡', self.list.count()))
        if self.list.count() == 0 and self.cur is None:
            self.title.setText(T('재생할 곡이 없습니다'))

    def add_paths(self, paths, play_first=False):
        have = {self.list.item(i).data(Qt.UserRole): self.list.item(i) for i in range(self.list.count())}
        first = None
        for p in collect(paths):
            it = have.get(p)
            if it is None:
                it = QListWidgetItem(pretty(Path(p).stem)); it.setData(Qt.UserRole, p); it.setToolTip(p)
                it.setData(DUR, duration_of(p))
                if p in self.marks:
                    it.setData(MARK, tuple(self.marks[p]))
                self.list.addItem(it); have[p] = it
            first = first or it
        if self.cur is None and self.list.count() and not play_first:
            self.title.setText(T('▶ 를 누르면 재생합니다'))
        if play_first and first is not None:
            self.play_item(first)
        return first

    def remove_selected(self):
        for it in self.list.selectedItems():
            if it is self.cur:
                self.stop(); self.cur = None
            self.list.takeItem(self.list.row(it))

    def clear_list(self):
        self.stop(); self.cur = None; self.played.clear()
        self.list.clear(); self._count()

    def open_dialog(self):
        flt = T('음원') + ' (' + ' '.join('*' + e for e in sorted(EXTS)) + ')'
        files, _ = QFileDialog.getOpenFileNames(self, T('음원 열기'), '', flt)
        if files:
            self.add_paths(files, play_first=not self.audio.is_busy())

    def _menu(self, pos):
        it = self.list.itemAt(pos)
        if it is None:
            return
        m = QMenu(self)
        a_play = m.addAction(T('재생')); m.addSeparator()
        on = it is self.cur and self.audio._is_playing
        a_in = m.addAction(T('시작 지점 = 지금 위치 (I)')); a_out = m.addAction(T('끝 지점 = 지금 위치 (O)'))
        a_in.setEnabled(on); a_out.setEnabled(on)
        a_mclr = m.addAction(T('시작·끝 지점 지우기')); a_mclr.setEnabled(bool(it.data(MARK)))
        m.addSeparator()
        a_sp = m.addAction(T('이 곡 예약 재생…')); a_sf = m.addAction(T('예약 페이드 정지…'))
        a_sc = m.addAction(T('예약 모두 지우기')); a_sc.setEnabled(bool(self.sched))
        m.addSeparator()
        a_del = m.addAction(T('목록에서 빼기')); a_dir = m.addAction(T('파일이 있는 폴더 열기'))
        a = m.exec_(self.list.viewport().mapToGlobal(pos))
        if a is a_play:
            self.play_item(it)
        elif a in (a_in, a_out):
            self.set_mark(0 if a is a_in else 1)
        elif a is a_mclr:
            self.marks.pop(it.data(Qt.UserRole), None); it.setData(MARK, None); self._show_next()
        elif a in (a_sp, a_sf):
            t, ok = QInputDialog.getText(self, T('예약'), T('몇 시에? (예 14:30)'))
            if ok and not self.schedule(t, 'play' if a is a_sp else 'fade', it):
                self.sub.setText(T('시각을 14:30 처럼 적어 주세요'))
        elif a is a_sc:
            self.sched.clear(); self._show_sched()
        elif a is a_del:
            if not it.isSelected():
                self.list.clearSelection(); it.setSelected(True)
            self.remove_selected()
        elif a is a_dir:
            subprocess.Popen(['explorer', '/select,', str(Path(it.data(Qt.UserRole)))])

    def toggle_fold(self):
        fold = not self.list.isHidden()
        if fold:
            self.open_h = self.height()
        self.list.setVisible(not fold); self.hint.setVisible(not fold); self.cb_lang.setVisible(not fold)
        self.b_fold.KEYS = ('펴기', '재생목록을 편다') if fold else ('접기', '재생목록을 접어 창을 작게 한다')
        self.b_fold.setText(T(self.b_fold.KEYS[0])); self.b_fold.setToolTip(T(self.b_fold.KEYS[1]))
        self.layout().activate()
        if fold:
            self.setFixedHeight(self.layout().minimumSize().height())
        else:
            self.setMinimumHeight(0); self.setMaximumHeight(16777215)
            self.resize(self.width(), max(self.open_h, 300))

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        self.add_paths(paths, play_first=not (self.cur and self.audio.is_busy()))

    # ── 재생
    def play_item(self, it):
        if it is None:
            return
        self.req += 1
        req, path = self.req, it.data(Qt.UserRole)
        self.audio.stop()
        self.cur, self.loading = it, True
        self.list.clearSelection(); self.list.setCurrentItem(it)
        self.title.setText(it.text()); self.sub.setText(T('여는 중…'))
        self._mark()

        def work():
            ok, gain = False, 0.0
            try:
                if Path(path).exists() and core.playable_path(path):
                    gain = float(self.levels.get(path).get('gain_db', 0.0)); ok = True
            except Exception:
                ok = False
            self.ready.emit(req, path, gain, ok)
        threading.Thread(target=work, daemon=True).start()

    def _on_ready(self, req, path, gain, ok):
        if req != self.req or self.cur is None:
            return
        self.loading = False
        if not ok or not self.audio.load_and_play(path):
            self.sub.setText(T('이 파일은 열 수 없습니다'))
            self.cur.setForeground(Qt.darkGray)
            QTimer.singleShot(600, lambda: self.next(True, skip_repeat_one=True))
            return
        self.gain_db = gain
        mk = self.marks.get(path)
        if mk and mk[0] > 0:
            self.audio.seek(mk[0])                    # 정해 둔 시작 지점부터
        self.played.add(id(self.cur))
        self._apply_volume()
        total = self.audio._total_samples / max(1, self.audio._samplerate)
        self.seek.setRange(0, int(total * 10))
        self.b_play.setText('❚❚')
        self._prepare_next()

    def _prepare_next(self):
        """다음 곡을 미리 풀어 두고 레벨을 재 둔다 = 곡 사이가 안 뜬다."""
        row = self.list.row(self.cur) + 1
        if self.b_shuf.isChecked() or row >= self.list.count():
            return
        path = self.list.item(row).data(Qt.UserRole)
        cur = self.cur.data(Qt.UserRole)

        def work():
            try:
                core.playable_path(path); self.levels.get(path)
                prune_cache(keep=[core.playable_path(p, convert=False) for p in (cur, path)])
            except Exception:
                pass
        threading.Thread(target=work, daemon=True).start()

    def toggle(self):
        if self.loading:
            return
        if self.cur is not None and self.audio._is_playing:
            if self.audio.is_paused:
                self.audio.resume(); self.b_play.setText('❚❚')
            else:
                self.audio.pause(); self.b_play.setText('▶')
        else:
            self.play_item(self.list.currentItem() or self.list.item(0))

    def fade_stop(self):
        """사회자 말이 시작될 때 = 곡을 뚝 끊지 않고 천천히 내린 뒤 멈춘다"""
        if not (self.audio._is_playing and not self.audio._is_paused):
            return
        r = self.req
        self.sub.setText(T('페이드 중 · {}초 뒤 멈춤', FADE_MS // 1000))
        self.audio.fade_out(FADE_MS, and_stop=False)
        QTimer.singleShot(FADE_MS + 80, lambda: r == self.req and self._standby())

    def _standby(self):
        """페이드가 끝나면 멈추고 다음 곡을 골라 둔다 = Space 한 번이면 이어진다 (차플레이어 N)"""
        row = self.list.row(self.cur) if self.cur is not None else -1
        self.stop()
        n = self.list.count()
        if n:
            nx = self.list.item((row + 1) % n)
            self.cur = None; self._mark()                   # 멈춘 곡의 ▶ 를 지운다 = 눈에는 대기 곡 하나만
            self.list.clearSelection(); self.list.setCurrentItem(nx); nx.setSelected(True)
            self.title.setText(nx.text()); self.sub.setText(T('다음 곡 대기 · Space 로 시작'))

    def stop(self):
        self.req += 1; self.loading = False
        self.audio.stop()
        self.b_play.setText('▶'); self.seek.setValue(0); self.sub.setText(' '); self.time.setText('0:00 / 0:00'); self.remain.setText('—'); self.loud.setText(' ')

    def _row_ids(self):
        return [id(self.list.item(i)) for i in range(self.list.count())]

    def next(self, ended, skip_repeat_one=False):
        ids = self._row_ids()
        cur = self.list.row(self.cur) if self.cur is not None else -1
        played = {i for i, x in enumerate(ids) if x in self.played}
        rep = 'all' if (skip_repeat_one and self.repeat == 'one') else self.repeat
        if not ended and rep == 'off':
            rep = 'all'                        # 손으로 누른 다음 곡 = 끝에서 첫 곡으로 (멈추지 않는다)
        if skip_repeat_one and len(ids) <= 1:
            self.stop(); return
        i = pick_next(len(ids), cur, rep, self.b_shuf.isChecked(), played, ended)
        if i < 0:
            self.played.clear(); self.stop()
            if ended:
                self.sub.setText(T('목록 끝'))
            return
        if self.b_shuf.isChecked() and len(played) >= len(ids):
            self.played.clear()
        self.play_item(self.list.item(i))

    def prev(self):
        if self.cur is None:
            return
        if self.audio.position() > 3:
            self.audio.seek(0); return
        row = self.list.row(self.cur) - 1
        self.play_item(self.list.item(row if row >= 0 else self.list.count() - 1))

    def _nudge(self, sec):
        if self.audio._is_playing:
            self.audio.seek(max(0.0, self.audio.position() + sec))

    def _cycle_repeat(self):
        self.repeat = REPEAT[(REPEAT.index(self.repeat) + 1) % 3]
        self.b_rep.setText(T(REPEAT_TXT[self.repeat])); self.b_rep.KEYS = (REPEAT_TXT[self.repeat], self.b_rep.KEYS[1])
        self.b_rep.setStyleSheet('' if self.repeat == 'off' else 'background:#3b6cf6; border-color:#3b6cf6; color:#fff;')
        self._show_next()

    def volume_linear(self) -> float:
        base = self.vol.value() / 100
        g = self.gain_db if self.b_match.isChecked() else 0.0
        return base * 10 ** (g / 20)

    def _apply_volume(self, *_):
        self.audio.set_volume(self.volume_linear())
        self.vol_lbl.setText(T('소리 {}', self.vol.value()))
        if self.cur is not None and self.audio._is_playing:
            if not self.b_match.isChecked():
                self.sub.setText(T('크기 맞춤 끔 · 원래 크기 그대로'))
            elif abs(self.gain_db) < 0.5:
                self.sub.setText(T('크기 맞춤 · 이 곡은 그대로'))
            else:
                self.sub.setText(T('크기 맞춤 · 이 곡은 {}dB 줄여 틉니다' if self.gain_db < 0 else '크기 맞춤 · 이 곡은 {}dB 올려 틉니다', f'{abs(self.gain_db):.0f}'))

    def _show_next(self, *_):
        """카드 아래 「다음 ›」 = 지금 곡 다음에 저절로 넘어갈 곡"""
        n = self.list.count()
        cur = self.list.row(self.cur) if self.cur is not None else -1
        if n == 0:
            name, d = '—', 0
        elif self.b_shuf.isChecked():
            name, d = T('섞기 중 · 무작위'), 0
        elif self.repeat == 'one' and cur >= 0:
            name, d = T('같은 곡 다시 (한 곡 반복)'), 0
        elif cur + 1 < n or self.repeat == 'all':
            it = self.list.item((cur + 1) % n); name, d = it.text(), it.data(DUR) or 0
        else:
            name, d = T('목록 끝 · 여기서 멈춤'), 0
        self.next_name.setText(name); self.next_dur.setText(fmt(d) if d else '')

    def _mark(self):
        for i in range(self.list.count()):
            it = self.list.item(i)
            f = it.font(); f.setBold(it is self.cur); it.setFont(f); it.setData(NOW, it is self.cur)
            it.setForeground(QColor('#6ea0ff') if it is self.cur else QColor('#e6e8ec'))
        self._show_next()

    def _tick(self):
        if self.cur is None or self.loading:
            return
        if self.audio._is_playing or self.audio._stream is not None:
            if not self.audio.is_busy():          # 곡이 스스로 끝남
                self.next(True)
                return
            pos = self.audio.position()
            total = self.audio._total_samples / max(1, self.audio._samplerate)
            mk = self.marks.get(self.cur.data(Qt.UserRole))
            if mk and mk[1] and pos >= mk[1]:        # 정해 둔 끝 지점 = 곡이 끝난 것과 같다
                self.next(True); return
            if mk and mk[1]:
                total = min(total, mk[1])
            if not self.seek.isSliderDown():
                self.seek.setValue(int(pos * 10))
            self.time.setText(f'{fmt(pos)} / {fmt(total)}')
            self.remain.setText('-' + fmt(max(0.0, total - pos)))
            self._show_loud()

    def _show_loud(self):
        v = self.meter.loud_now() if hasattr(self.meter, 'loud_now') else None
        if v is None or v < -60:
            self.loud.setText(' '); return
        c = '#5fd38d' if abs(v - TARGET_LUFS) <= 2 else ('#f0b429' if v > TARGET_LUFS else '#8b93a1')
        self.loud.setText(f'<span style="color:{c}">{v:.0f} LUFS</span>')

    # ── 차플레이어에서 가져온 것 (2026-11-27 소리곰 CHA Player)
    def set_mark(self, which):
        """which 0 = 시작 지점, 1 = 끝 지점 = 지금 재생 위치"""
        if self.cur is None or not self.audio._is_playing:
            return
        p = self.cur.data(Qt.UserRole); pos = round(self.audio.position(), 1)
        mk = list(self.marks.get(p, [0.0, 0.0]))
        mk[which] = pos
        if mk[1] and mk[1] <= mk[0]:
            mk[1] = 0.0 if which == 0 else mk[1]
            if which == 1:
                mk[0] = 0.0
        self.marks[p] = mk; self.cur.setData(MARK, tuple(mk))
        self.sub.setText(T('시작 지점 {} 로 정함' if which == 0 else '끝 지점 {} 로 정함', fmt(pos)))

    def schedule(self, hhmm, what, it=None):
        """오늘(지났으면 내일) hh:mm 에 what('play' = 그 곡 재생, 'fade' = 페이드 정지)"""
        import datetime as dt
        m = re.fullmatch(r'\s*(\d{1,2})\s*[:시.]\s*(\d{1,2})\s*분?\s*', hhmm or '')
        if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
            return False
        now = dt.datetime.now()
        at = now.replace(hour=int(m.group(1)), minute=int(m.group(2)), second=0, microsecond=0)
        if at <= now:
            at += dt.timedelta(days=1)
        self.sched.append((at, what, it.data(Qt.UserRole) if it is not None else None))
        self.sched.sort(key=lambda x: x[0]); self._show_sched()
        return True

    def _check_sched(self):
        import datetime as dt
        now = dt.datetime.now()
        while self.sched and self.sched[0][0] <= now:
            at, what, path = self.sched.pop(0)
            if what == 'fade':
                self.fade_stop()
            else:
                it = next((self.list.item(i) for i in range(self.list.count()) if self.list.item(i).data(Qt.UserRole) == path), None)
                if it is not None:
                    self.play_item(it)
            self._show_sched()

    def _show_sched(self):
        if not self.sched:
            self.hint.setText(T('Space 재생 · N 페이드→다음 대기 · 1~9 바로 · I/O 시작·끝 지점')); self.hint.setStyleSheet(''); return
        at, what, path = self.sched[0]
        name = pretty(Path(path).stem) if path else ''
        more = T(' 외 {}건', len(self.sched) - 1) if len(self.sched) > 1 else ''
        self.hint.setText(T('⏰ 예약 {} · ', f'{at:%H:%M}') + (f'▶ {name}' if what == 'play' else T('페이드 정지')) + more)
        self.hint.setStyleSheet('color:#f0b429;')

    def _fill_lists(self):
        self.cb_list.blockSignals(True); self.cb_list.clear()
        for n in self.lists:
            self.cb_list.addItem(T(n) if n == '기본' else n, n)      # 보이는 글자만 번역 · 저장 이름은 그대로
        self.cb_list.addItem(T('＋ 새 목록…'), None)
        self.cb_list.setCurrentIndex(max(0, self.cb_list.findData(self.list_name))); self.cb_list.blockSignals(False)

    def _cur_paths(self):
        return [self.list.item(i).data(Qt.UserRole) for i in range(self.list.count())]

    def _pick_list(self, i):
        name = self.cb_list.itemData(i)
        if name is None:
            name, ok = QInputDialog.getText(self, T('새 목록'), T('목록 이름 (예 1부 입장)'))
            if not ok or not name.strip():
                self._fill_lists(); return
        self.switch_list(name.strip())

    def switch_list(self, name):
        """다른 목록으로 = 지금 목록은 그대로 저장해 둔다. 재생 중이면 바꾸지 않는다 (현장 소리를 끊지 않는다)"""
        if name == self.list_name:
            return True
        if self.audio._is_playing or self.loading:
            self.sub.setText(T('재생 중엔 목록을 바꾸지 않습니다 · 정지 뒤에')); self._fill_lists(); return False
        self.lists[self.list_name] = self._cur_paths()
        self.list_name = name; self.lists.setdefault(name, [])
        self.cur = None; self.played.clear(); self.list.clear()
        self.add_paths([p for p in self.lists[name] if Path(p).exists()])
        self._count(); self._fill_lists(); self._show_next()
        return True

    # ── 화면 언어 (12-09 arddong 「5개국 언어를 고를 수 있게」)
    def set_language(self, code):
        """재생을 끊지 않고 글자만 바꾼다. 빈 칸은 한국어로 남는다."""
        set_lang(code)
        self.cb_lang.setCurrentIndex(max(0, self.cb_lang.findData(get_lang())))
        self.cb_lang.setToolTip(T('화면 언어'))
        self.setWindowTitle(T('아드뮤'))
        for b in (self.b_prev, self.b_play, self.b_stop, self.b_next, self.b_fade, self.b_rep, self.b_shuf,
                  self.b_match, self.b_open, self.b_clear, self.b_fold):
            text, tip = b.KEYS
            if b not in (self.b_prev, self.b_play, self.b_stop, self.b_next):   # 기호 단추는 글자를 그대로
                b.setText(T(text))
            b.setToolTip(T(tip, FADE_MS // 1000) if '{}' in tip else T(tip))
        self.cb_list.setToolTip(T('목록 고르기 · 행사·순서마다 따로 (재생 중엔 바꾸지 않는다)'))
        self.now_lbl.setText(T('지금 재생')); self.next_cap.setText(T('다음 ›'))
        self.loud.setToolTip(T('지금 나가는 소리 크기 (약 3초 평균). 목표 {} LUFS ±2 = 초록', f'{TARGET_LUFS:.0f}'))
        self.meter.setToolTip(T(self.meter.TIP))
        self._count(); self._apply_volume(); self._show_next(); self._show_sched(); self._fill_lists()
        if self.cur is None:
            self.title.setText(T('▶ 를 누르면 재생합니다') if self.list.count() else T('재생할 곡이 없습니다'))
        self.list.viewport().update()

    # ── 기억
    def _load_state(self):
        try:
            s = json.loads(STATE_F.read_text(encoding='utf-8'))
        except Exception:
            return
        self.marks = {k: list(v) for k, v in (s.get('marks') or {}).items() if isinstance(v, list) and len(v) == 2}
        self.lists = s.get('lists') or {'기본': []}
        self.list_name = s.get('list_name') if s.get('list_name') in self.lists else '기본'
        self.lists.setdefault(self.list_name, [])
        self.set_language(s.get('lang') or system_lang())
        self._fill_lists()
        self.add_paths([p for p in s.get('list', []) if Path(p).exists()])
        self.vol.setValue(int(s.get('vol', 80)))
        self.b_shuf.setChecked(bool(s.get('shuffle')))
        self.b_match.setChecked(bool(s.get('match', True)))
        while self.repeat != s.get('repeat', 'off') and s.get('repeat') in REPEAT:
            self._cycle_repeat()
        if 0 <= s.get('row', -1) < self.list.count():
            self.list.setCurrentRow(s['row'])
        g = s.get('geo')
        if isinstance(g, list) and len(g) == 4:
            self.resize(max(SIZE_MIN_W, g[2]), max(200, g[3]))
            if any(sc.availableGeometry().contains(g[0] + 40, g[1] + 20) for sc in QApplication.screens()):
                self.move(g[0], g[1])               # 그 자리가 지금도 화면 안일 때만
        if s.get('fold'):
            self.toggle_fold()

    def closeEvent(self, e):
        fold = self.list.isHidden()
        s = {'list': [self.list.item(i).data(Qt.UserRole) for i in range(self.list.count())],
             'row': self.list.row(self.cur) if self.cur is not None else self.list.currentRow(),
             'vol': self.vol.value(), 'shuffle': self.b_shuf.isChecked(),
             'match': self.b_match.isChecked(), 'repeat': self.repeat, 'fold': fold,
             'lang': get_lang(), 'marks': self.marks, 'lists': {**self.lists, self.list_name: self._cur_paths()}, 'list_name': self.list_name,
             'geo': [self.x(), self.y(), self.width(), self.open_h if fold else self.height()]}
        try:
            STATE_F.write_text(json.dumps(s, ensure_ascii=False), encoding='utf-8')
        except OSError:
            pass
        self.audio.stop()
        e.accept()


def main():
    try:                                   # 꺼질 때 까닭을 남긴다 = %LOCALAPPDATA%\ArdMusic\crash.log
        import faulthandler, traceback
        STATE_F.parent.mkdir(parents=True, exist_ok=True)
        _cf = open(STATE_F.parent / 'crash.log', 'a', encoding='utf-8')
        faulthandler.enable(_cf)
        sys.excepthook = lambda t, v, tb: (_cf.write(__import__('time').strftime('%m-%d %H:%M:%S ') + ''.join(traceback.format_exception(t, v, tb))), _cf.flush())
    except Exception:
        pass
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    app = QApplication(sys.argv)
    app.setApplicationName(APP)
    # 이미 켜져 있으면 받은 파일만 넘기고 끝낸다 (파일을 두 번 누를 때마다 창이 늘지 않게)
    sock = QLocalSocket(); sock.connectToServer(SERVER)
    if sock.waitForConnected(300):
        try:
            import ctypes
            ctypes.windll.user32.AllowSetForegroundWindow(-1)     # 켜져 있던 창이 앞으로 나올 수 있게 넘겨준다
        except Exception:
            pass
        sock.write(json.dumps(args).encode('utf-8')); sock.waitForBytesWritten(1000); sock.disconnectFromServer()
        return 0
    QLocalServer.removeServer(SERVER)
    server = QLocalServer(); server.listen(SERVER)
    win = Player()

    def incoming():
        c = server.nextPendingConnection()
        c.waitForReadyRead(1000)
        try:
            paths = json.loads(bytes(c.readAll()).decode('utf-8'))
        except Exception:
            paths = []
        c.disconnectFromServer()
        if paths:
            win.add_paths(paths, play_first=True)
        win.setWindowState(win.windowState() & ~Qt.WindowMinimized)
        win.show(); win.raise_(); win.activateWindow()
    server.newConnection.connect(incoming)
    win.show()
    if args:
        win.add_paths(args, play_first=True)
    return app.exec_()


if __name__ == '__main__':
    sys.exit(main())
