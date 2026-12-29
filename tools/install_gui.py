"""CMF 워치페이스 설치 GUI 런처.

실제 구현은 MVC 로 분리된 gui/ 패키지(model·view·controller·theme·app)에 있다.
디자인 시스템은 getdesign.md, 사용법은 handoff/HANDOFF.md 참고.

실행:      python -m uv run python tools/install_gui.py
자가점검:  python -m uv run python tools/install_gui.py --selftest
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gui.app import main  # noqa: E402

if __name__ == "__main__":
    main()
