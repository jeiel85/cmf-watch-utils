"""Controller — View 이벤트를 Model 호출로 잇고, 결과로 View 를 갱신한다.

느리고 비동기인 BLE 작업은 워커 스레드의 asyncio 루프에서 돌리고, 결과·로그·진행률은
큐를 통해 Tk 메인 스레드로 넘겨(스레드 안전) 화면을 갱신한다.
"""
import os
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
        v.on_select_dial = self.select_dial
        v.on_set_active = self.set_active

        self.v.root.after(100, self._pump)
        self.v.root.after(500, self.scan)  # 실행하면 자동으로 스캔 → 잡히면 자동 연결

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
        try:
            self.v.root.after(100, self._pump)
        except Exception:
            pass  # 창이 닫히는 중이면 재예약 생략

    def _busy(self, busy, status=None):
        self.busy = busy
        self.v.set_busy(busy)
        if busy:
            self.v.start_activity()   # 멈춤이 아니라 '진행 중'임을 진행바로 표시
        else:
            self.v.stop_activity()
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
                    self.v.log(f"실패: {err}", "err")
                    if "0x0A" in str(err) or "0A rejected" in str(err):
                        self.v.log("빈 칸 없음 — 슬롯을 골라 덮어쓰기", "warn")
                    return
                on_ok(res)
            self._post(ui)

        self.worker.submit(coro, cb)

    # ---- 핸들러 ----
    def scan(self):
        def ok(res):
            self.v.set_devices(res)
            if res:
                self.v.log(f"워치 {len(res)}대 · 연결 중", "ok")
                self.refresh()  # 잡히면 자동으로 연결·목록 읽기
            else:
                self.v.log("워치를 찾지 못함", "warn")
                self.v.set_status("워치 없음")

        self._run(model.scan(10.0), ok, "워치 검색 중…")

    def refresh(self):
        def ok(res):
            self.v.set_dials(res)
            if res:
                self.v.log(f"페이스 {len(res['ids'])}개", "ok")
                name = self.v.selected_name()
                self.v.set_status(f"연결됨 · {name}" if name else "연결됨")
            else:
                self.v.log("목록을 받지 못함", "warn")

        self._run(model.dials(self.v.selected_address()), ok, "연결 중…")

    def pick(self):
        p = self.v.ask_open_file()
        if not p:
            return
        self.file = p
        self.v.set_file(p)
        self.v.set_preview(None, "")

        async def _render():
            return model.render_preview(p)

        def cb(img, err):
            def ui():
                if err:
                    self.v.log(f"미리보기 실패: {err}", "warn")
                    self.v.set_preview(None, "미리보기 불가")
                else:
                    self.v.set_preview(img, os.path.basename(p))
            self._post(ui)

        self.worker.submit(_render(), cb)

    def select_dial(self):
        """슬롯 선택 시: 이 앱으로 설치해 캐시된 썸네일이 있으면 미리보기."""
        if self.busy:
            return
        d = self.v.selected_dial()
        if d is None:
            return
        img = model.cached_thumbnail(d)
        if img is not None:
            self.v.set_preview(img, f"0x{d:08x}")
        else:
            self.v.set_preview(None, "원본 없음")

    def set_active(self):
        """선택한 슬롯의 페이스를 워치 화면에 표시한다."""
        if self.busy:
            return
        d = self.v.selected_dial()
        if d is None:
            self.v.warn("슬롯 미선택", "표시할 페이스를 목록에서 고르세요.")
            return

        def ok(res):
            self.v.set_dials(res)
            self.v.log(f"표시 중: 0x{d:08x}", "ok")

        self._run(model.set_active(self.v.selected_address(), d), ok, "페이스 바꾸는 중…")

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
            if not self.v.confirm("덮어쓰기", f"슬롯 {d} (0x{d:08x})을 덮어쓸까요?"):
                return
            old_id = d

        self.v.set_progress(0)

        def progress(sent, total, pct):
            self._post(lambda: self.v.set_progress(pct))

        def ok(res):
            if res and res["code"] == 1:
                self.v.set_progress(100)
                self.v.log(f"설치됨: {res['name']}", "ok")
                # 설치된 슬롯 미리보기용 썸네일 캐시(dial id ← 설치 결과)
                model.cache_thumbnail(self.file, res["new_id"])
                self.refresh()
            else:
                self.v.log(f"설치 실패: {res}", "err")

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
            self.v.warn("파일 필요", "전송 채움용 .bin 을 하나 선택하세요.")
            return
        if not self.v.confirm("삭제", f"슬롯 {d} (0x{d:08x})을 삭제할까요?"):
            return

        def ok(res):
            if res and res["code"] == 1:
                self.v.log(f"삭제됨: 슬롯 {d}", "ok")
                self.refresh()
            else:
                self.v.log(f"삭제 실패: {res}", "err")

        self._run(model.delete(self.v.selected_address(), self.file, d), ok, "삭제 중…")
