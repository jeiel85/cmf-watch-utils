"""View — Tkinter 위젯과 스타일만. BLE/디코딩 로직 없음(관심사 분리).

컨트롤러는 on_* 훅에 콜백을 할당하고, set_*/log 로 화면을 갱신한다.
"""
import os
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from PIL import ImageTk

from . import theme

PREVIEW_SIZE = 220


class View:
    def __init__(self, root):
        self.root = root
        self._preview_photo = None   # GC 방지용 참조 보관
        self._devices = []           # [(name, address)]
        # 컨트롤러가 채우는 이벤트 훅
        self.on_scan = None
        self.on_refresh = None
        self.on_pick = None
        self.on_install_append = None
        self.on_install_replace = None
        self.on_delete = None

        root.title("CMF 워치페이스 설치기")
        root.minsize(640, 740)
        self._build()

    # ---------- 레이아웃 ----------
    def _build(self):
        pm = {"padx": theme.PAD_M, "pady": theme.PAD_S}
        frm = ttk.Frame(self.root, padding=theme.PAD_L)
        frm.pack(fill="both", expand=True)

        ttk.Label(frm, text="CMF 워치페이스 설치기", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            frm, style="Muted.TLabel", wraplength=600, justify="left",
            text=("설치 전: 폰에서 Nothing X 를 닫고(또는 폰 블루투스 OFF), 크라운 버튼으로 "
                  "워치를 깨워 이 PC 옆에 두세요. 워치는 한 번에 앱 하나만 붙습니다."),
        ).pack(anchor="w", pady=(2, theme.PAD_M))

        # 1) 기기
        c1 = ttk.LabelFrame(frm, text="1. 기기", padding=theme.PAD_M)
        c1.pack(fill="x", **pm)
        self.dev_cmb = ttk.Combobox(c1, state="readonly", values=[])
        self.dev_cmb.pack(side="left", fill="x", expand=True, padx=(0, theme.PAD_M))
        self.btn_scan = ttk.Button(c1, text="스캔", command=lambda: self._fire(self.on_scan))
        self.btn_scan.pack(side="left")

        # 2) 설치된 페이스
        c2 = ttk.LabelFrame(frm, text="2. 워치에 설치된 페이스 (슬롯)", padding=theme.PAD_M)
        c2.pack(fill="both", expand=True, **pm)
        self.tree = ttk.Treeview(c2, columns=("idx", "hex", "dec"),
                                 show="headings", height=6)
        for col, head, w, anc in (("idx", "#", 44, "center"),
                                  ("hex", "dial id (hex)", 170, "center"),
                                  ("dec", "dial id (dec)", 170, "center")):
            self.tree.heading(col, text=head)
            self.tree.column(col, width=w, anchor=anc)
        self.tree.pack(side="left", fill="both", expand=True)
        self.btn_refresh = ttk.Button(c2, text="연결·목록\n새로고침",
                                      command=lambda: self._fire(self.on_refresh))
        self.btn_refresh.pack(side="left", padx=theme.PAD_M)
        self.cap_lbl = ttk.Label(frm, style="Muted.TLabel", text="용량: - / -")
        self.cap_lbl.pack(anchor="w", padx=theme.PAD_M)

        # 3) 파일 + 미리보기
        c3 = ttk.LabelFrame(frm, text="3. 페이스 파일 (.bin) · 미리보기", padding=theme.PAD_M)
        c3.pack(fill="x", **pm)
        left = ttk.Frame(c3)
        left.pack(side="left", fill="both", expand=True, anchor="n")
        ttk.Button(left, text=".bin 선택",
                   command=lambda: self._fire(self.on_pick)).pack(anchor="w")
        self.file_lbl = ttk.Label(left, style="Muted.TLabel",
                                  text="선택된 파일 없음", wraplength=320, justify="left")
        self.file_lbl.pack(anchor="w", pady=(theme.PAD_S, 0))
        # 미리보기 패널(정사각, 워치 베젤 느낌의 어두운 배경)
        pv = tk.Frame(c3, width=PREVIEW_SIZE + 16, height=PREVIEW_SIZE + 16,
                      bg=theme.PREVIEW_BG)
        pv.pack(side="right")
        pv.pack_propagate(False)
        self.preview = tk.Label(pv, bg=theme.PREVIEW_BG, fg=theme.MUTED,
                                text="미리보기", font=("Segoe UI", 10))
        self.preview.pack(expand=True)

        # 동작
        act = ttk.Frame(frm)
        act.pack(fill="x", **pm)
        self.btn_append = ttk.Button(act, text="빈 칸에 설치", style="Accent.TButton",
                                     command=lambda: self._fire(self.on_install_append))
        self.btn_append.pack(side="left")
        self.btn_replace = ttk.Button(act, text="선택 슬롯 덮어쓰기",
                                      command=lambda: self._fire(self.on_install_replace))
        self.btn_replace.pack(side="left", padx=theme.PAD_M)
        self.btn_delete = ttk.Button(act, text="선택 슬롯 삭제",
                                     command=lambda: self._fire(self.on_delete))
        self.btn_delete.pack(side="left")

        self.prog = ttk.Progressbar(frm, mode="determinate", maximum=100,
                                    style="Accent.Horizontal.TProgressbar")
        self.prog.pack(fill="x", **pm)

        self.log_txt = tk.Text(frm, height=9, wrap="word", state="disabled",
                               bg=theme.LOG_BG, fg=theme.LOG_FG, relief="flat",
                               font=("Consolas", 9), padx=8, pady=6)
        self.log_txt.tag_configure("ok", foreground=theme.SUCCESS)
        self.log_txt.tag_configure("err", foreground=theme.DANGER)
        self.log_txt.tag_configure("warn", foreground=theme.WARNING)
        self.log_txt.pack(fill="both", expand=True, **pm)

        self.status = ttk.Label(frm, text="준비됨", relief="sunken", anchor="w",
                                padding=(theme.PAD_M, theme.PAD_S))
        self.status.pack(fill="x")

        self._action_btns = [self.btn_scan, self.btn_refresh, self.btn_append,
                             self.btn_replace, self.btn_delete]

    # ---------- 컨트롤러가 호출하는 갱신 API ----------
    @staticmethod
    def _fire(cb):
        if cb:
            cb()

    def set_devices(self, devices):
        self._devices = devices or []
        self.dev_cmb.configure(values=[f"{n}  ({a})" for n, a in self._devices])
        if self._devices:
            self.dev_cmb.current(0)

    def selected_address(self):
        i = self.dev_cmb.current()
        return self._devices[i][1] if 0 <= i < len(self._devices) else None

    def set_dials(self, parsed):
        for r in self.tree.get_children():
            self.tree.delete(r)
        if not parsed:
            self.cap_lbl.configure(text="용량: - / -")
            return
        for i, v in enumerate(parsed["ids"]):
            self.tree.insert("", "end", values=(i, f"0x{v:08x}", v))
        self.cap_lbl.configure(
            text=f"용량: {parsed['count']} / {parsed['capacity']} 사용 중  "
                 f"(활성 인덱스 {parsed['byte1']})")

    def selected_dial(self):
        sel = self.tree.selection()
        if not sel:
            return None
        return int(self.tree.item(sel[0], "values")[2])

    def set_file(self, path):
        self.file_lbl.configure(text=os.path.basename(path) if path else "선택된 파일 없음")

    def set_preview(self, pil_image):
        if pil_image is None:
            self._preview_photo = None
            self.preview.configure(image="", text="미리보기 불가")
            return
        self._preview_photo = ImageTk.PhotoImage(pil_image)
        self.preview.configure(image=self._preview_photo, text="")

    def ask_open_file(self):
        return filedialog.askopenfilename(
            title="워치페이스 .bin 선택",
            filetypes=[("워치페이스", "*.bin"), ("모든 파일", "*.*")])

    def confirm(self, title, msg):
        return messagebox.askyesno(title, msg)

    def warn(self, title, msg):
        messagebox.showwarning(title, msg)

    def log(self, msg, kind=None):
        self.log_txt.configure(state="normal")
        self.log_txt.insert("end", msg + "\n", (kind,) if kind else ())
        self.log_txt.see("end")
        self.log_txt.configure(state="disabled")

    def set_status(self, text):
        self.status.configure(text=text)

    def set_progress(self, pct):
        self.prog.configure(value=pct)

    def set_busy(self, busy):
        state = "disabled" if busy else "normal"
        for b in self._action_btns:
            b.configure(state=state)
