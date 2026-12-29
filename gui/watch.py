"""미리보기용 워치 외형. 페이스 이미지를 케이스 안에 얹어 돌려준다. Tk 의존성 없음."""
from functools import lru_cache
import math

from PIL import Image, ImageDraw

SCALE = 3


def _gradient(size, top, bottom):
    ramp = Image.linear_gradient("L").resize(size)
    return Image.composite(Image.new("RGB", size, bottom), Image.new("RGB", size, top), ramp)


@lru_cache(maxsize=4)
def _body(width, height, glass, background):
    k = SCALE
    w, h, cx, cy = width * k, height * k, width * k / 2, height * k / 2
    screen = glass * k / 2
    case = screen / 0.808
    im = Image.new("RGB", (w, h), background)

    strap = Image.new("L", (w, h), 0)
    ImageDraw.Draw(strap).rectangle([cx - case * 0.49, 0, cx + case * 0.49, h], fill=255)
    im.paste(_gradient((w, h), "#3A3B3F", "#2A2B2F"), mask=strap)

    lugs = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(lugs)
    for side in (-1, 1):
        x = cx + side * case * 0.555
        d.rectangle([x - case * 0.065, cy - case * 1.16, x + case * 0.065, cy + case * 1.16],
                    fill=255)
    im.paste(_gradient((w, h), "#6A6C71", "#3C3D41"), mask=lugs)

    cw, ch = round(case * 0.16), round(case * 0.27)
    crown = Image.new("RGBA", (round(case * 0.42), round(case * 0.42)))
    d = ImageDraw.Draw(crown)
    left, top = (crown.width - cw) // 2, (crown.height - ch) // 2
    d.rectangle([0, crown.height // 2 - ch // 5, left, crown.height // 2 + ch // 5],
                fill="#3A3B3F")
    d.rounded_rectangle([left, top, left + cw, top + ch], radius=k * 2, fill="#77797E")
    for i in range(1, 9):
        y = top + ch * i // 9
        d.line([left, y, left + cw, y], fill="#4A4B50", width=k)
    crown = crown.rotate(30, Image.BICUBIC)
    a, r = math.radians(-30), case * 1.05
    im.paste(crown, (round(cx + r * math.cos(a) - crown.width / 2),
                     round(cy + r * math.sin(a) - crown.height / 2)), crown)

    metal = Image.new("L", (w, h), 0)
    ImageDraw.Draw(metal).ellipse([cx - case, cy - case, cx + case, cy + case], fill=255)
    im.paste(_gradient((w, h), "#8A8C91", "#2F3034"), mask=metal)
    d = ImageDraw.Draw(im)
    d.ellipse([cx - case, cy - case, cx + case, cy + case], outline="#A3A5AA", width=k)
    bezel = screen * 1.045
    d.ellipse([cx - bezel, cy - bezel, cx + bezel, cy + bezel], fill="#000000")
    return im.resize((width, height), Image.LANCZOS)


@lru_cache(maxsize=4)
def _glass(size):
    mask = Image.new("L", (size * 4, size * 4), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, size * 4 - 1, size * 4 - 1], fill=255)
    return mask.resize((size, size), Image.LANCZOS)


@lru_cache(maxsize=1)
def blank():
    """페이스가 없을 때 화면에 넣을 흐린 시계."""
    im = Image.new("RGB", (466, 466), "#000000")
    d = ImageDraw.Draw(im)
    for i in range(12):
        x, y = math.sin(math.radians(i * 30)), math.cos(math.radians(i * 30))
        d.line([233 + 188 * x, 233 + 188 * y, 233 + 208 * x, 233 + 208 * y],
               fill="#2A2C33", width=5)
    d.line([233, 233, 233, 105], fill="#2A2C33", width=8)
    d.line([233, 233, 312, 262], fill="#2A2C33", width=8)
    return im


def mount(face, width, height, glass, background):
    """워치 외형 가운데 화면(지름 glass)에 페이스를 얹은 이미지."""
    im = _body(width, height, glass, background).copy()
    im.paste(disc(face, glass, "#000000"), ((width - glass) // 2, (height - glass) // 2),
             _glass(glass))
    return im


def disc(face, size, background):
    """케이스 없이 둥근 화면만."""
    im = Image.new("RGB", (size, size), background)
    im.paste((face or blank()).convert("RGB").resize((size, size), Image.LANCZOS),
             mask=_glass(size))
    return im
