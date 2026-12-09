"""Convenience CLI wrapper so Phase 1 can run directly from the project root."""

from __future__ import annotations

import sys
from pathlib import Path

_SRC_DIR = str(Path(__file__).resolve().parent / "src")
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from block_blast.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
