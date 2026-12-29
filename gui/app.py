"""조립·실행 — Model/View/Controller 를 연결하고 창을 띄운다."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import tkinter as tk  # noqa: E402

from gui import theme  # noqa: E402
from gui.view import View  # noqa: E402
from gui.controller import Controller  # noqa: E402


def main(argv=None):
    argv = sys.argv if argv is None else argv
    selftest = "--selftest" in argv

    root = tk.Tk()
    theme.apply(root)
    if selftest:
        root.withdraw()  # 창을 띄우지 않고 구성만 검증

    view = View(root)
    Controller(view)

    if selftest:
        root.update()
        root.destroy()
        print("selftest OK: GUI(MVC) 구성 성공")
        return
    root.mainloop()


if __name__ == "__main__":
    main()
