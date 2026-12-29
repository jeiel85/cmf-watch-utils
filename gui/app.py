"""조립·실행 — Model/View/Controller 를 연결하고 창을 띄운다.

첫 화면을 빨리 띄우기 위해, 무거운 모듈(bleak/winrt 를 끌어오는 controller/model)은
top-level 에서 import 하지 않는다. 창을 먼저 그린 뒤 mainloop 안에서 지연 로드한다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import tkinter as tk  # noqa: E402

from gui import theme  # noqa: E402  (sv-ttk 는 가벼움)


def _selftest(root, scan=True):
    """빌드 검증용: 모든 의존성(sv-ttk·PIL·fwkit·bleak/winrt)이 실제로 로드되는지 확인.

    결과를 %TEMP%\\cmf_selftest.txt 에 적고 종료 코드로도 알린다(windowed exe 는 콘솔이
    없어 print 가 안 보이므로). GUI 구성 + 워치페이스 디코더 + BLE 스택(짧은 스캔)까지 점검.
    scan=False(--no-scan)면 BLE 스택은 로드만 하고 워치를 검색하지 않는다.
    """
    import tempfile
    from gui.view import View
    from gui.controller import Controller
    marker = Path(tempfile.gettempdir()) / "cmf_selftest.txt"
    try:
        root.withdraw()
        import fwkit.wfdl  # noqa: F401  (미리보기 디코더 번들 확인)
        from PIL import Image  # noqa: F401
        from gui import model
        if not scan:
            async def _load_only(*_):
                model.cw.BleakScanner(lambda device, adv: None)
                return []
            model.scan = _load_only
        view = View(root)
        Controller(view)
        root.update()
        root.destroy()
        # BLE 스택(bleak+winrt)은 실제 앱과 동일하게 '워커 스레드'에서 검증한다.
        # (메인 GUI 스레드는 STA 라 WinRT 비동기 콜백이 동작하지 않는다)
        import asyncio
        import threading
        err = {}

        def _bg():
            try:
                asyncio.run(model.scan(1.5))
            except Exception as ex:  # noqa: BLE001
                err["e"] = ex

        t = threading.Thread(target=_bg, daemon=True)
        t.start()
        t.join(25)
        if err.get("e"):
            raise err["e"]
        marker.write_text("OK", encoding="utf-8")
        print("selftest OK")
        return 0
    except Exception as e:  # noqa: BLE001
        try:
            marker.write_text("FAIL: " + repr(e), encoding="utf-8")
        except Exception:
            pass
        print("selftest FAIL:", e)
        return 1


def main(argv=None):
    argv = sys.argv if argv is None else argv

    root = tk.Tk()
    theme.apply(root)

    if "--selftest" in argv:
        sys.exit(_selftest(root, scan="--no-scan" not in argv))

    from gui.view import View
    view = View(root)
    view.center()
    view.set_status("초기화 중…")

    # 창을 먼저 그린 뒤(사용자가 바로 보이게) 무거운 BLE 모듈을 로드하고 연결한다.
    def _boot():
        from gui.controller import Controller
        view._ctrl = Controller(view)  # 참조 보관(GC 방지)

    root.after(30, _boot)
    root.mainloop()


if __name__ == "__main__":
    main()
