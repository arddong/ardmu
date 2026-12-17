# arddong 아드뮤 창을 찾아 창 자체를 찍는다 = 다른 창에 가려져 있어도 찍힌다 (인자 = 저장할 png)
import ctypes
import ctypes.wintypes as wt
import sys
from PIL import Image

u, g = ctypes.windll.user32, ctypes.windll.gdi32
ctypes.windll.shcore.SetProcessDpiAwareness(2)
found = []


def cb(h, l):
    b = ctypes.create_unicode_buffer(200)
    u.GetWindowTextW(h, b, 200)
    pid = wt.DWORD()
    u.GetWindowThreadProcessId(h, ctypes.byref(pid))
    if b.value == '아드뮤' and u.IsWindowVisible(h):
        found.append((h, pid.value))
    return True


u.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)(cb), 0)
print('windows', found)
if not found:
    sys.exit(1)
h = found[0][0]
r = wt.RECT()
u.GetWindowRect(h, ctypes.byref(r))
w, ht = r.right - r.left, r.bottom - r.top
u.GetDC.restype = wt.HDC
g.CreateCompatibleDC.restype = wt.HDC
g.CreateCompatibleBitmap.restype = wt.HBITMAP
hdc = u.GetDC(h)
mdc = g.CreateCompatibleDC(wt.HDC(hdc))
bmp = g.CreateCompatibleBitmap(wt.HDC(hdc), w, ht)
g.SelectObject(wt.HDC(mdc), wt.HBITMAP(bmp))
ok = u.PrintWindow(wt.HWND(h), wt.HDC(mdc), 2)          # 2 = 가려진 창도 그대로


class BMI(ctypes.Structure):
    _fields_ = [('biSize', wt.DWORD), ('biWidth', wt.LONG), ('biHeight', wt.LONG), ('biPlanes', wt.WORD),
                ('biBitCount', wt.WORD), ('biCompression', wt.DWORD), ('biSizeImage', wt.DWORD),
                ('biXPelsPerMeter', wt.LONG), ('biYPelsPerMeter', wt.LONG), ('biClrUsed', wt.DWORD),
                ('biClrImportant', wt.DWORD)]


bi = BMI(ctypes.sizeof(BMI), w, -ht, 1, 32, 0, 0, 0, 0, 0, 0)
buf = ctypes.create_string_buffer(w * ht * 4)
g.GetDIBits(wt.HDC(mdc), wt.HBITMAP(bmp), 0, ht, buf, ctypes.byref(bi), 0)
Image.frombuffer('RGBA', (w, ht), buf, 'raw', 'BGRA', 0, 1).convert('RGB').save(sys.argv[1])
print('rect', r.left, r.top, w, ht, 'printwindow', ok)
