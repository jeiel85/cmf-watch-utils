"""Model — 워치 BLE 동작과 워치페이스 디코딩. Tk 의존성 없음(관심사 분리).

BLE 프로토콜은 전부 기존 cmf_watch_utils 를, 워치페이스 렌더는 fwkit.wfdl 을 재사용한다.
여기서는 UI 가 쓰기 좋은 형태(값/PIL 이미지)로 감싸기만 한다.
"""
import asyncio
import os
import shutil
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace

from fwkit import wfdl

from .render import Face
from .stock_dials import NAMES as STOCK_NAMES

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

# 설치한 face 의 .bin 보관 폴더. 워치는 설치된 face 의 원본을 되돌려주지 않으므로(다운로드
# 명령 없음), 설치할 때 dial id 로 복사해 두고 미리보기에 쓴다.
FACE_DIR = _data_dir / "faces" if _data_dir else None
DOWNLOAD_DIR = Path.home() / "Downloads"

# ensure_session 이 참조하는 최소 네임스페이스(저장된 authkey 로 재연결, 없으면 pair)
_ARGS = SimpleNamespace(repair=False)


async def scan(timeout=10.0, settle=1.5):
    """근처 CMF 워치 목록 [(name, address), ...]. 하나가 잡히면 settle 초만 더 찾고 끝낸다."""
    found, first = {}, asyncio.Event()

    def seen(d, adv):
        name = adv.local_name or d.name or ""
        if name.startswith(cw.DEFAULT_NAME_PREFIX):
            found[d.address] = name
            first.set()

    held = linked()
    if held:
        found[held[1]] = held[0]
        first.set()
    async with cw.BleakScanner(seen):
        try:
            await asyncio.wait_for(first.wait(), timeout)
        except asyncio.TimeoutError:
            return []
        await asyncio.sleep(settle)
    return [(name, address) for address, name in found.items()]


# 연결에 3~5초가 걸리고 명령은 0.1초면 끝나므로, 마지막 작업 뒤 이만큼 연결을 유지한다.
# 계속 붙잡으면 휴대폰 앱이 워치를 찾지 못하므로 시간이 지나면 끊는다.
KEEP_SECONDS = 120.0
_link = SimpleNamespace(watch=None, name="", address=None, closer=None)


def linked():
    """유지 중인 연결의 (name, address), 없으면 None. 연결된 워치는 스캔에 잡히지 않는다."""
    w = _link.watch
    return (_link.name, _link.address) if w and w.client and w.client.is_connected else None


async def close_link():
    """유지 중인 연결을 끊는다."""
    if _link.closer and _link.closer is not asyncio.current_task():
        _link.closer.cancel()
    w, _link.watch, _link.closer = _link.watch, None, None
    if w:
        try:
            await w.disconnect()
        except Exception:
            pass


async def _close_later():
    await asyncio.sleep(KEEP_SECONDS)
    await close_link()


async def _reusable(address):
    if not linked() or address not in (None, _link.address):
        return False
    try:
        return bool(await _link.watch.send(0xFFFF, 0x9055, b"\x00", expect=0xA055, timeout=2.0))
    except Exception:
        return False


@asynccontextmanager
async def _session(address, keep=False):
    """연결 → 인증 → (작업). keep 이면 연결을 잠시 유지해 다음 작업이 이어 쓴다.

    저장된 키가 거부되면 ensure_session 이 다시 페어링한다.
    """
    if _link.closer:
        _link.closer.cancel()
        _link.closer = None
    done = False
    try:
        if not (keep and await _reusable(address)):
            await close_link()
            _link.watch = cw.Watch(address=address, verbose=False)
            dev = await _link.watch.connect(10.0)
            _link.name, _link.address = dev.name or cw.DEFAULT_NAME_PREFIX, dev.address
            await cw.ensure_session(_link.watch, _ARGS)
        yield _link.watch
        done = True
    except SystemExit as e:
        raise RuntimeError(str(e)) from e
    finally:
        if done and keep:
            _link.closer = asyncio.create_task(_close_later())
        else:
            await close_link()


async def dials(address):
    """설치된 페이스 목록(parse_a055 결과 dict). active 가 표시 중인 페이스의 id."""
    async with _session(address, keep=True) as w:
        return await w.wf_dials()


