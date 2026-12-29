"""Model — 워치 BLE 동작과 워치페이스 디코딩. Tk 의존성 없음(관심사 분리).

BLE 프로토콜은 전부 기존 cmf_watch_utils 를, 워치페이스 렌더는 fwkit.wfdl 을 재사용한다.
여기서는 UI 가 쓰기 좋은 형태(값/PIL 이미지)로 감싸기만 한다.
"""
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cmf_watch_utils import cmf_watch as cw  # noqa: E402

# ensure_session 이 참조하는 최소 네임스페이스(저장된 authkey 로 재연결, 없으면 pair)
_ARGS = SimpleNamespace(repair=False)


async def scan(timeout=10.0):
    """근처 CMF 워치 목록 [(name, address), ...]."""
    devs = await cw.BleakScanner.discover(timeout=timeout)
    return [(d.name, d.address) for d in devs
            if (d.name or "").startswith(cw.DEFAULT_NAME_PREFIX)]


async def dials(address):
    """설치된 페이스 목록(parse_a055 결과 dict) 또는 None."""
    w = cw.Watch(address=address, verbose=False)
    await w.connect(10.0)
    try:
        await cw.ensure_session(w, _ARGS)
        frames = list(w.seen) + await w.collect_all(1.5)
        payloads = [b for _c1, c2, b in frames if c2 == 0xA055]
        return cw.parse_a055(payloads[-1]) if payloads else None
    finally:
        await w.disconnect()


async def install(address, path, old_id, progress=None):
    """.bin 설치. old_id=0 이면 빈 칸, 아니면 그 슬롯 덮어쓰기. 결과 dict."""
    data = open(path, "rb").read()
    cw.Watch.wf_validate(data)
    w = cw.Watch(address=address, verbose=False)
    await w.connect(10.0)
    try:
        await cw.ensure_session(w, _ARGS)
        code, new_id, name, sent = await w.wf_upload(
            data, old_id=old_id, seed=None, timeout=30.0, progress=progress)
        return {"code": code, "new_id": new_id, "name": name,
                "sent": sent, "total": len(data)}
    finally:
        await w.disconnect()


async def delete(address, filler_path, dial_id):
    """슬롯 삭제. filler_path 는 전송 채움용 유효 .bin. 결과 dict."""
    data = open(filler_path, "rb").read()
    cw.Watch.wf_validate(data)
    w = cw.Watch(address=address, verbose=False)
    await w.connect(10.0)
    try:
        await cw.ensure_session(w, _ARGS)
        code, _n, _nm, sent = await w.wf_upload(
            data, old_id=dial_id, new_id=0, timeout=30.0)
        return {"code": code, "sent": sent}
    finally:
        await w.disconnect()


def validate(path):
    """.bin 이 유효한 워치페이스면 이름 반환, 아니면 예외."""
    return cw.Watch.wf_validate(open(path, "rb").read())


def render_preview(path, size=220):
    """워치페이스 .bin 의 메인 화면을 PIL 이미지로 렌더.

    규칙: 전체화면(약 466px)급 리소스 중 첫 불투명 레이어를 배경(메인)으로 삼고,
    그 뒤에 오는 반투명 전체화면 레이어를 위에 합성한다. 다음 '불투명' 전체화면이
    나오면 그건 AOD(상시표시) 배경이므로 메인 미리보기에서는 제외한다.
    """
    from fwkit import wfdl
    from PIL import Image
    w = wfdl.parse(open(path, "rb").read())
    dims = [(i, r.w, r.h) for i, r in enumerate(w.resources)]
    if not dims:
        raise ValueError("리소스 없음")
    mx = max(max(a, b) for _, a, b in dims)
    fs = [i for i, a, b in dims if a >= 0.85 * mx and b >= 0.85 * mx]
    if not fs:
        i = max(dims, key=lambda t: t[1] * t[2])[0]
        dw, dh, rgba = w.decode_rgba(i)
        base = Image.frombytes("RGBA", (dw, dh), bytes(rgba))
    else:
        dw, dh, rgba = w.decode_rgba(fs[0])
        base = Image.frombytes("RGBA", (dw, dh), bytes(rgba))
        for i in fs[1:]:
            dw2, dh2, rgba2 = w.decode_rgba(i)
            im = Image.frombytes("RGBA", (dw2, dh2), bytes(rgba2))
            if im.getchannel("A").getextrema()[0] == 255:
                break  # 불투명 전체화면 = AOD → 메인 미리보기 제외
            base.alpha_composite(im, ((base.width - dw2) // 2,
                                      (base.height - dh2) // 2))
    out = base.convert("RGB")
    out.thumbnail((size, size))
    return out
