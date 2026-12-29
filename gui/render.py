"""워치페이스 .bin 의 화면(메인/AOD)을 실제 워치처럼 합성한다. Tk·BLE 의존성 없음.

레이어 해석과 배치 규칙은 fmctools/fmc(AGPL-3.0)의 편집기 렌더러
(core/render/render.ts, core/document/{doc,sources}.ts)를 옮긴 것이다.
"""
import io
import math
import struct
from datetime import datetime

from fwkit import lz4, wfdl
from PIL import Image, ImageChops, ImageDraw

SCREEN = 466
CENTER = SCREEN / 2
FULL_BLEED_R = 230

MAIN, AOD, PREVIEW = 0x21, 0x22, 0x28
STRUCT, BIND, PIVOT, FMT, FRAME = 0x01, 0x02, 0x05, 0x40, 0x48
NUMBER, GROUP, BAR, ANIMATED = 0x60, 0x68, 0x80, 0x82
ARC, ARC_CLIPPED, PROC, SLOT = 0x5A, 0x5B, 0x5C, 0x5F
SERVICE = {STRUCT, BIND, PIVOT, FMT, FRAME, ARC, ARC_CLIPPED, SLOT}

SAMPLE = {
    "steps": 6789, "hr": 72, "battery": 80, "calories": 321, "distance": 4520,
    "temp": 25, "aqi": 42, "spo2": 98, "stress": 35, "stands": 5,
    "exercise": 18, "active": 7,
}
GOALS = {"steps": 10000, "calories": 500, "distance": 8000, "stands": 12,
         "exercise": 30, "active": 12}
SUNRISE, SUNSET = 5 * 60 + 41, 18 * 60 + 24
SLEEP, SLEEP_GOAL = 7 * 60 + 36, 8 * 60

METRIC = {
    0x19: "steps", 0x1A: "hr", 0x1B: "spo2", 0x1C: "calories", 0x1E: "calories",
    0x24: "battery", 0x30: "battery", 0x36: "temp", 0x5F: "temp", 0x60: "temp",
    0x61: "temp", 0x48: "stands", 0x6A: "exercise", 0x6D: "active",
    0x8B: "aqi", 0x8C: "stress",
}
PERCENT_OF = {0x25: "steps", 0x26: "calories", 0x27: "distance", 0x49: "stands",
              0x6C: "exercise", 0x6F: "active"}
GOAL_OF = {0x19: GOALS["steps"], 0x1C: GOALS["calories"], 0x1E: GOALS["calories"],
           0x48: GOALS["stands"], 0x6A: GOALS["exercise"], 0x6D: GOALS["active"],
           0x46: SLEEP_GOAL}


def _h12(h):
    return (h + 11) % 12 + 1


