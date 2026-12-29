"""앱 모양에 맞춘 확인·안내 창(윈도우 기본 메시지 창 대신)."""
import tkinter as tk
from dataclasses import dataclass

from PIL import Image, ImageTk

from . import theme, watch

THUMB = 112


@dataclass
class Card:
    label: str
    name: str
    image: Image.Image | None = None
    muted: bool = False


def _button(parent, text, bg, hover, command):
    b = tk.Button(parent, text=text, command=command, relief="flat", bd=0, bg=bg, fg="white",
                  activebackground=hover, activeforeground="white", cursor="hand2",
                  font=("Segoe UI", 10, "bold"), padx=20, pady=7,
                  highlightthickness=2, highlightbackground=theme.SURFACE,
                  highlightcolor="#FFFFFF")
    b.bind("<Enter>", lambda _e: b.configure(bg=hover))
    b.bind("<Leave>", lambda _e: b.configure(bg=bg))
    return b


class _Dialog:
    def __init__(self, root, title, message, cards, note, ok, cancel, danger):
        self.result = False
        self._photos = []
        self.win = win = tk.Toplevel(root, bg=theme.SURFACE)
        win.withdraw()
        win.title(title)
        win.resizable(False, False)
        win.transient(root)

        box = tk.Frame(win, bg=theme.SURFACE, padx=28, pady=22)
        box.pack(fill="both", expand=True)
        tk.Label(box, text=message, bg=theme.SURFACE, fg=theme.TEXT, justify="left",
                 wraplength=360, font=("Segoe UI", 13, "bold")).pack(anchor="w")
        if cards:
            self._cards(box, cards)
        if note:
            tk.Label(box, text=note, bg=theme.SURFACE, fg=theme.WARNING, justify="left",
                     wraplength=360, font=("Segoe UI", 9)).pack(anchor="w", pady=(14, 0))

        row = tk.Frame(box, bg=theme.SURFACE)
        row.pack(fill="x", pady=(22, 0))
        colors = (theme.DANGER_BG, theme.DANGER_HOVER) if danger else (
            theme.ACCENT, theme.ACCENT_HOVER)
        ok_btn = _button(row, ok, *colors, self._accept)
        ok_btn.pack(side="right")
        focus = ok_btn
        if cancel:
            no_btn = _button(row, cancel, theme.SURFACE_HI, theme.SURFACE_HOVER, win.destroy)
            no_btn.pack(side="right", padx=(0, 8))
            focus = no_btn if danger else ok_btn

        win.bind("<Escape>", lambda _e: win.destroy())
        win.bind("<Return>", lambda _e: win.focus_get().invoke()
                 if isinstance(win.focus_get(), tk.Button) else None)
        theme.dark_titlebar(win)
        x = root.winfo_rootx() + (root.winfo_width() - win.winfo_reqwidth()) // 2
        y = root.winfo_rooty() + (root.winfo_height() - win.winfo_reqheight()) // 2
        win.geometry(f"+{x}+{y}")
        win.deiconify()
        focus.focus_set()

    def _cards(self, box, cards):
        row = tk.Frame(box, bg=theme.SURFACE)
        row.pack(pady=(18, 0))
        for i, card in enumerate(cards):
            if i:
                tk.Label(row, text="→", bg=theme.SURFACE, fg=theme.MUTED,
                         font=("Segoe UI", 18)).pack(side="left", anchor="n", padx=14,
                                                             pady=(THUMB // 2 - 20, 0))
            col = tk.Frame(row, bg=theme.SURFACE)
            col.pack(side="left")
            photo = ImageTk.PhotoImage(watch.disc(card.image, THUMB, theme.SURFACE), master=box)
            self._photos.append(photo)
            tk.Label(col, image=photo, bg=theme.SURFACE).pack()
            tk.Label(col, text=card.label, bg=theme.SURFACE, fg=theme.MUTED,
                     font=("Segoe UI", 9)).pack(pady=(8, 0))
            tk.Label(col, text=card.name, bg=theme.SURFACE,
                     fg=theme.MUTED if card.muted else theme.TEXT, wraplength=150,
                     font=("Segoe UI", 10, "bold")).pack()

    def _accept(self):
        self.result = True
        self.win.destroy()


def ask(root, title, message, cards=(), note="", ok="확인", cancel="취소", danger=False):
    d = _Dialog(root, title, message, cards, note, ok, cancel, danger)
    d.win.grab_set()
    root.wait_window(d.win)
    return d.result


def notify(root, title, message):
    ask(root, title, message, cancel=None)