async def set_active(address, dial_id):
    """이미 설치된 페이스를 워치 화면에 표시. 워치에서 다시 읽은 목록을 반환."""
    async with _session(address, keep=True) as w:
        return await w.wf_set_active(dial_id)


AOD_FLAG = 0x08


def with_aod_flag(data):
    """AOD 화면이 있는데 'AOD 있음' 표시가 빠진 파일이면 표시를 넣어 돌려준다.

    워치는 헤더 0x17 의 이 비트가 꺼진 페이스에는 자체 기본 AOD 를 쓴다.
    """
    wf = wfdl.parse(data)
    aod = next((n for n in wf.tree if n.tag == 0x22), None)
    if data[0x17] & AOD_FLAG or aod is None or not aod.find(0x28):
        return data
    if wf.build(validate=False) != data:
        return data
    header = bytearray(wf.header)
    header[0x17] |= AOD_FLAG
    wf.header = bytes(header)
    return wf.build(validate=False)


async def install(address, path, old_id, progress=None):
    """.bin 설치. old_id=0 이면 빈 칸, 아니면 그 슬롯 덮어쓰기. 결과 dict.

    워치는 같은 id 로 덮어쓰기를 거부하므로, 같은 페이스는 지운 뒤 새로 추가한다.
    """
    data = open(path, "rb").read()
    same = old_id == cw.dial_id(cw.Watch.wf_validate(data))
    data = with_aod_flag(data)

    def half(start):
        return progress and (lambda sent, total, pct: progress(sent, total, start + pct // 2))

    async with _session(address) as w:
        if same:
            code, *_ = await w.wf_upload(data, old_id=old_id, new_id=0, timeout=30.0,
                                         progress=half(0))
            if code != 1 or old_id in (await w.wf_dials())["ids"]:
                raise RuntimeError(f"기존 페이스를 지우지 못했습니다 (코드 {code})")
            old_id = 0
        code, new_id, name, sent = await w.wf_upload(
            data, old_id=old_id, seed=None, timeout=30.0,
            progress=half(50) if same else progress)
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


_faces = {}


def load_face(path):
    """.bin → 그릴 수 있는 Face. 워치페이스가 아니면 예외."""
    data = Path(path).read_bytes()
    cw.Watch.wf_validate(data)
    return Face(data)


def store_face(path, dial_id):
    """설치한 .bin 을 dial id 로 보관(설치된 페이스 미리보기용)."""
    if not FACE_DIR:
        return
    try:
        FACE_DIR.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, FACE_DIR / f"{int(dial_id)}.bin")
        _faces.pop(dial_id, None)
    except OSError:
        pass


def adopt_downloads(dial_ids):
    """보관본이 없는 페이스를 다운로드 폴더에서 찾아 보관한다.

    직접 설치한 페이스의 id 는 파일 속 이름에서 나오므로 이름만 읽어 짝을 맞춘다.
    """
    missing = {d for d in dial_ids if d not in STOCK_NAMES and dial_face(d) is None}
    if not missing or not FACE_DIR:
        return
    try:
        files = sorted(DOWNLOAD_DIR.glob("*.bin"), key=lambda p: p.stat().st_mtime)
    except OSError:
        return
    for p in files:
        try:
            with open(p, "rb") as f:
                head = f.read(0x17)
        except OSError:
            continue
        if len(head) == 0x17 and head[4:7] == b"\x01\0\0":
            name = head[8:].split(b"\0", 1)[0].decode("utf-8", "replace")
            if name and cw.dial_id(name) in missing:
                store_face(p, cw.dial_id(name))


def dial_face(dial_id):
    """설치된 페이스의 보관본 Face, 없으면 None."""
    if dial_id not in _faces and FACE_DIR:
        try:
            _faces[dial_id] = load_face(FACE_DIR / f"{int(dial_id)}.bin")
        except Exception:
            return None
    return _faces.get(dial_id)


def dial_name(dial_id):
    """목록에 보일 이름: 기본 페이스 이름 → 보관본 이름 → id."""
    if dial_id in STOCK_NAMES:
        return STOCK_NAMES[dial_id]
    face = dial_face(dial_id)
    return face.name if face else f"페이스 {dial_id}"
