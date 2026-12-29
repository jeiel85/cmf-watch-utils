"""Model — 워치 BLE 동작과 워치페이스 디코딩. Tk 의존성 없음(관심사 분리).

BLE 프로토콜은 전부 기존 cmf_watch_utils 를, 워치페이스 렌더는 fwkit.wfdl 을 재사용한다.
여기서는 UI 가 쓰기 좋은 형태(값/PIL 이미지)로 감싸기만 한다.
"""
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cmf_watch_utils import cmf_watch as cw  # noqa: E402

# 인증 상태(.watch_state.json)를 고정된 사용자 데이터 폴더에 저장한다.
# 기본 경로는 모듈 위치 기준이라, exe 로 빌드하면 임시폴더가 되어 매 실행 초기화된다.
# %LOCALAPPDATA%\CMFWatch 로 고정하면 실행 방식과 무관하게 유지된다(터치 없이도 재연결은
# 되지만, 저장돼 있으면 더 빠르다).
try:
    _data_dir = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "CMFWatch"
    _data_dir.mkdir(parents=True, exist_ok=True)
    cw.STATE_PATH = str(_data_dir / ".watch_state.json")
except Exception:
    _data_dir = None

# 설치한 face 의 미리보기 썸네일 캐시 폴더. 워치는 설치된 face 의 원본 .bin 을 되돌려주지
# 않으므로(다운로드 명령 없음), 이 앱으로 설치할 때 dial id 로 썸네일을 저장해 두고 슬롯
# 선택 시 보여준다. 기본 내장 face 는 원본이 없어 미리보기 불가.
try:
    THUMB_DIR = (_data_dir / "thumbs") if _data_dir else None
    if THUMB_DIR:
        THUMB_DIR.mkdir(parents=True, exist_ok=True)
except Exception:
    THUMB_DIR = None

# ensure_session 이 참조하는 최소 네임스페이스(저장된 authkey 로 재연결, 없으면 pair)
_ARGS = SimpleNamespace(repair=False)


async def scan(timeout=10.0):
    """근처 CMF 워치 목록 [(name, address), ...]."""
    devs = await cw.BleakScanner.discover(timeout=timeout)
    return [(d.name, d.address) for d in devs
            if (d.name or "").startswith(cw.DEFAULT_NAME_PREFIX)]


@asynccontextmanager
async def _session(address):
    """연결 → 인증 → (작업) → 해제. 저장된 키가 거부되면 ensure_session 이 다시 페어링한다."""
    w = cw.Watch(address=address, verbose=False)
    try:
        await w.connect(10.0)
        await cw.ensure_session(w, _ARGS)
        yield w
    except SystemExit as e:
        raise RuntimeError(str(e)) from e
    finally:
        await w.disconnect()


async def dials(address):
    """설치된 페이스 목록(parse_a055 결과 dict). active 가 표시 중인 페이스의 id."""
    async with _session(address) as w:
        return await w.wf_dials()


async def set_active(address, dial_id):
    """이미 설치된 페이스를 워치 화면에 표시. 워치에서 다시 읽은 목록을 반환."""
    async with _session(address) as w:
        return await w.wf_set_active(dial_id)


async def install(address, path, old_id, progress=None):
    """.bin 설치. old_id=0 이면 빈 칸, 아니면 그 슬롯 덮어쓰기. 결과 dict."""
    data = open(path, "rb").read()
    cw.Watch.wf_validate(data)
    async with _session(address) as w:
        code, new_id, name, sent = await w.wf_upload(
            data, old_id=old_id, seed=None, timeout=30.0, progress=progress)
        return {"code": code, "new_id": new_id, "name": name,
                "sent": sent, "total": len(data)}


async def delete(address, filler_path, dial_id):
    """슬롯 삭제. filler_path 는 전송 채움용 유효 .bin. 결과 dict."""
    data = open(filler_path, "rb").read()
    cw.Watch.wf_validate(data)
    async with _session(address) as w:
        code, _n, _nm, sent = await w.wf_upload(
            data, old_id=dial_id, new_id=0, timeout=30.0)
        return {"code": code, "sent": sent}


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
    from PIL import Image, ImageDraw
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
    # 워치는 둥근 화면이므로 원형 마스크로 모서리를 투명 처리(미리보기 톤 통일)
    out = out.convert("RGBA")
    mask = Image.new("L", out.size, 0)
    ImageDraw.Draw(mask).ellipse([0, 0, out.size[0] - 1, out.size[1] - 1], fill=255)
    out.putalpha(mask)
    return out


def cache_thumbnail(src_bin_path, dial_id):
    """설치 성공 시 호출: 그 .bin 의 썸네일을 dial id 로 저장(설치된 페이스 미리보기용)."""
    if not THUMB_DIR:
        return
    try:
        render_preview(src_bin_path).save(THUMB_DIR / f"{int(dial_id)}.png")
    except Exception:
        pass


def cached_thumbnail(dial_id):
    """dial id 로 저장된 썸네일을 PIL 이미지로 반환, 없으면 None."""
    if not THUMB_DIR:
        return None
    p = THUMB_DIR / f"{int(dial_id)}.png"
    if p.exists():
        from PIL import Image
        return Image.open(p).convert("RGBA")
    return None
