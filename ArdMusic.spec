# -*- mode: python ; coding: utf-8 -*-
# arddong 아드뮤(ArdMusic) 묶음 설정 = 파이썬 없이 도는 ArdMusic.exe 폴더를 만든다. build.bat 가 부른다
import os
from PyInstaller.utils.hooks import collect_all

SRC = os.path.join(SPECPATH, 'src')
datas = [(os.path.join(SRC, 'ardmu.ico'), '.'), (os.path.join(SRC, 'lang', '*.json'), 'lang')]   # 언어 파일
binaries, hidden = [], ['ardmu_core']
for pkg in ('imageio_ffmpeg', 'sounddevice', 'soundfile'):          # ffmpeg · 소리 장치 dll · 소리 파일 dll
    d, b, h = collect_all(pkg)
    datas += d; binaries += b; hidden += h
# imageio_ffmpeg 폴더에 손으로 복사해 둔 ffmpeg.exe·ffprobe.exe 가 있으면 같은 87MB 가 세 벌 들어간다 = 원래 이름(ffmpeg-win-*.exe)만 남긴다
_extra = lambda p: os.path.basename(p).lower() in ('ffmpeg.exe', 'ffprobe.exe') and 'imageio_ffmpeg' in p
datas = [x for x in datas if not _extra(x[0])]; binaries = [x for x in binaries if not _extra(x[0])]

a = Analysis(
    [os.path.join(SRC, 'ardmu.py')],
    pathex=[SRC],
    binaries=binaries,
    datas=datas,
    hiddenimports=hidden,
    excludes=['tkinter', 'matplotlib', 'IPython', 'pytest', 'scipy', 'librosa', 'numba', 'sklearn', 'pygame',
              'pyloudnorm', 'cv2', 'onnxruntime', 'rapidocr', 'yt_dlp', 'torch', 'pandas', 'PIL',
              'PyQt5.QtWebEngineWidgets', 'PyQt5.QtWebEngineCore', 'PyQt5.QtWebEngine', 'PyQt5.QtWebChannel',
              'PyQt5.QtQuick', 'PyQt5.QtQml', 'PyQt5.QtMultimedia', 'PyQt5.QtSql', 'PyQt5.QtBluetooth'],
    noarchive=False,
)
a.datas = [x for x in a.datas if not _extra(x[1])]; a.binaries = [x for x in a.binaries if not _extra(x[1])]   # 훅이 다시 넣은 것도 뺀다
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name='ArdMusic',
    icon=os.path.join(SRC, 'ardmu.ico'),
    console=False,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='ArdMusic')
