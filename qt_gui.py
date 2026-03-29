from __future__ import annotations

import os
import sys

from qt_app.app import run_app


def main() -> int:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    return run_app(base_dir)


if __name__ == "__main__":
    sys.exit(main())

