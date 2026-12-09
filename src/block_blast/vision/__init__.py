"""Computer vision capture, calibration, and recognition for Block Blast."""

from block_blast.vision.calibration import (
    CalibrationProfile,
    NormalizedRect,
    Rect,
)
from block_blast.vision.capture import (
    WindowInfo,
    capture_region,
    capture_window,
    enable_dpi_awareness,
    exclude_window_from_capture,
    find_window,
    get_window_rect,
    list_candidate_windows,
)
from block_blast.vision.detector import (
    BoardDetectionResult,
    SlotDetectionResult,
    VisionDetectionResult,
    VisionDetector,
    auto_detect_layout,
)

__all__ = [
    "BoardDetectionResult",
    "CalibrationProfile",
    "NormalizedRect",
    "Rect",
    "SlotDetectionResult",
    "VisionDetectionResult",
    "VisionDetector",
    "WindowInfo",
    "auto_detect_layout",
    "capture_region",
    "capture_window",
    "enable_dpi_awareness",
    "exclude_window_from_capture",
    "find_window",
    "get_window_rect",
    "list_candidate_windows",
]
