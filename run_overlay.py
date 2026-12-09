"""Launch the Phase 2 PyQt6 Overlay & OpenCV Assistant for 3uTools on Windows."""

from __future__ import annotations

import sys
from pathlib import Path

_SRC_DIR = str(Path(__file__).resolve().parent / "src")
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from block_blast.app.main_window import run_app  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(run_app())
