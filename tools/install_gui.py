"""CMF Watch Pro 2 — 워치페이스 설치 GUI.

터치가 고장난 기기에서도 PC 블루투스로 워치페이스를 스캔·설치·삭제할 수 있는 작은 창.
BLE 로직은 전부 기존 cmf_watch_utils 를 그대로 쓰고(관심사 분리), 여기서는 UI 와
스레드 처리만 담당한다. 느린/비동기 BLE 작업은 워커 스레드의 asyncio 루프에서 돌리고,
결과·로그·진행률은 큐를 통해 Tk 메인 스레드로 넘겨 화면을 갱신한다.

실행:  python -m uv run python tools/install_gui.py
자가점검:  python -m uv run python tools/install_gui.py --selftest   (워치 없이 구성만 확인)
"""
import os
import sys
import queue
import asyncio
import threading
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cmf_watch_utils import cmf_watch as cw  # noqa: E402

import tkinter as tk  # noqa: E402
from tkinter import ttk, filedialog, messagebox  # noqa: E402


# ---- BLE 워커: 전용 스레드에서 asyncio 루프 하나를 계속 돌린다 ----
class BleWorker:
    def __init__(self):
        self.loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self):
        asyncio.set_event_loop(self.loop)
        self.loop.run_forever()

    def submit(self, coro, on_done):
        """coro 를 워커 루프에서 실행하고, 끝나면 on_done(result, error) 를 큐로 넘긴다."""
        fut = asyncio.run_coroutine_threadsafe(coro, self.loop)

        def _cb(f):
            try:
                res, err = f.result(), None
            except Exception as e:  # noqa: BLE001 - UI 로 전달해 보여줄 것
                res, err = None, e
            on_done(res, err)

        fut.add_done_callback(_cb)


ARGS = SimpleNamespace(repair=False)  # ensure_session 이 참조하는 최소 네임스페이스


async def _scan(timeout):
    devs = await cw.BleakScanner.discover(timeout=timeout)
    out = []
    for d in devs:
        name = d.name or ""
        if name.startswith(cw.DEFAULT_NAME_PREFIX):
            out.append((name, d.address))
    return out


async def _dials(address):
    w = cw.Watch(address=address, verbose=False)
    await w.connect(10.0)
    try:
        await cw.ensure_session(w, ARGS)
        frames = list(w.seen) + await w.collect_all(1.5)
        payloads = [b for _c1, c2, b in frames if c2 == 0xA055]
        if not payloads:
            return None
        return cw.parse_a055(payloads[-1])
    finally:
        await w.disconnect()


async def _install(address, path, old_id, progress):
    data = open(path, "rb").read()
    name = cw.Watch.wf_validate(data)
    w = cw.Watch(address=address, verbose=False)
    await w.connect(10.0)
    try:
        await cw.ensure_session(w, ARGS)
        code, new_id, name, sent = await w.wf_upload(
            data, old_id=old_id, seed=None, timeout=30.0, progress=progress)
        return {"code": code, "new_id": new_id, "name": name, "sent": sent, "total": len(data)}
    finally:
        await w.disconnect()


async def _delete(address, filler_path, dial_id):
    data = open(filler_path, "rb").read()
    cw.Watch.wf_validate(data)  # 전송 채움용 .bin 도 유효한 페이스여야 함
    w = cw.Watch(address=address, verbose=False)
    await w.connect(10.0)
    try:
        await cw.ensure_session(w, ARGS)
        code, _n, _nm, sent = await w.wf_upload(data, old_id=dial_id, new_id=0, timeout=30.0)
        return {"code": code, "sent": sent}
    finally:
        await w.disconnect()


