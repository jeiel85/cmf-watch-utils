"""앱 아이콘 생성 — assets/icon.ico (+ 미리보기 png).

CMF 느낌: 어두운 라운드 사각 + 오렌지 베젤 링 + 간단한 시계 눈금/바늘.
exe 에 임베드되므로(PyInstaller --icon) 한글 경로/ICO 프레임 포맷 이슈를 타지 않는다.
실행: python assets/make_icon.py
"""
import math
from pathlib import Path
from PIL import Image, ImageDraw

BG = (21, 22, 26, 255)       # #15161A
ACCENT = (255, 106, 61, 255) # #FF6A3D
FACE = (233, 233, 233, 255)  # 밝은 다이얼(미리보기와 톤 맞춤)
TICK = (40, 42, 48, 255)
S = 512
im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(im)

d.rounded_rectangle([10, 10, S - 10, S - 10], radius=int(S * 0.22), fill=BG)

cx = cy = S // 2
R = int(S * 0.34)
d.ellipse([cx - R, cy - R, cx + R, cy + R], outline=ACCENT, width=int(S * 0.05))
r2 = int(R * 0.80)
d.ellipse([cx - r2, cy - r2, cx + r2, cy + r2], fill=FACE)

for h in range(12):
    a = math.radians(h * 30 - 90)
    x1 = cx + int(math.cos(a) * r2 * 0.88); y1 = cy + int(math.sin(a) * r2 * 0.88)
    x2 = cx + int(math.cos(a) * r2 * 0.74); y2 = cy + int(math.sin(a) * r2 * 0.74)
    d.line([x1, y1, x2, y2], fill=TICK, width=int(S * 0.016))

d.line([cx, cy, cx, cy - int(r2 * 0.62)], fill=TICK, width=int(S * 0.022))      # 분침
d.line([cx, cy, cx + int(r2 * 0.44), cy + int(r2 * 0.12)], fill=ACCENT, width=int(S * 0.028))  # 시침
d.ellipse([cx - 10, cy - 10, cx + 10, cy + 10], fill=ACCENT)

out = Path(__file__).resolve().parent
im.save(out / "icon.ico",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
im.save(out / "icon.png")
print("wrote", out / "icon.ico")
