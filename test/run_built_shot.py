# arddong 아드뮤 빌드본(exe)을 언어 기억 파일과 함께 띄워 창을 찍는다 = 언어 파일이 묶음에서 읽히는지 실물 확인
import os, sys, json, time, tempfile, subprocess, ctypes
from ctypes import wintypes
from pathlib import Path
sys.stdout.reconfigure(encoding='utf-8')
exe = Path(__file__).resolve().parent.parent / '_build' / 'dist' / 'ArdMusic' / 'ArdMusic.exe'
lang, out = sys.argv[1], Path(sys.argv[2])
store = Path(tempfile.mkdtemp(prefix='ardmu_built_'))
(store / 'state.json').write_text(json.dumps({'lang': lang}), encoding='utf-8')
env = dict(os.environ, ARDMU_STORE=str(store))
p = subprocess.Popen([str(exe)], env=env)
u = ctypes.windll.user32
hwnd = None
for _ in range(60):
    time.sleep(0.5)
    found = []
    def cb(h, _):
        pid = wintypes.DWORD(); u.GetWindowThreadProcessId(h, ctypes.byref(pid))
        if pid.value == p.pid and u.IsWindowVisible(h):
            found.append(h)
        return True
    u.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)(cb), 0)
    if found:
        hwnd = found[0]; break
time.sleep(2)
title = ''
if hwnd:
    buf = ctypes.create_unicode_buffer(256); u.GetWindowTextW(hwnd, buf, 256); title = buf.value
    # 가려져도 창 자체를 찍는다 = PrintWindow(PW_RENDERFULLCONTENT)
    r = wintypes.RECT(); u.GetWindowRect(hwnd, ctypes.byref(r))
    w, h = r.right - r.left, r.bottom - r.top
    g = ctypes.windll.gdi32
    hdc = u.GetWindowDC(hwnd); mdc = g.CreateCompatibleDC(hdc); bmp = g.CreateCompatibleBitmap(hdc, w, h)
    g.SelectObject(mdc, bmp); u.PrintWindow(hwnd, mdc, 2)
    from PIL import Image
    class BIH(ctypes.Structure):
        _fields_ = [('biSize', wintypes.DWORD), ('biWidth', ctypes.c_long), ('biHeight', ctypes.c_long), ('biPlanes', wintypes.WORD),
                    ('biBitCount', wintypes.WORD), ('biCompression', wintypes.DWORD), ('biSizeImage', wintypes.DWORD),
                    ('a', ctypes.c_long), ('b', ctypes.c_long), ('c', wintypes.DWORD), ('d', wintypes.DWORD)]
    bi = BIH(ctypes.sizeof(BIH), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
    buf2 = ctypes.create_string_buffer(w * h * 4)
    g.GetDIBits(mdc, bmp, 0, h, buf2, ctypes.byref(bi), 0)
    Image.frombuffer('RGBA', (w, h), buf2, 'raw', 'BGRA', 0, 1).convert('RGB').save(out)
    g.DeleteObject(bmp); g.DeleteDC(mdc); u.ReleaseDC(hwnd, hdc)
print('창', bool(hwnd), '제목', title, '사진', out)
p.terminate()
try:
    p.wait(5)
except Exception:
    p.kill()
