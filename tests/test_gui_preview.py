import asyncio
import struct
import sys
import tempfile
import unittest
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from fwkit import lz4
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gui import model, watch
from gui.render import CENTER, Face, SCREEN, source_value

NOW = datetime(2026, 12, 29, 16, 2, 15)


def tlv(tag, body):
    return bytes([tag]) + struct.pack("<H", len(body)) + body


def struct_node(x, y, w, h, source=0, top=0, ref=None, rgb=None):
    meta = struct.pack("<HH", w, h) + (bytes(rgb) + b"\1" if rgb else bytes(4))
    meta += bytes([0, source, 0]) + top.to_bytes(3, "little")
    body = struct.pack("<hh", x, y) + meta
    if ref is not None:
        body += b"\1" + struct.pack("<HI", len(ref), ref[0])
        body += b"".join(struct.pack("<I", r) for r in ref[1:])
    return tlv(0x01, body)


def solid(w, h, rgb):
    r, g, b = rgb
    px = struct.pack("<H", (r >> 3) << 11 | (g >> 2) << 5 | b >> 3) + b"\xff"
    data = lz4.compress(px * (w * h))
    return struct.pack("<II", 5 | w << 10 | h << 21, len(data)) + data


def face(build, images, name=b"Test"):
    refs = [0] * len(images)
    for _ in range(2):
        tree = build(refs)
        body = tlv(0x20, tree)
        at, refs = 36 + len(body), []
        for im in images:
            refs.append(at)
            at += len(im)
    header = (bytes(4) + b"\1\0\0\0" + name).ljust(36, b"\0")
    return header + body + b"".join(images) + header


class RenderTests(unittest.TestCase):
    def test_sources_follow_the_clock(self):
        self.assertEqual([source_value(i, NOW) for i in (0x04, 0x02, 0x03, 0x0C, 0x0D)],
                         [16, 0, 4, 0, 2])
        self.assertEqual([source_value(i, NOW) for i in (0x16, 0x17, 0x18, 0x13)],
                         [12, 29, 2, 1])

    def test_hand_points_at_its_value(self):
        blob = face(lambda r: tlv(0x21, tlv(0x70, struct_node(
            228, 33, 10, 200, 0x0F, 60, r) + tlv(0x05, b"\1" + struct.pack("<HH", 5, 200)))),
            [solid(10, 200, (255, 0, 0))])
        im = Face(blob).render("main", NOW)
        self.assertGreater(im.getpixel((int(CENTER) + 150, int(CENTER)))[0], 200)
        self.assertEqual(im.getpixel((int(CENTER), int(CENTER) - 150))[0], 0)

    def test_sized_auto_children_are_laid_out_in_a_row(self):
        def build(r):
            a = tlv(0x60, struct_node(0, 0, 0x8000 | 20, 20, 0x24, 100, r[:1] * 10)
                    + tlv(0x40, b"\2"))
            b = tlv(0x30, struct_node(0, 0, 0x8000 | 20, 20, 0, 0, r[1:]))
            return tlv(0x21, tlv(0x68, tlv(0x48, struct.pack(
                "<hhHHB", 0, 100, SCREEN, 20, 0b1010)) + a + b))

        im = Face(face(build, [solid(20, 20, (255, 0, 0)), solid(20, 20, (0, 255, 0))])
                  ).render("main", NOW)
        row = [im.getpixel((x, 110))[:3] for x in range(SCREEN)]
        red = [x for x, p in enumerate(row) if p[0] > 200]
        green = [x for x, p in enumerate(row) if p[1] > 200]
        self.assertEqual((len(red), len(green)), (40, 20))
        self.assertEqual(red[-1] + 1, green[0])
        self.assertEqual(red[0], 203)

    def test_conditions_pick_what_is_shown(self):
        def build(r):
            only_pm = tlv(0x02, b"\1\x13\1" + (1).to_bytes(3, "little"))
            only_am = tlv(0x02, b"\1\x13\1" + (0).to_bytes(3, "little"))
            return tlv(0x21, tlv(0x30, struct_node(0, 0, 9, 9, ref=r) + only_am)
                       + tlv(0x30, struct_node(50, 50, 9, 9, ref=r) + only_pm))

        im = Face(face(build, [solid(9, 9, (0, 0, 255))])).render("main", NOW)
        self.assertEqual(im.getpixel((4, 4))[2], 0)
        self.assertGreater(im.getpixel((54, 54))[2], 200)

    def test_ring_fills_by_percent(self):
        arc = struct.pack("<iihhHH", 0, 100, 0, 3600, 20, 0) + b"\1"
        blob = face(lambda r: tlv(0x21, tlv(0x81, struct_node(
            133, 133, 200, 200, 0x24, 100, rgb=(0, 200, 0)) + tlv(0x5B, arc))), [])
        im = Face(blob).render("main", NOW)
        self.assertGreater(im.getpixel((323, 233))[1], 150)
        self.assertLess(im.getpixel((165, 165))[1], 30)

    def test_missing_aod_falls_back_to_main(self):
        f = Face(face(lambda r: tlv(0x21, tlv(0x30, struct_node(0, 0, 9, 9, ref=r))),
                      [solid(9, 9, (255, 255, 255))]))
        self.assertFalse(f.has_aod)
        self.assertEqual(f.render("aod", NOW).tobytes(), f.render("main", NOW).tobytes())

    def test_face_is_mounted_in_the_watch(self):
        im = watch.mount(Image.new("RGBA", (SCREEN, SCREEN), "red"), 318, 326, 236, "#0E0F12")
        self.assertEqual(im.size, (318, 326))
        self.assertEqual(im.getpixel((159, 163)), (255, 0, 0))
        self.assertEqual(im.getpixel((2, 163)), (14, 15, 18))


class StoredFaceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.blob = face(lambda r: tlv(0x21, tlv(0x30, struct_node(0, 0, 9, 9, ref=r))),
                         [solid(9, 9, (255, 255, 255))])
        for name, value in (("FACE_DIR", self.dir / "faces"), ("DOWNLOAD_DIR", self.dir),
                            ("_faces", {})):
            patch = mock.patch.object(model, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def test_downloaded_file_is_matched_by_id(self):
        (self.dir / "a.bin").write_bytes(self.blob)
        (self.dir / "b.bin").write_bytes(b"not a face")
        dial = model.cw.dial_id("Test")
        model.adopt_downloads([352, dial])
        self.assertEqual(model.dial_name(dial), "Test")
        self.assertIsNotNone(model.dial_face(dial))
        self.assertIsNone(model.dial_face(352))
        self.assertEqual(model.dial_name(352), "Elegant Sweep")

    def test_unknown_dial_has_a_plain_name(self):
        self.assertEqual(model.dial_name(123456), "페이스 123456")


class AodFlagTests(unittest.TestCase):
    def blob(self, preview=True, flag=0):
        def build(r):
            pv = tlv(0x28, tlv(0x08, bytes(5) + b"\1\1\0" + struct.pack("<I", r[0])))
            art = tlv(0x30, struct_node(0, 0, 9, 9, ref=r))
            return tlv(0x21, art) + tlv(0x22, (pv if preview else b"") + art)

        raw = face(build, [solid(9, 9, (255, 255, 255))], b"Test".ljust(15, b"\0") + bytes([flag]))
        return model.wfdl.parse(raw).build(validate=False)

    def test_missing_flag_is_added_and_nothing_else_changes(self):
        before = self.blob()
        after = model.with_aod_flag(before)
        self.assertEqual((before[0x17], after[0x17]), (0, 8))
        self.assertEqual(after[:36], after[-36:])
        self.assertEqual(after[36:-36], before[36:-36])
        crc = model.wfdl.raw_crc32(after[4:36] + model.wfdl.parse(after).tree_sec)
        self.assertEqual(struct.unpack_from("<I", after)[0], crc)
        self.assertEqual(model.cw.Watch.wf_validate(after), "Test")

    def test_flagged_or_unsafe_files_are_left_alone(self):
        for data in (self.blob(flag=0x0A), self.blob(preview=False)):
            self.assertIs(model.with_aod_flag(data), data)


class InstallTests(unittest.TestCase):
    def run_install(self, old_id, delete_code=1):
        calls, pcts = [], []

        class Watch:
            async def wf_upload(self, data, old_id=0, seed=None, timeout=0, progress=None,
                                new_id=None):
                calls.append((old_id, new_id))
                progress(1, 1, 100)
                return (delete_code if new_id == 0 else 1), 5, "Test", len(data)

            async def wf_dials(self):
                return {"ids": []}

        @asynccontextmanager
        async def session(address, keep=False):
            yield Watch()

        art = lambda r: tlv(0x21, tlv(0x30, struct_node(0, 0, 9, 9, ref=r)))
        data = face(art, [solid(9, 9, (255, 255, 255))], b"Test".ljust(16, b"\0"))
        with tempfile.TemporaryDirectory() as d, mock.patch.object(model, "_session", session):
            path = Path(d) / "t.bin"
            path.write_bytes(data)
            asyncio.run(model.install("a", path, old_id, lambda s, t, p: pcts.append(p)))
        return calls, pcts

    def test_same_face_is_deleted_then_appended(self):
        me = model.cw.dial_id("Test")
        self.assertEqual(self.run_install(me), ([(me, 0), (0, None)], [50, 100]))

    def test_other_face_and_empty_slot_are_sent_once(self):
        self.assertEqual(self.run_install(7), ([(7, None)], [100]))
        self.assertEqual(self.run_install(0), ([(0, None)], [100]))

    def test_nothing_is_appended_when_delete_fails(self):
        with self.assertRaises(RuntimeError):
            self.run_install(model.cw.dial_id("Test"), delete_code=10)


class LinkTests(unittest.TestCase):
    def run_with(self, scenario, keep=60.0):
        made = []

        class Fake:
            def __init__(self, address=None, verbose=True):
                self.client = SimpleNamespace(is_connected=False)
                self.address = address or "A"
                self.alive = True
                made.append(self)

            async def connect(self, timeout):
                self.client.is_connected = True
                return SimpleNamespace(name="CMF Watch", address=self.address)

            async def disconnect(self):
                self.client.is_connected = False

            async def send(self, *a, **k):
                return [(0, 0xA055, b"")] if self.alive else []

            async def wf_dials(self):
                return {"ids": []}

        async def ready(w, args):
            return None

        async def main():
            model._link.watch = model._link.closer = None
            try:
                await scenario(made)
            finally:
                await model.close_link()

        with mock.patch.object(model.cw, "Watch", Fake), \
                mock.patch.object(model.cw, "ensure_session", ready), \
                mock.patch.object(model, "KEEP_SECONDS", keep):
            asyncio.run(main())

    def test_second_command_reuses_the_connection(self):
        async def scenario(made):
            await model.dials("A")
            await model.dials("A")
            self.assertEqual(len(made), 1)
            self.assertTrue(made[0].client.is_connected)

        self.run_with(scenario)

    def test_dead_or_other_link_is_replaced(self):
        async def scenario(made):
            await model.dials("A")
            made[0].alive = False
            await model.dials("A")
            await model.dials("B")
            self.assertEqual([w.client.is_connected for w in made], [False, False, True])

        self.run_with(scenario)

    def test_held_watch_stays_in_the_scan_result(self):
        class Quiet:
            def __init__(self, seen):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return False

        async def scenario(made):
            with mock.patch.object(model.cw, "BleakScanner", Quiet):
                self.assertEqual(await model.scan(0.01, 0), [])
                await model.dials(None)
                self.assertEqual(await model.scan(0.01, 0), [("CMF Watch", "A")])
            await model.dials("A")
            self.assertEqual(len(made), 1)

        self.run_with(scenario)

    def test_link_closes_when_idle(self):
        async def scenario(made):
            await model.dials("A")
            await asyncio.sleep(0.05)
            self.assertFalse(made[0].client.is_connected)
            self.assertIsNone(model._link.watch)

        self.run_with(scenario, keep=0.01)

    def test_failed_command_drops_the_link(self):
        async def scenario(made):
            with self.assertRaises(RuntimeError):
                async with model._session("A", keep=True):
                    raise SystemExit("no")
            self.assertFalse(made[0].client.is_connected)

        self.run_with(scenario)


if __name__ == "__main__":
    unittest.main()
