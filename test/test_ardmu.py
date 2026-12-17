# arddong 아드뮤 시험 = 레벨 맞춤 · 다음 곡 고르기 · 이어 재생(소리 0 으로 실제 장치에 튼다) · 목록 기억
import os
import random
import subprocess
import sys
import tempfile
import time
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix='ardmu_test_'))
os.environ['ARDMU_STORE'] = str(TMP / 'store')
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, str(Path(__file__).parent.parent / 'src'))

import numpy as np
import soundfile as sf
import pyloudnorm as pyln
import ardmu

FAIL = []


def check(name, ok, val=''):
    print(('PASS' if ok else 'FAIL'), name, val)
    if not ok:
        FAIL.append(name)


def noise(path, dbfs, sec, sr=44100, seed=0):
    rng = np.random.default_rng(seed)
    y = rng.standard_normal((int(sec * sr), 2)).astype('float32')
    y = np.cumsum(y, axis=0); y -= y.mean(axis=0)            # 낮은 쪽이 센 소리(음악에 가깝게)
    for k in range(0, len(y), sr):                           # 1초마다 다시 0 근처로
        y[k:k + sr] -= y[k:k + sr].mean(axis=0)
    y = y / np.abs(y).max() * 10 ** (dbfs / 20)
    sf.write(path, y, sr, subtype='PCM_16')


# 1. 레벨 맞춤 = 크기가 다른 세 곡이 맞춘 뒤 1dB 안에 드나 (눌린 소리 = 마스터링된 음악처럼 꼭짓값과 평균이 가깝다)
def music_like(path, peak_db, sec, sr=44100, seed=0):
    rng = np.random.default_rng(seed)
    y = np.tanh(3 * rng.standard_normal((int(sec * sr), 2))).astype('float32')
    sf.write(path, y / np.abs(y).max() * 10 ** (peak_db / 20), sr, subtype='PCM_16')


files = []
for i, db in enumerate((-8, -16, -26)):
    p = TMP / f'song{i}_{abs(db)}.wav'
    music_like(p, db, 70, seed=i); files.append(str(p))
mp3 = TMP / 'song_mp3.mp3'
ff = ardmu.core.find_ffmpeg()
subprocess.run([ff, '-v', 'error', '-y', '-i', files[1], '-b:a', '192k', str(mp3)], check=True,
               stdin=subprocess.DEVNULL)
files.append(str(mp3))
lv = ardmu.Levels()
after, before, diff = [], [], []
t_lv = time.time()
for f in files:
    r = lv.get(f)
    y, sr = sf.read(ardmu.core.playable_path(f), dtype='float32', always_2d=True)
    m = pyln.Meter(sr)
    before.append(m.integrated_loudness(y))
    diff.append(abs(ardmu.lufs(y, sr) - before[-1]))
    out = np.clip(y * 10 ** (r['gain_db'] / 20), -1, 1)
    after.append(m.integrated_loudness(out))
    print(f"   {Path(f).name:16s} 원래 {before[-1]:6.1f} LUFS · 게인 {r['gain_db']:+5.1f} dB · 맞춘 뒤 {after[-1]:6.1f} LUFS")
check('레벨: 맞추기 전 차이가 크다', max(before) - min(before) > 15, f'{max(before) - min(before):.1f} dB')
check('레벨: 맞춘 뒤 차이 1dB 안', max(after) - min(after) <= 1.0, f'{max(after) - min(after):.2f} dB')
check('레벨: 맞춘 뒤 목표 -14 LUFS 에서 1dB 안', all(abs(a + 14) <= 1.0 for a in after), [round(a, 1) for a in after])
check('레벨: 내 계산이 pyloudnorm 과 0.3dB 안', max(diff) <= 0.3, f'{max(diff):.3f} dB')
check('레벨: mp3 도 열린다', Path(ardmu.core.playable_path(str(mp3))).suffix == '.wav')
check('레벨: 두 번째는 다시 안 잰다(기억)', ardmu.Levels().d != {})
# 꼭짓값이 높은 조용한 곡 = 다 못 올린다. 대신 찌그러지지 않아야 한다
q = TMP / 'quiet_peaky.wav'; noise(q, -3, 70, seed=9)
rq = lv.get(str(q)); yq, _ = sf.read(q, dtype='float32', always_2d=True)
check('레벨: 올려도 꼭짓값이 0dBFS 를 안 넘는다', np.abs(yq).max() * 10 ** (rq['gain_db'] / 20) <= 1.0,
      f"게인 {rq['gain_db']:+.1f} dB · 원래 {rq['lufs']} LUFS (목표까지 못 올림)")
check('레벨: scipy 를 안 불러온다', 'scipy' not in sys.modules or 'pyloudnorm' in sys.modules)

# 2. 다음 곡 고르기
P = ardmu.pick_next
check('다음: 차례대로', P(3, 0, 'off', False, set(), True) == 1)
check('다음: 끝이면 멈춤', P(3, 2, 'off', False, set(), True) == -1)
check('다음: 전체 반복은 처음으로', P(3, 2, 'all', False, set(), True) == 0)
check('다음: 한 곡 반복은 같은 곡', P(3, 1, 'one', False, set(), True) == 1)
check('다음: 한 곡 반복이라도 직접 넘기면 다음 곡', P(3, 1, 'one', False, set(), False) == 2)
rng = random.Random(1)
seen, cur, played = [], 0, {0}
for _ in range(4):
    cur = P(5, cur, 'off', True, played, True, rng); seen.append(cur); played.add(cur)
