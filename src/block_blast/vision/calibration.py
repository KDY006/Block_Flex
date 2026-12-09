"""Screen region models and calibration persistence."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


DEFAULT_CALIBRATION_PATH = Path("calibration.json")


@dataclass(frozen=True)
class Rect:
    """Axis-aligned rectangle in physical screen or image pixel coordinates."""

    x: int
    y: int
    width: int
    height: int

    @property
    def right(self) -> int:
        return self.x + self.width

    @property
    def bottom(self) -> int:
        return self.y + self.height

    def is_valid(self) -> bool:
        return self.width > 0 and self.height > 0

    def clamp(self, max_width: int, max_height: int) -> Rect:
        return self.clamp_within(Rect(0, 0, max_width, max_height))

    def clamp_within(self, bounds: Rect) -> Rect:
        x0 = max(bounds.x, min(self.x, bounds.right - 1))
        y0 = max(bounds.y, min(self.y, bounds.bottom - 1))
        x1 = max(x0 + 1, min(self.right, bounds.right))
        y1 = max(y0 + 1, min(self.bottom, bounds.bottom))
        return Rect(x0, y0, x1 - x0, y1 - y0)

    def to_normalized(self, container: Rect) -> NormalizedRect:
        if not container.is_valid():
            raise ValueError("Container rect must have positive width and height.")
        return NormalizedRect(
            x=(self.x - container.x) / container.width,
            y=(self.y - container.y) / container.height,
            width=self.width / container.width,
            height=self.height / container.height,
        )


@dataclass(frozen=True)
class NormalizedRect:
    """Rectangle normalized relative to a parent window or image bounds."""

    x: float
    y: float
    width: float
    height: float

    def to_rect(self, container: Rect) -> Rect:
        return Rect(
            x=container.x + round(self.x * container.width),
            y=container.y + round(self.y * container.height),
            width=max(1, round(self.width * container.width)),
            height=max(1, round(self.height * container.height)),
        )


@dataclass
class CalibrationProfile:
    """Saved ROI layout and OpenCV classification thresholds for a mirror window."""

    board_norm: NormalizedRect
    tray_norm: NormalizedRect
    window_title_pattern: str = "3uTools"
    tray_cell_ratio: float = 0.50
    board_threshold_lab: float = 22.0
    tray_threshold_lab: float = 24.0
    board_bg_lab: tuple[float, float, float] | None = None
    tray_bg_lab: tuple[float, float, float] | None = None

    def resolve_rects(self, container: Rect) -> tuple[Rect, Rect]:
        """Convert normalized ROIs into pixel rectangles inside `container`."""
        board_rect = self.board_norm.to_rect(container).clamp_within(container)
        tray_rect = self.tray_norm.to_rect(container).clamp_within(container)
        return board_rect, tray_rect

    def to_dict(self) -> dict[str, Any]:
        return {
            "window_title_pattern": self.window_title_pattern,
            "board_norm": asdict(self.board_norm),
            "tray_norm": asdict(self.tray_norm),
            "tray_cell_ratio": self.tray_cell_ratio,
            "board_threshold_lab": self.board_threshold_lab,
            "tray_threshold_lab": self.tray_threshold_lab,
            "board_bg_lab": list(self.board_bg_lab) if self.board_bg_lab is not None else None,
            "tray_bg_lab": list(self.tray_bg_lab) if self.tray_bg_lab is not None else None,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CalibrationProfile:
        b = data["board_norm"]
        t = data["tray_norm"]
        bg_board = data.get("board_bg_lab")
        bg_tray = data.get("tray_bg_lab")
        return cls(
            window_title_pattern=str(data.get("window_title_pattern", "3uTools")),
            board_norm=NormalizedRect(
                x=float(b["x"]),
                y=float(b["y"]),
                width=float(b["width"]),
                height=float(b["height"]),
            ),
            tray_norm=NormalizedRect(
                x=float(t["x"]),
                y=float(t["y"]),
                width=float(t["width"]),
                height=float(t["height"]),
            ),
            tray_cell_ratio=float(data.get("tray_cell_ratio", 0.50)),
            board_threshold_lab=float(data.get("board_threshold_lab", 22.0)),
            tray_threshold_lab=float(data.get("tray_threshold_lab", 24.0)),
            board_bg_lab=(float(bg_board[0]), float(bg_board[1]), float(bg_board[2]))
            if bg_board is not None
            else None,
            tray_bg_lab=(float(bg_tray[0]), float(bg_tray[1]), float(bg_tray[2]))
            if bg_tray is not None
            else None,
        )

    def save(self, path: str | Path = DEFAULT_CALIBRATION_PATH) -> Path:
        target = Path(path)
        target.write_text(
            json.dumps(self.to_dict(), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        return target

    @classmethod
    def load(cls, path: str | Path = DEFAULT_CALIBRATION_PATH) -> CalibrationProfile:
        target = Path(path)
        if not target.is_file():
            raise FileNotFoundError(f"Calibration file not found: {target}")
        data = json.loads(target.read_text(encoding="utf-8"))
        return cls.from_dict(data)