def _through(now, start, end):
    length, at = (end - start) % 1440, (now - start) % 1440
    return 0 if at >= length else max(1, at * 100 // length)


def source_value(sid, t, overrides=None):
    """데이터 소스 id 의 값. 시간은 t, 나머지는 예시 값(SAMPLE)을 쓴다."""
    if overrides and sid in overrides:
        return overrides[sid]
    h, m, s = t.hour, t.minute, t.second
    if sid in (0x01, 0x04, 0x07):
        return h
    if sid == 0x02:
        return _h12(h) // 10
    if sid == 0x03:
        return _h12(h) % 10
    if sid in (0x05, 0x08):
        return h // 10
    if sid in (0x06, 0x09):
        return h % 10
    if sid in (0x0A, 0x70):
        return h % 12 * 5 + m / 12
    if sid == 0x0B:
        return m
    if sid == 0x0C:
        return m // 10
    if sid == 0x0D:
        return m % 10
    if sid in (0x0E, 0x71):
        return m + s / 60
    if sid in (0x0F, 0x12, 0x72):
        return s
    if sid == 0x10:
        return s // 10
    if sid == 0x11:
        return s % 10
    if sid == 0x13:
        return int(h >= 12)
    if sid in (0x14, 0x73):
        return 1
    if sid in (0x15, 0x16):
        return t.month
    if sid == 0x17:
        return t.day
    if sid == 0x18:
        return (t.weekday() + 1) % 7
    if sid in (0x22, 0x76):
        return SAMPLE["distance"] // 1000
    if sid == 0x23:
        return int(SAMPLE["distance"] / 1609.34)
    if sid == 0x74:
        return SAMPLE["distance"] // 100 % 10
    if sid == 0x75:
        return int(SAMPLE["distance"] / 160.934) % 10
    if sid == 0x42:
        return SLEEP // 60
    if sid in (0x43, 0x93):
        return SLEEP % 60
    if sid == 0x46:
        return SLEEP
    if sid == 0x6B:
        return GOALS["exercise"]
    if sid == 0x6E:
        return GOALS["active"]
    if sid in (0x82, 0x83):
        span = (SUNRISE, SUNSET) if sid == 0x82 else (SUNSET, SUNRISE)
        return _through(h * 60 + m, *span)
    if sid in (0x84, 0x85, 0x86, 0x87):
        return divmod(SUNRISE if sid < 0x86 else SUNSET, 60)[sid & 1]
    if sid in PERCENT_OF:
        name = PERCENT_OF[sid]
        return min(100, SAMPLE[name] * 100 // GOALS[name])
    return SAMPLE.get(METRIC.get(sid), 0)


def decode(res):
    """리소스 → RGBA. ETC2 등 디코딩할 수 없는 형식이면 None."""
    size = (res.w, res.h)
    if res.cf == 1:
        return Image.open(io.BytesIO(res.data)).convert("RGBA")
    if res.cf not in (4, 5, 13, 14, 24):
        return None
    raw = lz4.decompress(res.data, res.raw_size)
    if res.cf == 4:
        return Image.frombytes("RGB", size, raw, "raw", "BGR;16").convert("RGBA")
    if res.cf == 5:
        rgb = bytearray(res.w * res.h * 2)
        rgb[0::2], rgb[1::2] = raw[0::3], raw[1::3]
        im = Image.frombytes("RGB", size, bytes(rgb), "raw", "BGR;16").convert("RGBA")
        im.putalpha(Image.frombytes("L", size, raw[2::3]))
        return im
    if res.cf == 24:
        return Image.frombytes("RGBA", size, raw, "raw", "BGRA")
    if res.cf == 13:
        alpha = bytearray(len(raw) * 2)
        alpha[0::2] = raw.translate(bytes((b >> 4) * 17 for b in range(256)))
        alpha[1::2] = raw.translate(bytes((b & 15) * 17 for b in range(256)))
        raw = bytes(alpha[:res.w * res.h])
    im = Image.new("RGBA", size, "white")
    im.putalpha(Image.frombytes("L", size, raw))
    return im


class Layer:
    """위젯 노드 하나. kind: group · hand · ring · number · slot · image."""

    def __init__(self, node):
        subs = {}
        for c in node.children or ():
            subs.setdefault(c.tag, c)
        self.tag, self.kind = node.tag, None
        self.conditions, self.children, self.images = [], [], []
        self.x = self.y = self.source = 0
        self.auto = False
        if BIND in subs:
            v = subs[BIND].value
            for k in range(min(v[0], (len(v) - 1) // 5) if v else 0):
                sid, op = v[1 + 5 * k], v[2 + 5 * k] & 0x7F
                value = int.from_bytes(v[3 + 5 * k:6 + 5 * k], "little", signed=True)
                self.conditions.append((sid, op, value))
        if node.tag == GROUP:
            v = subs[FRAME].value if FRAME in subs else b""
            v = v.ljust(9, b"\0")
            self.kind = "group"
            self.x, self.y, self.w, self.h = struct.unpack_from("<hhHH", v)
            self.main, self.track = v[8] & 3, v[8] >> 2 & 3
            self.children = [Layer(c) for c in node.children or () if c.tag not in SERVICE]
            return
        st = subs.get(STRUCT)
        if st is None or len(st.value) < 18:
            return
        v = st.value
        self.x, self.y, self.w, self.h = struct.unpack_from("<hhHH", v)
        self.auto = bool(self.w & 0x8000)
        self.rgb = tuple(v[8:11]) if v[11] == 1 else (255, 44, 0)
        self.source, self.sub = v[13], v[14]
        self.max = int.from_bytes(v[15:18], "little")
        self.images = st.ref.images if st.ref else []
        arc = subs.get(ARC) or subs.get(ARC_CLIPPED)
        if PIVOT in subs and len(subs[PIVOT].value) >= 5:
            self.kind = "hand"
            self.pivot = struct.unpack_from("<HH", subs[PIVOT].value, 1)
        elif arc and len(arc.value) >= 14:
            self.kind = "ring"
            (self.lo, self.hi, start, end,
             self.band) = struct.unpack_from("<iihhH", arc.value)
            self.start, self.end = start / 10, end / 10
            self.radius = 0
            if arc.tag == ARC and len(arc.value) >= 16:
                self.radius = struct.unpack_from("<H", arc.value, 14)[0]
        elif SLOT in subs:
            v = subs[SLOT].value
            self.kind, self.index, self.active = "slot", v[0], v[2]
        elif node.tag == NUMBER or (FMT in subs and len(self.images) >= 10):
            fmt = subs[FMT].value[0] if FMT in subs else 0
            self.kind = "number"
            self.digits = fmt & 0x1F if fmt & 0x80 else 0
        else:
            self.kind = "image"
            body = subs[PROC].value if PROC in subs and node.tag == ANIMATED else b""
            self.proc = struct.unpack_from("<H", body)[0] if len(body) >= 2 else None
            self.anim = body if self.proc == 2 and len(body) >= 21 else None

    def walk(self):
        yield self
        for c in self.children:
            yield from c.walk()


def _rest_offset(body, value):
    """움직이는 이미지(0x82 형식 2)가 동작을 마치고 멈춘 위치. value 가 None 이면 끝 각도."""
    _k, duration, ox, oy, _a, _b, start, end, radius, _p, flags = struct.unpack_from(
        "<HHhhhhhhhhB", body)
    if flags & 0x88 != 0x88:
        return ox, oy
    if value is not None and abs(value) <= 99:
        end = start + int((end - start) * int(abs(value)) / 100)
    steps = max(duration // 18, 1)
    for k in range(steps, -1, -1):
        deg = (start + (end - start) * k / steps) / 10
        if 180 < deg <= 270:
            a = math.radians(deg - 180)
            return ox + radius - int(radius * math.sin(a)), int(radius * math.cos(a))
        if 270 < deg <= 360:
            a = math.radians(deg - 270)
            return ox + radius - int(radius * math.cos(a)), -int(radius * math.sin(a))
    return ox, oy


class Face:
    """파싱한 워치페이스. render() 로 원하는 화면·시각의 466×466 이미지를 얻는다."""

    def __init__(self, data):
        self.wf = wfdl.parse(data)
        self.name = self.wf.name
        self._cache = {}
        self._screens, self._thumbs = {}, {}
        for node in self.wf.tree:
            if node.tag not in (MAIN, AOD):
                continue
            kids = node.children or []
            self._screens[node.tag] = [
                x for x in (Layer(c) for c in kids if c.tag != PREVIEW) if x.kind]
            refs = [n.ref for c in kids if c.tag == PREVIEW for n in c.walk() if n.ref]
            self._thumbs[node.tag] = refs[0].images[0] if refs else None
            for title in (c for c in kids if c.tag == 0x86):
                self.name = title.value.split(b"\0")[0].decode("utf-8", "replace") or self.name

    @property
    def has_aod(self):
        return AOD in self._screens

    def render(self, screen="main", now=None):
        tag = AOD if screen == "aod" and self.has_aod else MAIN
        layers = self._screens.get(tag, [])
        thumb = self._thumbs.get(tag)
        drawn = {i for top in layers for x in top.walk() for i in x.images}
        if thumb is not None and any(
                self.wf.resources[i].cf not in (1, 4, 5, 13, 14, 24) for i in drawn):
            im = self._image(thumb)
            if im is not None:
                return im.resize((SCREEN, SCREEN), Image.LANCZOS)
        return _Painter(self, layers, now or datetime.now()).paint()

    def _image(self, index, ring=False):
        key = (index, ring)
        if key not in self._cache:
            im = decode(self.wf.resources[index])
            if im is not None and ring and self.wf.resources[index].cf == 4:
                r, g, b, _a = im.split()
                peak = ImageChops.lighter(ImageChops.lighter(r, g), b)
                im.putalpha(peak.point(lambda v: 0 if v < 12 else 255))
            self._cache[key] = im
        return self._cache[key]


class _Painter:
    def __init__(self, face, layers, now):
        self.face, self.layers, self.t = face, layers, now
        self.rings, self.overrides = {}, {}
        for top in layers:
            for x in top.walk():
                if x.kind == "ring" and x.source:
                    self.rings.setdefault(x.source, x)
                if x.kind == "slot":
                    self.overrides[0x79 + x.index] = x.active

    def paint(self):
        self.canvas = Image.new("RGBA", (SCREEN, SCREEN), "black")
        for x in self.layers:
            self.draw(x, x.x, x.y)
        return self.canvas

    def value(self, sid):
        return source_value(sid, self.t, self.overrides)

    def visible(self, x):
        same = [c for c in x.conditions if c[1] not in (2, 4, 5, 6)]
        if same and not any(self.value(sid) == v for sid, _op, v in same):
            return False
        checks = {2: lambda a, b: a != b, 4: lambda a, b: a < b,
                  5: lambda a, b: a >= b, 6: lambda a, b: a <= b}
        return all(checks[op](self.value(sid), v)
                   for sid, op, v in x.conditions if op in checks)

    def fraction(self, x):
        v = self.value(x.source)
        goal = GOAL_OF.get(x.source) if x.hi <= 100 and v > x.hi else None
        if goal:
            v = v / goal * 100
        if x.hi == 3600:
            v *= 60
        return max(0.0, min(1.0, (v - x.lo) / ((x.hi - x.lo) or 1)))

    def blit(self, im, x, y):
        x, y = round(x), round(y)
        box = (max(-x, 0), max(-y, 0), min(im.width, SCREEN - x), min(im.height, SCREEN - y))
        if box[0] < box[2] and box[1] < box[3]:
            self.canvas.alpha_composite(im, (max(x, 0), max(y, 0)), box)

    def draw(self, x, px, py, measure=False):
        """(px, py) 에 그리고 차지한 크기를 반환. 보이지 않으면 None."""
        if x.kind is None or not self.visible(x):
            return None
        if x.kind == "group":
            return self.group(x, px, py, measure)
        if x.kind == "ring":
            return self.ring(x, px, py, measure)
        if x.kind == "slot" or not x.images:
            return None
        if x.kind == "hand":
            return None if measure else self.hand(x, px, py)
        if x.kind == "number":
            return self.number(x, px, py, measure)
        return self.picture(x, px, py, measure)

    def picture(self, x, px, py, measure):
        if x.proc is not None and x.proc > 3:
            return x.w, x.h
        v = self.value(x.source)
        if len(x.images) == 1 and x.sub in (3, 4) and v >= 0:
            return None
        im = self.face._image(x.images[math.floor(v) % len(x.images)])
        if im is None:
            return None
        if not measure:
            dx, dy = _rest_offset(x.anim, v if x.source else None) if x.anim else (0, 0)
            self.blit(im, px + dx, py + dy)
        return im.size

    def number(self, x, px, py, measure):
        v = self.value(x.source)
        if x.source in self.rings:
            v = self.fraction(self.rings[x.source]) * 100
        text = str(abs(math.floor(v + 0.5))).zfill(x.digits)
        w = h = 0
        for ch in text:
            im = self.face._image(x.images[int(ch) if int(ch) < len(x.images) else 0])
            if im is None:
                continue
            if not measure:
                self.blit(im, px + w, py)
            w, h = w + im.width, max(h, im.height)
        return w, h

    def hand(self, x, px, py):
        im = self.face._image(x.images[0])
        if im is None:
            return None
        v = self.value(x.source)
        if x.source in (0x0F, 0x12):
            v = self.t.second + self.t.microsecond / 1e6
        a = v / (x.max or 60) * 2 * math.pi
        cos, sin = math.cos(a), math.sin(a)
        ox, oy = x.pivot
        cx, cy = px + ox, py + oy
        corners = [(cx + (u - ox) * cos - (w - oy) * sin, cy + (u - ox) * sin + (w - oy) * cos)
                   for u in (0, im.width) for w in (0, im.height)]
        left = math.floor(min(c[0] for c in corners)) - 1
        top = math.floor(min(c[1] for c in corners)) - 1
        size = (math.ceil(max(c[0] for c in corners)) + 1 - left,
                math.ceil(max(c[1] for c in corners)) + 1 - top)
        dx, dy = left - cx, top - cy
        turned = im.transform(size, Image.AFFINE, (
            cos, sin, dx * cos + dy * sin + ox,
            -sin, cos, -dx * sin + dy * cos + oy), Image.BICUBIC)
        self.blit(turned, left, top)
        return None

    def ring(self, x, px, py, measure):
        frac = self.fraction(x)
        im = self.face._image(x.images[0], ring=True) if x.images else None
        if im is None:
            r = x.radius or (round(x.w / 2) if x.w and not x.auto else 60)
            if not measure:
                cx, cy = (CENTER, CENTER) if r >= FULL_BLEED_R else (px + r, py + r)
                for part, alpha in ((1, 8), (frac, 255)):
                    self.sector(None, cx, cy, r, x.band or 6, x, part, x.rgb + (alpha,))
            return 2 * r, 2 * r
        if not measure and frac > 0.002:
            if x.tag == BAR and im.height > 3 * im.width:
                cut = round(im.height * (1 - frac))
                self.blit(im.crop((0, cut, im.width, im.height)), px, py + cut)
            else:
                w = im.width if x.auto or not x.w else x.w
                h = x.h or im.height
                mid = math.radians((x.start + x.end) / 2)
                bx = (w - im.width) / 2 if im.width >= w else (
                    w - im.width if math.sin(mid) > 0 else 0)
                by = (h - im.height) / 2 if im.height >= h else (
                    0 if math.cos(mid) > 0 else h - im.height)
                self.sector((im, px + bx, py + by), px + w / 2, py + h / 2,
                            min(w, h) / 2, x.band, x, frac)
        return im.size

    def sector(self, art, cx, cy, r, band, x, frac, color=None):
        if frac <= 0.002:
            return
        k = 4
        left, top = math.floor(cx - r), math.floor(cy - r)
        side = math.ceil(2 * r) + 2
        mask = Image.new("L", (side * k, side * k), 0)
        d = ImageDraw.Draw(mask)
        a0 = x.start - 90
        a1 = a0 + (x.end - x.start) * frac
        mx, my = (cx - left) * k, (cy - top) * k
        d.pieslice([mx - r * k, my - r * k, mx + r * k, my + r * k],
                   min(a0, a1), max(a0, a1), fill=255)
        inner = (r - band) * k
        if inner > 0:
            d.ellipse([mx - inner, my - inner, mx + inner, my + inner], fill=0)
        mask = mask.resize((side, side), Image.BOX)
        if art is None:
            layer = Image.new("RGBA", (side, side), color[:3] + (255,))
            layer.putalpha(mask.point(lambda v: v * color[3] // 255))
        else:
            im, ax, ay = art
            layer = Image.new("RGBA", (side, side))
            layer.paste(im, (round(ax - left), round(ay - top)))
            layer.putalpha(ImageChops.multiply(layer.getchannel("A"), mask))
        self.blit(layer, left, top)

    def group(self, g, px, py, measure):
        kids = g.children
        flows = any(k.auto for k in kids)
        auto = [k.auto or (flows and k.kind == "number" and not k.x) for k in kids]
        sizes = [self.draw(k, 0, 0, True) if a else None for k, a in zip(kids, auto)]
        shown = [z for z in sizes if z]
        placed = [k for k, z in zip(kids, sizes) if z and k.auto]
        spread = [max(v) - min(v) if v else 0
                  for v in ([k.x for k in placed], [k.y for k in placed])]
        vertical = len(placed) > 1 and spread[1] > spread[0]
        row = next((k for k, z in zip(kids, sizes)
                    if z and not k.auto and k.kind == "number"), None)
        axis = 1 if vertical else 0
        total = sum(z[axis] for z in shown)
        room = max((g.w, g.h)[axis], total)
        if not measure:
            at = (px, py)[axis] + ((room - total) / 2 if g.main else 0)
            track = max((z[1 - axis] for z in shown), default=0)
            cross = (py, px)[axis] + (((g.h, g.w)[axis] - track) / 2 if g.track else 0)
            if row is not None and not vertical and row.y:
                cross = py + row.y
            for k, z, a in zip(kids, sizes, auto):
                if z:
                    self.draw(k, *((cross, at) if vertical else (at, cross)))
                    at += z[axis]
                elif not a:
                    self.boxed(k, g, px, py)
        return (g.w, room) if vertical else (room, g.h)

    def boxed(self, k, g, px, py):
        if k.kind == "ring":
            if k.x and k.y:
                self.draw(k, k.x, k.y)
            else:
                self.draw(k, k.x or px + (g.w - k.w) / 2, k.y or py + (g.h - k.h) / 2)
            return
        size = None if k.x else self.draw(k, 0, 0, True)
        self.draw(k, px + (g.w - size[0]) / 2 if size else px + k.x, py + k.y)
