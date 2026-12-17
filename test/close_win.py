# arddong 아드뮤 창에 닫기 신호를 보낸다 = 목록을 저장하고 스스로 닫힌다 (강제로 끄지 않는다)
import ctypes, ctypes.wintypes as wt, time
u = ctypes.windll.user32; hs = []
def cb(h, l):
    b = ctypes.create_unicode_buffer(200); u.GetWindowTextW(h, b, 200)
    if b.value == '아드뮤' and u.IsWindowVisible(h): hs.append(h)
    return True
u.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)(cb), 0)
for h in hs: u.PostMessageW(h, 0x0010, 0, 0)
print('close sent to', len(hs)); time.sleep(2.5)
