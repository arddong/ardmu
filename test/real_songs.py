# arddong 아드뮤 실제 음원 시험 = PC 에 있는 진짜 곡들의 크기를 재고 맞춘 뒤 차이를 잰다 (소리는 안 낸다)
import os, sys, tempfile, time
from pathlib import Path
os.environ['ARDMU_STORE'] = tempfile.mkdtemp(prefix='ardmu_real_')
sys.path.insert(0, str(Path(__file__).parent.parent / 'src'))
import numpy as np, soundfile as sf, ardmu
roots = [Path(a) for a in sys.argv[1:]]
files = []
for r in roots:
    files += [f for f in r.rglob('*') if f.suffix.lower() in ('.mp3', '.m4a', '.wav', '.flac') and 1e6 < f.stat().st_size < 3e7]
rng = np.random.default_rng(7); files = [files[i] for i in rng.permutation(len(files))[:12]]
lv = ardmu.Levels(); before, after, tms = [], [], []
for f in files:
    t = time.time(); r = lv.get(str(f)); tms.append(time.time() - t)
    if r.get('lufs') is None:
        print('  못 잼', f.name[:40], r.get('error', '')); continue
    y, sr = sf.read(ardmu.core.playable_path(str(f)), dtype='float32', always_2d=True)
    full = ardmu.lufs(y, sr); out = np.clip(y * 10 ** (r['gain_db'] / 20), -1, 1); a = ardmu.lufs(out, sr)
    clip = float((np.abs(y * 10 ** (r['gain_db'] / 20)) > 1).mean()) * 100
    before.append(full); after.append(a)
    print(f"  {f.suffix[1:]:4s} 원래 {full:6.1f} · 게인 {r['gain_db']:+5.1f} · 맞춘 뒤 {a:6.1f} LUFS · 넘친 표본 {clip:.4f}% · 준비 {tms[-1]:.1f}초")
print(f'곡 {len(before)}개 · 맞추기 전 폭 {max(before)-min(before):.1f} dB · 맞춘 뒤 폭 {max(after)-min(after):.1f} dB · 준비 시간 중앙 {sorted(tms)[len(tms)//2]:.1f}초 최대 {max(tms):.1f}초')
