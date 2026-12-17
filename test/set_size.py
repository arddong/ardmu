# arddong 아드뮤 창 크기를 창 메시지로 바꾼다 (인자 = 폭 높이, 안쪽 크기 기준). 키 입력·마우스는 쓰지 않는다
import ctypes, ctypes.wintypes as wt, sys
u = ctypes.windll.user32; hs = []
def cb(h, l):
    b = ctypes.create_unicode_buffer(200); u.GetWindowTextW(h, b, 200)
    if b.value == '아드뮤' and u.IsWindowVisible(h): hs.append(h)
    return True
u.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)(cb), 0)
for h in hs:
    r, c = wt.RECT(), wt.RECT(); u.GetWindowRect(h, ctypes.byref(r)); u.GetClientRect(h, ctypes.byref(c))
    fw, fh = (r.right - r.left) - c.right, (r.bottom - r.top) - c.bottom
    if len(sys.argv) > 2:
        u.SetWindowPos(h, 0, 0, 0, int(sys.argv[1]) + fw, int(sys.argv[2]) + fh, 0x0002 | 0x0004 | 0x0010)
        u.GetClientRect(h, ctypes.byref(c))
    print('client', c.right, 'x', c.bottom, 'at', r.left, r.top)
