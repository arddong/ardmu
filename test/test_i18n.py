# arddong 아드뮤 5개국어 시험 = 언어마다 화면을 찍고, 남은 한글 글자와 빠진 번역을 센다
import os, sys, json, re, tempfile
from pathlib import Path
os.environ['ARDMU_STORE'] = tempfile.mkdtemp(prefix='ardmu_i18n_')
SRC = Path(__file__).resolve().parent.parent / 'src'
sys.path.insert(0, str(SRC))
sys.stdout.reconfigure(encoding='utf-8')
import numpy as np, soundfile as sf
from PyQt5.QtWidgets import QApplication, QPushButton, QLabel
app = QApplication(sys.argv)
import ardmu, ardmu_i18n as i18n

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix='ardmu_shots_'))
OUT.mkdir(parents=True, exist_ok=True)
tone = Path(os.environ['ARDMU_STORE']) / '01_festival_intro.wav'
sf.write(tone, (0.1 * np.sin(2 * np.pi * 440 * np.arange(44100 * 3) / 44100)).astype(np.float32), 44100)

res = []
def chk(name, cond):
    res.append(bool(cond)); print(('통과' if cond else '실패'), name)

# 1 언어 파일 = 7개 언어가 읽히고, 모든 파일이 같은 원문을 다 갖고, {} 개수가 원문과 같다
codes = [c for c, _ in i18n.LANGS]
chk(f'언어 7개 읽힘 ({codes})', codes == ['ko', 'en', 'ja', 'zh-CN', 'es', 'pt', 'ar'])
KEYS = set(i18n.STRINGS['en'])
miss = [(k, l) for l, t in i18n.STRINGS.items() for k in KEYS if not t.get(k)]
extra = [(k, l) for l, t in i18n.STRINGS.items() for k in t if k not in KEYS]
bad = [(k, l) for l, t in i18n.STRINGS.items() for k, s in t.items() if s.count('{}') != k.count('{}')]
chk(f'원문 {len(KEYS)}문장 × {len(i18n.STRINGS)}언어 빈칸 0 (빈칸 {len(miss)} · 남는 키 {len(extra)})', not miss and not extra)
chk(f'{{}} 자리 수 원문과 같음 (어긋남 {len(bad)})', not bad)
# 1-2 첫 실행 언어 = 윈도우 언어 태그 → 우리 언어
want = {'ko_KR': 'ko', 'en_US': 'en', 'ja_JP': 'ja', 'zh_CN': 'zh-CN', 'zh_TW': 'ko', 'es_ES': 'es', 'pt_BR': 'pt', 'ar_SA': 'ar', 'de_DE': 'ko', '': 'ko'}
got = {t: i18n.lang_from_tag(t) for t in want}
chk(f'윈도우 언어 따라가기 {sum(got[t] == want[t] for t in want)}/{len(want)}', got == want)
chk('tr = T (공통 규약 이름)', i18n.tr is i18n.T)
# 1-3 공연 공통어 = _공정\i18n_show_terms.md 와 같은 말 (Glow 와 불일치 방지)
TERMS = {'재생': ('Play', '再生', '播放'), '정지': ('Stop', '停止', '停止'), '열기': ('Open', '開く', '打开')}
off = [(k, l) for k, v in TERMS.items() for l, w in zip(('en', 'ja', 'zh-CN'), v) if i18n.STRINGS[l].get(k) != w]
chk(f'공통 용어 재생·정지·열기 표와 같음 (다름 {off})', not off)

# 2 코드에서 T() 로 부르는 원문이 모두 번역표에 있다
src = (SRC / 'ardmu.py').read_text(encoding='utf-8')
used = set(re.findall(r"T\('((?:[^'\\]|\\.)*)'", src)) | set(re.findall(r"KEYS = \('([^']*)', '([^']*)'\)", src) and sum(re.findall(r"KEYS = \('([^']*)', '([^']*)'\)", src), ()))
used |= {k for k in re.findall(r"btn\('([^']*)'", src)} | {k for k in re.findall(r"btn\('[^']*', [^,]+, '([^']*)'", src)}
used |= set(ardmu.REPEAT_TXT.values())
used = {u.encode('utf-8').decode('unicode_escape').encode('latin-1').decode('utf-8') if '\\n' in u else u for u in used}
nokey = sorted(u for u in used if re.search('[가-힣]', u) and u not in i18n.STRINGS['en'])
chk(f'코드가 부르는 한글 원문이 전부 번역표에 있음 (없음 {len(nokey)})', not nokey)
for u in nokey:
    print('   없음 =', repr(u))

# 3 언어마다 화면 = 보이는 글자에 한글이 남지 않음 + 사진
w = ardmu.Player(); w.show(); w.resize(440, 600)
w.add_paths([str(tone)])
for code, name in i18n.LANGS:
    w.set_language(code); app.processEvents()
    texts = [x.text() for x in w.findChildren(QLabel) + w.findChildren(QPushButton) if x.isVisible()]
    texts += [x.toolTip() for x in w.findChildren(QPushButton)] + [w.windowTitle(), w.cb_list.currentText()]
    ko = [t for t in texts if re.search('[가-힣]', t) and not t.endswith('festival intro')]
    if code != 'ko':
        chk(f'{name}: 화면에 한글 0 (남음 {len(ko)})', not ko)
        for t in ko:
            print('   남음 =', repr(t))
    w.grab().save(str(OUT / f'ardmu_{code}.png'))
# 4 고른 언어를 기억 = 닫았다 켜면 그 언어
w.set_language('es'); w.close()
st = json.loads((Path(os.environ['ARDMU_STORE']) / 'state.json').read_text(encoding='utf-8'))
chk('닫을 때 언어 저장 (es)', st.get('lang') == 'es')
w2 = ardmu.Player()
chk('다시 켜면 스페인어로', i18n.get_lang() == 'es' and w2.b_open.text() == 'Abrir')
w2.close()
print('사진 =', OUT)
print('== 실패', res.count(False), '/', len(res))
sys.exit(1 if False in res else 0)
