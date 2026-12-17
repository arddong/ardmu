# arddong 아드뮤 화면 글자 다국어 = lang/*.json 언어 파일을 읽고 언어를 고른다
# 키 = 한국어 원문. 언어 추가 = lang/<코드>.json 하나만 더 넣으면 된다 (_code·_name·strings)
# 공연 공통어(재생·정지·페이드·큐…)는 arddong 공연 도구들(Glow 등)과 같은 용어표를 따른다
# 값이 없는 문장은 한국어로 보인다(빠진 번역은 시험이 잡는다)
import json
import locale
import sys
from pathlib import Path

ORDER = ['ko', 'en', 'ja', 'zh-CN', 'es', 'pt', 'ar']     # 고르기 칸 순서 · 여기 없는 새 언어는 뒤에 붙는다


def _lang_dir():
    base = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent))
    return base / 'lang'


def _load():
    table, names = {}, {'ko': '한국어'}
    for f in sorted(_lang_dir().glob('*.json')):
        try:
            d = json.loads(f.read_text(encoding='utf-8'))
            code = d['_code']
            table[code] = dict(d['strings'])
            names[code] = d.get('_name', code)
        except (OSError, ValueError, KeyError, TypeError):
            continue
    codes = [c for c in ORDER if c in names] + sorted(c for c in names if c not in ORDER)
    return table, [(c, names[c]) for c in codes]


STRINGS, LANGS = _load()
_lang = 'ko'


def set_lang(code):
    global _lang
    _lang = code if code in dict(LANGS) else 'ko'


def get_lang():
    return _lang


def lang_from_tag(tag):
    """ja_JP → ja · zh_CN → zh-CN · zh_TW → 한국어(번체 없음) · pt_BR → pt · 없는 언어 → 한국어"""
    tag = (tag or '').replace('-', '_')
    codes = dict(LANGS)
    if tag.lower().startswith('zh'):
        return 'zh-CN' if tag.upper().endswith(('CN', 'SG', 'HANS')) and 'zh-CN' in codes else 'ko'
    code = tag.split('_')[0].lower()
    return code if code in codes else 'ko'


def system_lang():
    """첫 실행 = 윈도우 화면 언어를 따른다."""
    try:
        import ctypes
        tag = locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage(), '')
    except (AttributeError, OSError):
        tag = locale.getlocale()[0] or ''
    return lang_from_tag(tag)


def T(s, *a):
    """한국어 원문 s 를 지금 언어로. a 가 있으면 {} 자리에 채운다."""
    t = s if _lang == 'ko' else STRINGS.get(_lang, {}).get(s, s)
    return t.format(*a) if a else t


tr = T          # 공통 규약 이름 (Glow 와 같은 꼴 tr("한국어원문"))
