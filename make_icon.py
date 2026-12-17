# arddong 아드뮤 아이콘 = 파란 둥근 네모에 흰 음표. src/ardmu.ico 와 미리보기 png 를 만든다
from pathlib import Path
from PIL import Image, ImageDraw

S = 1024
im = Image.new('RGBA', (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(im)
d.rounded_rectangle((40, 40, S - 40, S - 40), radius=220, fill=(59, 108, 246, 255))
W = (255, 255, 255, 255)
# 이어진 팔분음표 두 개 = 머리 둘 + 기둥 둘 + 기운 들보
d.ellipse((250, 640, 450, 790), fill=W)
d.ellipse((560, 580, 760, 730), fill=W)
d.rectangle((400, 300, 450, 715), fill=W)
d.rectangle((710, 240, 760, 655), fill=W)
d.polygon([(400, 300), (760, 240), (760, 350), (400, 410)], fill=W)
out = Path(__file__).parent / 'src'
im.resize((256, 256), Image.LANCZOS).save(out / 'ardmu.ico', sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
im.resize((256, 256), Image.LANCZOS).save(Path(__file__).parent / 'icon_preview.png')
print('ok')
