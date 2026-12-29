"""디자인 토큰과 테마 적용 — getdesign.md 의 구현체.

토큰을 바꾸면 getdesign.md 도 함께 갱신한다.
"""
import tkinter.font as tkfont
from tkinter import ttk

# --- 색 토큰 (getdesign.md 2절) ---
ACCENT = "#FF6A3D"
ACCENT_HOVER = "#FF8257"
ACCENT_DIM = "#C9502B"
ACCENT_OFF = "#4A3A33"   # 비활성 상태의 주요 버튼
SUCCESS = "#46D18A"
DANGER = "#FF6B6B"
WARNING = "#F2B84B"
MUTED = "#9AA0A6"
LOG_BG = "#15161A"
LOG_FG = "#E6E6E6"
PREVIEW_BG = "#0E0F12"

# --- 간격 스케일 (4의 배수) ---
PAD_S, PAD_M, PAD_L = 4, 8, 12


def apply(root):
    """테마를 적용한다. sv-ttk 가 있으면 다크(Fluent), 없으면 기본 ttk 로 폴백.

    반환값: sv-ttk 사용 여부(bool).
    """
    have = False
    try:
        import sv_ttk
        sv_ttk.set_theme("dark")
        have = True
    except Exception:
        pass

    try:
        for fn in ("TkDefaultFont", "TkTextFont", "TkMenuFont"):
            tkfont.nametofont(fn).configure(family="Segoe UI", size=10)
    except Exception:
        pass

    style = ttk.Style()
    for name, opts in (
        ("Title.TLabel", {"font": ("Segoe UI", 14, "bold")}),
        ("Section.TLabelframe.Label", {"font": ("Segoe UI", 11, "bold")}),
        ("Muted.TLabel", {"foreground": MUTED}),
        ("Accent.Horizontal.TProgressbar", {"background": ACCENT}),
    ):
        try:
            style.configure(name, **opts)
        except Exception:
            pass
    return have
