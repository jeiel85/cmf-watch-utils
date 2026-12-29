"""View — Tkinter 위젯과 스타일만. BLE/디코딩 로직 없음(관심사 분리).

레이아웃(getdesign.md 7절): 헤더 → 연결 바 → 2단(좌: 슬롯 목록 / 우: 둥근 미리보기·파일·동작)
→ 진행바 → 로그 → 상태바. 컨트롤러는 on_* 훅에 콜백을 할당하고 set_*/log 로 갱신한다.
"""
import os
import sys
import tkinter as tk
from pathlib import Path
from tkinter import ttk, filedialog, messagebox

from PIL import Image, ImageTk

from . import theme

PREVIEW_SIZE = 236
RIGHT_W = 300


def _resource(rel):
    """개발/빌드(exe) 양쪽에서 리소스 경로 해석."""
    base = getattr(sys, "_MEIPASS", str(Path(__file__).resolve().parents[1]))
    return Path(base) / rel


class View:
    def __init__(self, root):
        self.root = root
        self._preview_photo = None
        self._header_photo = None
        self._devices = []
        # 컨트롤러가 채우는 이벤트 훅
        self.on_scan = None
        self.on_refresh = None
        self.on_pick = None
        self.on_install_append = None
        self.on_install_replace = None
        self.on_delete = None
        self.on_select_dial = None

        root.title("CMF 워치페이스 설치기")
        root.minsize(760, 640)
        self._build()

    # ---------- 레이아웃 ----------
    def _build(self):
        outer = ttk.Frame(self.root, padding=16)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(0, weight=1)   # 좌: 가변
        outer.columnconfigure(1, minsize=RIGHT_W)  # 우: 고정폭
        outer.rowconfigure(2, weight=1)      # 본문 행이 늘어남

        self._build_header(outer)
        self._build_connbar(outer)
        self._build_left(outer)
        self._build_right(outer)
        self._build_footer(outer)

        self._action_btns = [self.btn_scan, self.btn_refresh, self.btn_append,
                             self.btn_replace, self.btn_delete]

    def _build_header(self, outer):
        head = ttk.Frame(outer)
        head.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 12))
        try:
            ico = Image.open(_resource("assets/icon.png")).resize((44, 44), Image.LANCZOS)
            self._header_photo = ImageTk.PhotoImage(ico)
            ttk.Label(head, image=self._header_photo).pack(side="left", padx=(0, 12))
        except Exception:
            pass
        box = ttk.Frame(head)
        box.pack(side="left", fill="y")
        ttk.Label(box, text="CMF 워치페이스 설치기", style="Title.TLabel").pack(
            anchor="w", expand=True)

    def _build_connbar(self, outer):
        bar = ttk.Frame(outer)
        bar.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 12))
        ttk.Label(bar, text="기기").pack(side="left", padx=(0, 8))
        self.dev_cmb = ttk.Combobox(bar, state="readonly", values=[])
        self.dev_cmb.pack(side="left", fill="x", expand=True)
        self.btn_scan = ttk.Button(bar, text="스캔", width=8,
                                   command=lambda: self._fire(self.on_scan))
        self.btn_scan.pack(side="left", padx=(8, 0))
        self.btn_refresh = ttk.Button(bar, text="연결·새로고침", width=14,
                                      command=lambda: self._fire(self.on_refresh))
        self.btn_refresh.pack(side="left", padx=(8, 0))

    def _build_left(self, outer):
        card = ttk.LabelFrame(outer, text="  설치된 페이스 (슬롯)  ", padding=12)
        card.grid(row=2, column=0, sticky="nsew", padx=(0, 12))
        card.rowconfigure(0, weight=1)
        card.columnconfigure(0, weight=1)
        self.tree = ttk.Treeview(card, columns=("idx", "hex", "dec"),
                                 show="headings", selectmode="browse")
        for col, head, w, anc in (("idx", "#", 40, "center"),
                                  ("hex", "dial id (hex)", 150, "center"),
                                  ("dec", "dial id (dec)", 150, "center")):
            self.tree.heading(col, text=head)
            self.tree.column(col, width=w, anchor=anc, stretch=(col == "dec"))
        self.tree.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(card, orient="vertical", command=self.tree.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._fire(self.on_select_dial))
        self.cap_lbl = ttk.Label(card, style="Muted.TLabel", text="")
        self.cap_lbl.grid(row=1, column=0, columnspan=2, sticky="w", pady=(10, 0))

    def _build_right(self, outer):
        col = ttk.Frame(outer)
        col.grid(row=2, column=1, sticky="nsew")

        # 둥근 미리보기(워치 베젤 느낌의 어두운 패널)
        pv = tk.Frame(col, width=PREVIEW_SIZE + 24, height=PREVIEW_SIZE + 24,
                      bg=theme.PREVIEW_BG, highlightthickness=1,
                      highlightbackground="#2A2C33")
        pv.pack()
        pv.pack_propagate(False)
        self.preview = tk.Label(pv, bg=theme.PREVIEW_BG, fg=theme.MUTED,
                                text="미리보기", font=("Segoe UI", 10))
        self.preview.pack(expand=True)
        self.prev_cap = ttk.Label(col, style="Muted.TLabel", anchor="center", text="")
        self.prev_cap.pack(fill="x", pady=(6, 12))

        # 파일 선택
        ttk.Button(col, text=".bin 파일 선택",
                   command=lambda: self._fire(self.on_pick)).pack(fill="x")
        self.file_lbl = ttk.Label(col, style="Muted.TLabel", anchor="center",
                                  text="선택된 파일 없음", wraplength=RIGHT_W - 8)
        self.file_lbl.pack(fill="x", pady=(6, 14))

        # 동작(세로 풀폭, 주요 동작은 액센트)
        self.btn_append = ttk.Button(col, text="빈 칸에 설치", style="Accent.TButton",
                                     command=lambda: self._fire(self.on_install_append))
        self.btn_append.pack(fill="x", pady=(0, 6))
        self.btn_replace = ttk.Button(col, text="선택 슬롯 덮어쓰기",
                                      command=lambda: self._fire(self.on_install_replace))
        self.btn_replace.pack(fill="x", pady=(0, 6))
        self.btn_delete = ttk.Button(col, text="선택 슬롯 삭제",
                                     command=lambda: self._fire(self.on_delete))
        self.btn_delete.pack(fill="x")

    def _build_footer(self, outer):
        self.prog = ttk.Progressbar(outer, mode="determinate", maximum=100,
                                    style="Accent.Horizontal.TProgressbar")
        self.prog.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(14, 8))

        self.log_txt = tk.Text(outer, height=6, wrap="word", state="disabled",
                               bg=theme.LOG_BG, fg=theme.LOG_FG, relief="flat",
                               font=("Consolas", 9), padx=10, pady=8,
                               highlightthickness=1, highlightbackground="#2A2C33")
        self.log_txt.tag_configure("ok", foreground=theme.SUCCESS)
        self.log_txt.tag_configure("err", foreground=theme.DANGER)
        self.log_txt.tag_configure("warn", foreground=theme.WARNING)
        self.log_txt.grid(row=4, column=0, columnspan=2, sticky="nsew")

        self.status = ttk.Label(outer, text="준비됨", relief="sunken", anchor="w",
                                padding=(10, 5))
        self.status.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(8, 0))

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
            self.cap_lbl.configure(text="")
            return
        for i, v in enumerate(parsed["ids"]):
            self.tree.insert("", "end", values=(i, f"0x{v:08x}", v))
        self.cap_lbl.configure(text=f"{parsed['count']} / {parsed['capacity']} 슬롯 사용")

    def selected_dial(self):
        sel = self.tree.selection()
        if not sel:
            return None
        return int(self.tree.item(sel[0], "values")[2])

    def set_file(self, path):
        self.file_lbl.configure(text=os.path.basename(path) if path else "선택된 파일 없음")

    def set_preview(self, pil_image, caption=None):
        if pil_image is None:
            self._preview_photo = None
            self.preview.configure(image="", text="미리보기 없음")
        else:
            self._preview_photo = ImageTk.PhotoImage(pil_image)
            self.preview.configure(image=self._preview_photo, text="")
        if caption is not None:
            self.prev_cap.configure(text=caption)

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
