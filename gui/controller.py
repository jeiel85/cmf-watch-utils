"""Controller — View 이벤트를 Model 호출로 잇고, 결과로 View 를 갱신한다.

느리고 비동기인 BLE 작업은 워커 스레드의 asyncio 루프에서 돌리고, 결과·로그·진행률은
큐를 통해 Tk 메인 스레드로 넘겨(스레드 안전) 화면을 갱신한다.
"""
import queue
import asyncio
import threading

from . import model


class _Worker:
    """전용 스레드에서 asyncio 루프 하나를 계속 돌린다."""

    def __init__(self):
        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        asyncio.set_event_loop(self.loop)
        self.loop.run_forever()

    def submit(self, coro, cb):
        fut = asyncio.run_coroutine_threadsafe(coro, self.loop)

        def _done(f):
            try:
                cb(f.result(), None)
            except Exception as e:  # noqa: BLE001 - UI 로 전달
                cb(None, e)

        fut.add_done_callback(_done)


class Controller:
    def __init__(self, view):
        self.v = v = view
        self.worker = _Worker()
        self.q: "queue.Queue" = queue.Queue()
        self.busy = False
        self.file = None

        v.on_scan = self.scan
        v.on_refresh = self.refresh
        v.on_pick = self.pick
        v.on_install_append = lambda: self.install(append=True)
        v.on_install_replace = lambda: self.install(append=False)
        v.on_delete = self.delete

        self.v.root.after(100, self._pump)

    # ---- 스레드 → Tk 전달 ----
    def _post(self, fn):
        self.q.put(fn)

    def _pump(self):
        while True:
            try:
                fn = self.q.get_nowait()
            except queue.Empty:
                break
            try:
                fn()
            except Exception as e:  # noqa: BLE001
                self.v.log(f"[UI 오류] {e}", "err")
        self.v.root.after(100, self._pump)

    def _busy(self, busy, status=None):
        self.busy = busy
        self.v.set_busy(busy)
        if status:
            self.v.set_status(status)

    def _run(self, coro, on_ok, status):
        """공통: 바쁨 표시 → 코루틴 실행 → 결과를 메인 스레드에서 처리."""
        if self.busy:
            return
        self._busy(True, status)

        def cb(res, err):
            def ui():
                self._busy(False, "준비됨")
                if err:
                    self.v.log(f"[실패] {err}", "err")
                    if "0x0A" in str(err) or "0A rejected" in str(err):
                        self.v.log("힌트: 빈 칸이 없을 수 있습니다. 목록에서 슬롯을 골라 '덮어쓰기'로 설치하세요.", "warn")
                    return
                on_ok(res)
            self._post(ui)

        self.worker.submit(coro, cb)

    # ---- 핸들러 ----
    def scan(self):
        self.v.log("기기 스캔 시작… (약 10초)")

        def ok(res):
            self.v.set_devices(res)
            if res:
                self.v.log(f"CMF 워치 {len(res)}대 발견.", "ok")
            else:
                self.v.log("CMF 워치를 못 찾았습니다. Nothing X 를 닫고 워치를 깨웠는지 확인하세요.", "warn")

        self._run(model.scan(10.0), ok, "스캔 중…")

    def refresh(self):
        self.v.log("워치에 연결해 설치된 페이스를 읽습니다…")

        def ok(res):
            self.v.set_dials(res)
            if res:
                self.v.log(f"페이스 {len(res['ids'])}개. 덮어쓰기/삭제하려면 위 목록에서 슬롯을 고르세요.")
            else:
                self.v.log("설치 목록(0xA055)을 못 받았습니다.", "warn")

        self._run(model.dials(self.v.selected_address()), ok, "연결·목록 읽는 중…")

    def pick(self):
        p = self.v.ask_open_file()
        if not p:
            return
        self.file = p
        self.v.set_file(p)
        self.v.log(f"파일 선택: {p}")
        # 미리보기 렌더는 워커 스레드에서(디코딩이 UI 를 막지 않도록)
        self.v.set_preview(None)

        async def _render():
            return model.render_preview(p)

        def cb(img, err):
            def ui():
                if err:
                    self.v.log(f"[미리보기 불가] {err}", "warn")
                    self.v.set_preview(None)
                else:
                    self.v.set_preview(img)
            self._post(ui)

        self.worker.submit(_render(), cb)

    def install(self, append):
        if self.busy:
            return
        if not self.file:
            self.v.warn("파일 없음", ".bin 파일을 먼저 선택하세요.")
            return
        if append:
            old_id = 0
        else:
            d = self.v.selected_dial()
            if d is None:
                self.v.warn("슬롯 미선택", "덮어쓸 슬롯을 목록에서 고르세요.")
                return
            if not self.v.confirm("확인",
                                  f"슬롯 {d} (0x{d:08x}) 을 덮어씁니다.\n그 자리의 기본 페이스는 "
                                  "Nothing X 갤러리에서 다시 받을 수 있습니다. 계속할까요?"):
                return
            old_id = d

        self.v.set_progress(0)
        self.v.log(f"설치 시작: ({'빈 칸' if append else f'슬롯 {old_id} 덮어쓰기'})")

        def progress(sent, total, pct):
            self._post(lambda: self.v.set_progress(pct))

        def ok(res):
            if res and res["code"] == 1:
                self.v.set_progress(100)
                self.v.log(f"✅ 설치 완료: {res['name']}  ({res['sent']}/{res['total']} bytes)", "ok")
                self.refresh()
            else:
                self.v.log(f"[설치 실패] 코드 {res}", "err")

        self._run(model.install(self.v.selected_address(), self.file, old_id, progress),
                  ok, "설치 중…")

    def delete(self):
        if self.busy:
            return
        d = self.v.selected_dial()
        if d is None:
            self.v.warn("슬롯 미선택", "삭제할 슬롯을 목록에서 고르세요.")
            return
        if not self.file:
            self.v.warn("채움 파일 필요", "삭제는 전송 채움용 .bin 이 필요합니다. 아무 .bin 이나 선택하세요.")
            return
        if not self.v.confirm("삭제 확인", f"슬롯 {d} (0x{d:08x}) 페이스를 삭제합니다. 계속할까요?"):
            return

        self.v.log(f"삭제 시작: 슬롯 {d} (0x{d:08x})")

        def ok(res):
            if res and res["code"] == 1:
                self.v.log(f"✅ 삭제 완료: 슬롯 {d}", "ok")
                self.refresh()
            else:
                self.v.log(f"[삭제 실패] 코드 {res}", "err")

        self._run(model.delete(self.v.selected_address(), self.file, d), ok, "삭제 중…")