class App:
    def __init__(self, root):
        self.root = root
        self.worker = BleWorker()
        self.ui_q: queue.Queue = queue.Queue()
        self.busy = False
        self.devices = []       # [(name, address)]
        self.file_path = None   # 선택한 .bin
        self.dials = None       # parse_a055 결과

        root.title("CMF 워치페이스 설치기")
        root.minsize(560, 560)
        self._build()
        self.root.after(100, self._pump)

    # ---- 레이아웃 ----
    def _build(self):
        pad = {"padx": 8, "pady": 4}
        frm = ttk.Frame(self.root, padding=10)
        frm.pack(fill="both", expand=True)

        note = ("설치 전: 폰에서 Nothing X 를 닫고(또는 폰 블루투스 OFF), "
                "크라운 버튼으로 워치를 깨워 이 PC 옆에 두세요. 워치는 한 번에 앱 하나만 붙습니다.")
        ttk.Label(frm, text=note, wraplength=520, foreground="#555").pack(fill="x", **pad)

        # 1) 기기
        box = ttk.LabelFrame(frm, text="1. 기기", padding=8)
        box.pack(fill="x", **pad)
        self.dev_cmb = ttk.Combobox(box, state="readonly", width=40, values=[])
        self.dev_cmb.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.btn_scan = ttk.Button(box, text="스캔", command=self.on_scan)
        self.btn_scan.pack(side="left")

        # 2) 설치된 페이스
        box2 = ttk.LabelFrame(frm, text="2. 워치에 설치된 페이스 (슬롯)", padding=8)
        box2.pack(fill="both", expand=True, **pad)
        self.tree = ttk.Treeview(box2, columns=("idx", "hex", "dec"), show="headings", height=7)
        for c, t, w in (("idx", "#", 40), ("hex", "dial id (hex)", 160), ("dec", "dial id (dec)", 160)):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, anchor="center")
        self.tree.pack(side="left", fill="both", expand=True)
        self.btn_refresh = ttk.Button(box2, text="연결·목록\n새로고침", command=self.on_refresh)
        self.btn_refresh.pack(side="left", padx=8)
        self.cap_lbl = ttk.Label(frm, text="용량: - / -")
        self.cap_lbl.pack(fill="x", padx=8)

        # 3) 파일 + 동작
        box3 = ttk.LabelFrame(frm, text="3. 페이스 파일(.bin)", padding=8)
        box3.pack(fill="x", **pad)
        self.file_lbl = ttk.Label(box3, text="선택된 파일 없음", foreground="#555")
        self.file_lbl.pack(side="left", fill="x", expand=True)
        ttk.Button(box3, text=".bin 선택", command=self.on_pick).pack(side="left")

        box4 = ttk.Frame(frm)
        box4.pack(fill="x", **pad)
        self.btn_append = ttk.Button(box4, text="빈 칸에 설치", command=lambda: self.on_install(append=True))
        self.btn_append.pack(side="left")
        self.btn_replace = ttk.Button(box4, text="선택 슬롯 덮어쓰기", command=lambda: self.on_install(append=False))
        self.btn_replace.pack(side="left", padx=6)
        self.btn_delete = ttk.Button(box4, text="선택 슬롯 삭제", command=self.on_delete)
        self.btn_delete.pack(side="left")

        self.prog = ttk.Progressbar(frm, mode="determinate", maximum=100)
        self.prog.pack(fill="x", **pad)

        # 로그
        self.log = tk.Text(frm, height=9, wrap="word", state="disabled", bg="#111", fg="#ddd")
        self.log.pack(fill="both", expand=True, **pad)
        self.status = ttk.Label(frm, text="준비됨", relief="sunken", anchor="w")
        self.status.pack(fill="x")

    # ---- Tk 스레드에서만 호출되는 헬퍼 ----
    def _log(self, msg):
        self.log.configure(state="normal")
        self.log.insert("end", msg + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _set_busy(self, busy, status=None):
        self.busy = busy
        state = "disabled" if busy else "normal"
        for b in (self.btn_scan, self.btn_refresh, self.btn_append, self.btn_replace, self.btn_delete):
            b.configure(state=state)
        if status:
            self.status.configure(text=status)

    def _post(self, fn):
        """워커 스레드 → Tk 스레드로 작업 전달."""
        self.ui_q.put(fn)

    def _pump(self):
        while True:
            try:
                fn = self.ui_q.get_nowait()
            except queue.Empty:
                break
            try:
                fn()
            except Exception as e:  # noqa: BLE001
                self._log(f"[UI 오류] {e}")
        self.root.after(100, self._pump)

    def _selected_address(self):
        i = self.dev_cmb.current()
        return self.devices[i][1] if 0 <= i < len(self.devices) else None

    def _selected_dial(self):
        sel = self.tree.selection()
        if not sel:
            return None
        return int(self.tree.item(sel[0], "values")[2])  # dec

    # ---- 버튼 핸들러 ----
    def on_scan(self):
        if self.busy:
            return
        self._set_busy(True, "스캔 중… (약 10초)")
        self._log("기기 스캔 시작…")

        def done(res, err):
            def ui():
                self._set_busy(False, "준비됨")
                if err:
                    self._log(f"[스캔 실패] {err}")
                    return
                self.devices = res or []
                self.dev_cmb.configure(values=[f"{n}  ({a})" for n, a in self.devices])
                if self.devices:
                    self.dev_cmb.current(0)
                    self._log(f"CMF 워치 {len(self.devices)}대 발견.")
                else:
                    self._log("CMF 워치를 못 찾았습니다. Nothing X 를 닫고 워치를 깨웠는지 확인하세요.")
            self._post(ui)

        self.worker.submit(_scan(10.0), done)

    def on_refresh(self):
        if self.busy:
            return
        self._set_busy(True, "연결·목록 읽는 중…")
        self._log("워치에 연결해 설치된 페이스를 읽습니다…")

        def done(res, err):
            def ui():
                self._set_busy(False, "준비됨")
                if err:
                    self._log(f"[연결/목록 실패] {err}")
                    return
                self.dials = res
                for r in self.tree.get_children():
                    self.tree.delete(r)
                if not res:
                    self._log("설치 목록(0xA055)을 못 받았습니다.")
                    self.cap_lbl.configure(text="용량: - / -")
                    return
                for i, v in enumerate(res["ids"]):
                    self.tree.insert("", "end", values=(i, f"0x{v:08x}", v))
                self.cap_lbl.configure(text=f"용량: {res['count']} / {res['capacity']} 사용 중  (활성 인덱스 {res['byte1']})")
                self._log(f"페이스 {len(res['ids'])}개. 덮어쓰기/삭제하려면 위 목록에서 슬롯을 고르세요.")
            self._post(ui)

        self.worker.submit(_dials(self._selected_address()), done)

    def on_pick(self):
        p = filedialog.askopenfilename(title="워치페이스 .bin 선택", filetypes=[("워치페이스", "*.bin"), ("모든 파일", "*.*")])
        if p:
            self.file_path = p
            self.file_lbl.configure(text=os.path.basename(p))
            self._log(f"파일 선택: {p}")

    def on_install(self, append):
        if self.busy:
            return
        if not self.file_path:
            messagebox.showwarning("파일 없음", ".bin 파일을 먼저 선택하세요.")
            return
        if append:
            old_id = 0
        else:
            d = self._selected_dial()
            if d is None:
                messagebox.showwarning("슬롯 미선택", "덮어쓸 슬롯을 목록에서 고르세요.")
                return
            if not messagebox.askyesno("확인", f"슬롯 {d} (0x{d:08x}) 을 덮어씁니다. 그 자리의 기본 페이스는\nNothing X 갤러리에서 다시 받을 수 있습니다. 계속할까요?"):
                return
            old_id = d
        self._set_busy(True, "설치 중…")
        self.prog.configure(value=0)
        self._log(f"설치 시작: {os.path.basename(self.file_path)}  ({'빈 칸' if append else f'슬롯 {old_id} 덮어쓰기'})")

        def progress(sent, total, pct):
            self._post(lambda: self.prog.configure(value=pct))

        def done(res, err):
            def ui():
                self._set_busy(False, "준비됨")
                if err:
                    self._log(f"[설치 실패] {err}")
                    if "0x0A" in str(err) or "0A" in str(err):
                        self._log("힌트: 빈 칸이 없을 수 있습니다. 목록에서 슬롯을 골라 '덮어쓰기'로 설치하세요.")
                    return
                if res and res["code"] == 1:
                    self.prog.configure(value=100)
                    self._log(f"✅ 설치 완료: {res['name']}  ({res['sent']}/{res['total']} bytes)")
                    self.on_refresh()
                else:
                    self._log(f"[설치 실패] 코드 {res}")
            self._post(ui)

        self.worker.submit(_install(self._selected_address(), self.file_path, old_id, progress), done)

    def on_delete(self):
        if self.busy:
            return
        d = self._selected_dial()
        if d is None:
            messagebox.showwarning("슬롯 미선택", "삭제할 슬롯을 목록에서 고르세요.")
            return
        if not self.file_path:
            messagebox.showwarning("채움 파일 필요", "삭제는 전송 채움용 .bin 이 필요합니다. 아무 .bin 이나 선택하세요.")
            return
        if not messagebox.askyesno("삭제 확인", f"슬롯 {d} (0x{d:08x}) 페이스를 삭제합니다. 계속할까요?"):
            return
        self._set_busy(True, "삭제 중…")
        self._log(f"삭제 시작: 슬롯 {d} (0x{d:08x})")

        def done(res, err):
            def ui():
                self._set_busy(False, "준비됨")
                if err:
                    self._log(f"[삭제 실패] {err}")
                    return
                if res and res["code"] == 1:
                    self._log(f"✅ 삭제 완료: 슬롯 {d}")
                    self.on_refresh()
                else:
                    self._log(f"[삭제 실패] 코드 {res}")
            self._post(ui)

        self.worker.submit(_delete(self._selected_address(), self.file_path, d), done)


def main():
    selftest = "--selftest" in sys.argv
    root = tk.Tk()
    if selftest:
        root.withdraw()  # 창을 띄우지 않고 구성만 확인
    App(root)
    if selftest:
        root.update()
        root.destroy()
        print("selftest OK: GUI 구성 성공")
        return
    root.mainloop()


if __name__ == "__main__":
    main()
