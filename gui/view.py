"""View — Tkinter 위젯과 스타일만. BLE/디코딩 로직 없음(관심사 분리).

레이아웃(getdesign.md 7절): 헤더 → 연결 바 → 2단(좌: 슬롯 목록 / 우: 둥근 미리보기·파일·동작)
→ 진행바 → 로그 → 상태바. 컨트롤러는 on_* 훅에 콜백을 할당하고 set_*/log 로 갱신한다.

작업 중에는 진행바가 움직여(인디터미닛) '멈춤'이 아니라 '진행 중'임을 보여준다.
설치처럼 실제 퍼센트가 있는 작업은 결정형으로 전환한다.
"""
import os
import sys
import webbrowser
import tkinter as tk
from pathlib import Path
from tkinter import ttk, filedialog

from PIL import Image, ImageTk

from . import dialog, theme, watch

GLASS = 236
PANEL_H = 326
RIGHT_W = 320
APP_NAME = "CMF Dial"
FMC_STORE_URL = "https://fmc.tools"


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
        self.on_set_active = None
        self.on_screen = None

        root.title(APP_NAME)
        root.minsize(820, 760)
        try:
            self._icon = ImageTk.PhotoImage(Image.open(_resource("assets/icon.png")))
            root.iconphoto(True, self._icon)
        except Exception:
            pass
        theme.dark_titlebar(root)
        self._build()
        self.set_preview(None)

    # ---------- 레이아웃 ----------
    def _build(self):
        outer = ttk.Frame(self.root, padding=16)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(0, weight=1)
        outer.columnconfigure(1, minsize=RIGHT_W)
        outer.rowconfigure(2, weight=1)

        self._build_header(outer)
        self._build_connbar(outer)
        self._build_left(outer)
        self._build_right(outer)
        self._build_footer(outer)

        self._ttk_btns = [self.btn_scan, self.btn_refresh, self.btn_active,
                          self.btn_replace, self.btn_delete]

    def _build_header(self, outer):
        head = ttk.Frame(outer)
        head.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 14))
        try:
            ico = Image.open(_resource("assets/icon.png")).resize((44, 44), Image.LANCZOS)
            self._header_photo = ImageTk.PhotoImage(ico)
            ttk.Label(head, image=self._header_photo).pack(side="left", padx=(0, 12))
        except Exception:
            pass
        ttk.Label(head, text=APP_NAME, style="Title.TLabel").pack(
            side="left", anchor="center")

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
        self.tree = ttk.Treeview(card, columns=("idx", "name", "dec", "state"),
                                 show="headings", selectmode="browse")
        for col, head, w, anc in (("idx", "#", 40, "center"),
                                  ("name", "페이스", 200, "w"),
                                  ("dec", "dial id", 110, "center"),
                                  ("state", "상태", 80, "center")):
            self.tree.heading(col, text=head)
            self.tree.column(col, width=w, anchor=anc, stretch=(col == "name"))
        self.tree.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(card, orient="vertical", command=self.tree.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._fire(self.on_select_dial))
        self.tree.tag_configure("active", foreground=theme.ACCENT)
        self.cap_lbl = ttk.Label(card, style="Muted.TLabel", text="")
        self.cap_lbl.grid(row=1, column=0, columnspan=2, sticky="w", pady=(10, 0))
        self.btn_active = ttk.Button(card, text="선택한 페이스를 워치에 표시",
                                     command=lambda: self._fire(self.on_set_active))
        self.btn_active.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(10, 0))

    def _build_right(self, outer):
        col = ttk.Frame(outer)
        col.grid(row=2, column=1, sticky="nsew")

        self.preview = tk.Label(col, bd=0, highlightthickness=1,
                                highlightbackground=theme.BORDER)
        self.preview.pack()

        seg = tk.Frame(col, bg=theme.SURFACE_HI, padx=3, pady=3)
        seg.pack(pady=(10, 0))
        self._seg = {}
        for mode, text in (("main", "켜진 화면"), ("aod", "AOD")):
            b = tk.Button(seg, text=text, relief="flat", bd=0, width=11, pady=3,
                          font=("Segoe UI", 9, "bold"), highlightthickness=0,
                          disabledforeground="#5A5C63", activeforeground="white",
                          command=lambda m=mode: self.on_screen and self.on_screen(m))
            b.pack(side="left")
            self._seg[mode] = b
        self.set_screen("main", False)
        self.prev_cap = ttk.Label(col, style="Muted.TLabel", anchor="center", text="")
        self.prev_cap.pack(fill="x", pady=(8, 10))

        # 페이스 받는 곳 안내: FMC 스토어 링크 + "받은 .bin 을 아래에서 선택" 흐름
        self.link = ttk.Label(col, text="FMC 스토어에서 페이스 받기  ↗",
                              foreground=theme.ACCENT, cursor="hand2",
                              anchor="center", font=("Segoe UI", 9, "underline"))
        self.link.pack(fill="x")
        self.link.bind("<Button-1>", lambda e: self._open_url(FMC_STORE_URL))
        self.link.bind("<Enter>", lambda e: self.link.configure(foreground=theme.ACCENT_HOVER))
        self.link.bind("<Leave>", lambda e: self.link.configure(foreground=theme.ACCENT))
        ttk.Label(col, style="Muted.TLabel", anchor="center",
                  text="받은 .bin 파일을 아래에서 선택해 설치하세요",
                  wraplength=RIGHT_W - 8).pack(fill="x", pady=(4, 8))

        ttk.Button(col, text=".bin 파일 선택",
                   command=lambda: self._fire(self.on_pick)).pack(fill="x")
        self.file_lbl = ttk.Label(col, style="Muted.TLabel", anchor="center",
                                  text="선택된 파일 없음", wraplength=RIGHT_W - 8)
        self.file_lbl.pack(fill="x", pady=(6, 8))

        # 주요 동작: 오렌지 액센트(브랜드색)로 통일한 플랫 버튼 + 호버
        self.btn_append = tk.Button(col, text="빈 칸에 설치", relief="flat", bd=0,
                                    bg=theme.ACCENT, fg="white",
                                    activebackground=theme.ACCENT_HOVER,
                                    activeforeground="white",
                                    disabledforeground="#B8A79F",
                                    font=("Segoe UI", 10, "bold"), cursor="hand2",
                                    highlightthickness=0, pady=9,
                                    command=lambda: self._fire(self.on_install_append))
        self.btn_append.pack(fill="x", pady=(0, 8))
        self.btn_append.bind("<Enter>", self._append_hover(True))
        self.btn_append.bind("<Leave>", self._append_hover(False))

        self.btn_replace = ttk.Button(col, text="선택 슬롯 덮어쓰기",
                                      command=lambda: self._fire(self.on_install_replace))
        self.btn_replace.pack(fill="x", pady=(0, 6))
        self.btn_delete = ttk.Button(col, text="선택 슬롯 삭제",
                                     command=lambda: self._fire(self.on_delete))
        self.btn_delete.pack(fill="x")

    def _append_hover(self, entering):
        def handler(_e):
            if str(self.btn_append["state"]) == "disabled":
                return
            self.btn_append.configure(bg=theme.ACCENT_HOVER if entering else theme.ACCENT)
        return handler

    def _build_footer(self, outer):
        self.prog = ttk.Progressbar(outer, mode="determinate", maximum=100,
                                    style="Accent.Horizontal.TProgressbar")
        self.prog.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(14, 8))

        self.log_txt = tk.Text(outer, height=4, wrap="word", state="disabled",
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

    # ---------- 창 중앙 배치 ----------
    def center(self):
        self.root.update_idletasks()
        w, h = self.root.winfo_width(), self.root.winfo_height()
        x = (self.root.winfo_screenwidth() - w) // 2
        y = (self.root.winfo_screenheight() - h) // 3
        self.root.geometry(f"+{max(x, 0)}+{max(y, 0)}")

    # ---------- 진행 표시 ----------
    def start_activity(self):
        """퍼센트 없는 작업: 움직이는 진행바로 '진행 중'을 표시."""
        self.prog.configure(mode="indeterminate")
        self.prog.start(12)

    def stop_activity(self):
        try:
            self.prog.stop()
        except Exception:
            pass
        self.prog.configure(mode="determinate", value=0)

    def set_progress(self, pct):
        """실제 퍼센트가 오면 결정형으로 전환해 값 표시."""
        if str(self.prog.cget("mode")) != "determinate":
            try:
                self.prog.stop()
            except Exception:
                pass
            self.prog.configure(mode="determinate")
        self.prog.configure(value=pct)

    # ---------- 갱신 API ----------
    @staticmethod
    def _fire(cb):
        if cb:
            cb()

    @staticmethod
    def _open_url(url):
        try:
            webbrowser.open(url)
        except Exception:
            pass

    def set_devices(self, devices):
        self._devices = devices or []
        self.dev_cmb.configure(values=[f"{n}  ({a})" for n, a in self._devices])
        if self._devices:
            self.dev_cmb.current(0)

    def selected_address(self):
        i = self.dev_cmb.current()
        return self._devices[i][1] if 0 <= i < len(self._devices) else None

    def selected_name(self):
        i = self.dev_cmb.current()
        return self._devices[i][0] if 0 <= i < len(self._devices) else None

    def set_dials(self, parsed, names=None):
        chosen = self.selected_dial()
        for r in self.tree.get_children():
            self.tree.delete(r)
        if not parsed:
            self.cap_lbl.configure(text="")
            return
        for i, v in enumerate(parsed["ids"]):
            on = v == parsed["active"]
            row = self.tree.insert("", "end", tags=("active",) if on else (),
                                   values=(i + 1, names[i] if names else v, v,
                                           "표시 중" if on else ""))
            if v == chosen:
                self.tree.selection_set(row)
        self.cap_lbl.configure(text=f"설치된 페이스 {parsed['count']}개")

    def selected_dial(self):
        sel = self.tree.selection()
        if not sel:
            return None
        return int(self.tree.item(sel[0], "values")[2])

    def set_file(self, path):
        self.file_lbl.configure(text=os.path.basename(path) if path else "선택된 파일 없음")

    def set_preview(self, face_image, caption=None):
        """466×466 페이스 이미지를 워치 외형에 얹어 보여준다. None 이면 빈 화면."""
        img = watch.mount(face_image, RIGHT_W - 2, PANEL_H, GLASS, theme.PREVIEW_BG)
        self._preview_photo = ImageTk.PhotoImage(img)
        self.preview.configure(image=self._preview_photo)
        if caption is not None:
            self.prev_cap.configure(text=caption)

    def set_screen(self, mode, has_aod):
        """켜진 화면/AOD 전환 버튼의 선택 상태."""
        for m, b in self._seg.items():
            on = m == mode
            b.configure(bg=theme.ACCENT if on else theme.SURFACE_HI,
                        fg="white" if on else theme.MUTED,
                        activebackground=theme.ACCENT if on else theme.SURFACE_HOVER,
                        state="normal" if m == "main" or has_aod else "disabled")

    def visible(self):
        return self.root.state() != "iconic"

    def ask_open_file(self):
        return filedialog.askopenfilename(
            title="워치페이스 .bin 선택",
            filetypes=[("워치페이스", "*.bin"), ("모든 파일", "*.*")])

    def confirm_replace(self, old, new, note=""):
        return dialog.ask(self.root, "덮어쓰기", "이 페이스를 바꿀까요?",
                          (dialog.Card("지워질 페이스", old[0], old[1], muted=True),
                           dialog.Card("새 페이스", new[0], new[1])),
                          note, ok="덮어쓰기")

    def confirm_delete(self, face, note=""):
        return dialog.ask(self.root, "삭제", "이 페이스를 워치에서 지울까요?",
                          (dialog.Card("지워질 페이스", *face),), note, ok="삭제", danger=True)

    def warn(self, title, msg):
        dialog.notify(self.root, title, msg)

    def log(self, msg, kind=None):
        self.log_txt.configure(state="normal")
        self.log_txt.insert("end", msg + "\n", (kind,) if kind else ())
        self.log_txt.see("end")
        self.log_txt.configure(state="disabled")

    def set_status(self, text):
        self.status.configure(text=text)

    def set_busy(self, busy):
        state = "disabled" if busy else "normal"
        for b in self._ttk_btns:
            b.configure(state=state)
        if busy:
            self.btn_append.configure(state="disabled", bg=theme.ACCENT_OFF)
        else:
            self.btn_append.configure(state="normal", bg=theme.ACCENT)