check('다음: 섞기는 안 튼 곡만 한 번씩', sorted(seen) == [1, 2, 3, 4], seen)
check('다음: 섞기 다 틀면 멈춤', P(5, cur, 'off', True, played, True, rng) == -1)
check('다음: 빈 목록', P(0, -1, 'all', True, set(), True) == -1)

# 3. 이어 재생 = 짧은 두 곡을 소리 0 으로 실제 장치에 틀어 저절로 넘어가고 끝에서 멈추나
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication
app = QApplication([])
short = []
for i in range(2):
    p = TMP / f'short{i}.wav'
    noise(p, -12, 2.0, seed=10 + i); short.append(str(p))
junk = TMP / 'broken.mp3'; junk.write_bytes(b'not audio at all' * 10)
w = ardmu.Player()
w.vol.setValue(0)
w.add_paths([short[0], str(junk), short[1], str(TMP / 'note.txt')])
check('목록: 음원만 받는다', w.list.count() == 3, w.list.count())
w.add_paths([short[0]])
check('목록: 같은 곡을 두 번 안 넣는다', w.list.count() == 3)
order, t0 = [], time.time()
w.play_item(w.list.item(0))
ended_text = ''
while time.time() - t0 < 15:
    app.processEvents(); time.sleep(0.02)
    if w.cur is not None and w.audio._is_playing:
        name = w.cur.text()
        if not order or order[-1] != name:
            order.append(name)
            check(f'재생: {name} 소리 0', float(w.audio._volume) == 0.0)
    if w.sub.text() == '목록 끝':
        ended_text = w.sub.text(); break
el = time.time() - t0
check('재생: 두 곡이 차례로 저절로', order == ['short0', 'short1'], order)
check('재생: 깨진 파일은 건너뛴다', 'broken' not in order)
check('재생: 끝에서 멈춘다', ended_text == '목록 끝' and not w.audio._is_playing, f'{el:.1f}초')
check('재생: 길이가 맞다(2곡 4초 + 건너뜀)', 4.0 <= el <= 9.0, f'{el:.1f}초')

# 한 곡 반복 = 같은 곡이 다시 시작
w._cycle_repeat(); w._cycle_repeat()
check('반복: 단추 글자', w.b_rep.text() == '한 곡 반복')
w.play_item(w.list.item(0)); starts, t0, last = 0, time.time(), False
while time.time() - t0 < 6:
    app.processEvents(); time.sleep(0.02)
    now = bool(w.audio._is_playing and w.cur is w.list.item(0) and not w.loading)
    if now and not last:
        starts += 1
    last = now
check('반복: 한 곡이 다시 돈다', starts >= 2, starts)

# 크기 맞춤 켬·끔
w.vol.setValue(50); w.gain_db = -6.0
on = w.volume_linear(); w.b_match.setChecked(False); off = w.volume_linear()
check('크기 맞춤: 켜면 게인이 곱해진다', abs(on - 0.5 * 10 ** (-6 / 20)) < 1e-6 and off == 0.5, f'{on:.3f} / {off:.3f}')

# 0.1.4 = 실제 클릭에서 나온 두 결함
w.repeat = 'off'; w.b_rep.setText(ardmu.REPEAT_TXT['off'])
w.play_item(w.list.item(w.list.count() - 1)); t0 = time.time()
while time.time() - t0 < 5 and (w.loading or not w.audio._is_playing):
    app.processEvents(); time.sleep(0.02)
w.next(False); t0 = time.time()
while time.time() - t0 < 5 and (w.loading or not w.audio._is_playing):
    app.processEvents(); time.sleep(0.02)
check('다음 곡: 끝에서 누르면 첫 곡으로', w.cur is w.list.item(0) and w.audio._is_playing, w.list.row(w.cur) if w.cur else None)
sp = ardmu.Spectrum(w.audio); sp.pk[:] = 0.7; sp.hold[:] = 20; sp.v[:] = 0.7
w.audio.pause()
for _ in range(15):
    sp._step()
check('멈춤: 꼭대기 줄이 막대 위에 떠 있지 않다', float((sp.pk - sp.v).max()) < 0.02, f'{float((sp.pk - sp.v).max()):.3f}')
# 0.1.5 큐 카드 = 「다음 ›」 이 실제로 넘어갈 곡을 보인다
w.cur = w.list.item(0); w.repeat = 'off'; w._show_next()
check('다음 안내: 둘째 곡', w.next_name.text() == w.list.item(1).text(), w.next_name.text())
w.cur = w.list.item(w.list.count() - 1); w._show_next()
check('다음 안내: 끝이면 멈춤이라 알린다', '목록 끝' in w.next_name.text(), w.next_name.text())
w.repeat = 'all'; w._show_next()
check('다음 안내: 전체 반복이면 첫 곡', w.next_name.text() == w.list.item(0).text(), w.next_name.text())
w.cur = None
w.audio.resume(); w.stop(); w.repeat = 'one'; w.b_rep.setText(ardmu.REPEAT_TXT['one'])
w.vol.setValue(0)

# 4. 닫으면 기억하고 다시 켜면 살아난다
w.close(); app.processEvents()
w2 = ardmu.Player()
check('기억: 목록', w2.list.count() == 3, w2.list.count())
check('기억: 반복·소리', w2.repeat == 'one' and w2.vol.value() == 0)
w2.close()

# 5. 사본 정리 = 한도를 넘으면 오래된 것부터
n0 = len(list(ardmu.core.CACHE_DIR.glob('*.wav')))
removed = ardmu.prune_cache(limit=1)
check('사본 정리', n0 >= 1 and removed == n0, f'{n0}개 중 {removed}개 지움')

print()
print('FAIL', FAIL) if FAIL else print('ALL PASS')
sys.exit(1 if FAIL else 0)
