"""Windows screen and 3uTools window capture utilities."""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import os
from dataclasses import dataclass

import cv2
import numpy as np
from PIL import ImageGrab
import win32gui
import win32process
import win32ui

from block_blast.vision.calibration import Rect

_DPI_INITIALIZED = False

_DWMWA_EXTENDED_FRAME_BOUNDS = 9
_WDA_EXCLUDEFROMCAPTURE = 0x00000011

_PRIORITY_KEYWORDS = (
    "3utools",
    "airplayer",
    "iphone",
    "ipad",
    "mirror",
    "screen",
    "apple",
    "ios",
)


@dataclass(frozen=True)
class WindowInfo:
    """Metadata for a visible desktop window."""

    hwnd: int
    title: str
    class_name: str
    rect: Rect
    is_priority_match: bool = False

    @property
    def display_label(self) -> str:
        prefix = "[Mirror] " if self.is_priority_match else ""
        return f"{prefix}{self.title} ({self.rect.width}x{self.rect.height})"


def enable_dpi_awareness() -> None:
    """Enable per-monitor DPI awareness so Win32 and ImageGrab coordinates align 1:1."""
    global _DPI_INITIALIZED
    if _DPI_INITIALIZED:
        return
    _DPI_INITIALIZED = True
    try:
        # PROCESS_PER_MONITOR_DPI_AWARE = 2
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def exclude_window_from_capture(hwnd: int) -> bool:
    """Hide a PyQt overlay window from screen-capture APIs (Windows 10 2004+/11)."""
    try:
        res = ctypes.windll.user32.SetWindowDisplayAffinity(
            ctypes.wintypes.HWND(hwnd), _WDA_EXCLUDEFROMCAPTURE
        )
        return bool(res)
    except Exception:
        return False


def get_window_rect(hwnd: int) -> Rect | None:
    """Return physical screen bounding box of `hwnd`, excluding invisible DWM shadow margins."""
    enable_dpi_awareness()
    if not hwnd or not win32gui.IsWindow(hwnd) or not win32gui.IsWindowVisible(hwnd):
        return None
    if win32gui.IsIconic(hwnd):
        return None

    rect_struct = ctypes.wintypes.RECT()
    try:
        hr = ctypes.windll.dwmapi.DwmGetWindowAttribute(
            ctypes.wintypes.HWND(hwnd),
            ctypes.wintypes.DWORD(_DWMWA_EXTENDED_FRAME_BOUNDS),
            ctypes.byref(rect_struct),
            ctypes.sizeof(rect_struct),
        )
        if hr == 0:
            w = rect_struct.right - rect_struct.left
            h = rect_struct.bottom - rect_struct.top
            if w > 0 and h > 0:
                return Rect(rect_struct.left, rect_struct.top, w, h)
    except Exception:
        pass

    try:
        left, top, right, bottom = win32gui.GetWindowRect(hwnd)
        w = right - left
        h = bottom - top
        if w > 0 and h > 0:
            return Rect(left, top, w, h)
    except Exception:
        return None
    return None


def list_candidate_windows(min_size: int = 180) -> list[WindowInfo]:
    """List visible desktop windows, ranking 3uTools / iPhone mirror windows first."""
    enable_dpi_awareness()
    current_pid = os.getpid()
    results: list[WindowInfo] = []

    def _callback(hwnd: int, _: object) -> bool:
        if not win32gui.IsWindowVisible(hwnd) or win32gui.IsIconic(hwnd):
            return True
        try:
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            if pid == current_pid:
                return True
        except Exception:
            pass

        title = win32gui.GetWindowText(hwnd).strip()
        if not title:
            return True

        rect = get_window_rect(hwnd)
        if rect is None or rect.width < min_size or rect.height < min_size:
            return True

        class_name = win32gui.GetClassName(hwnd)
        title_lower = title.lower()
        class_lower = class_name.lower()
        is_match = any(kw in title_lower or kw in class_lower for kw in _PRIORITY_KEYWORDS)

        results.append(
            WindowInfo(
                hwnd=hwnd,
                title=title,
                class_name=class_name,
                rect=rect,
                is_priority_match=is_match,
            )
        )
        return True

    win32gui.EnumWindows(_callback, None)
    results.sort(key=lambda w: (not w.is_priority_match, w.title.lower()))
    return results


def find_window(title_pattern: str = "", hwnd: int | None = None) -> WindowInfo | None:
    """Locate a target window by explicit HWND or substring match."""
    if hwnd is not None:
        rect = get_window_rect(hwnd)
        if rect is not None:
            title = win32gui.GetWindowText(hwnd).strip() or "Selected Window"
            cls_name = win32gui.GetClassName(hwnd)
            return WindowInfo(hwnd=hwnd, title=title, class_name=cls_name, rect=rect)

    windows = list_candidate_windows()
    if title_pattern:
        pat = title_pattern.lower()
        for win in windows:
            if pat in win.title.lower():
                return win

    for win in windows:
        if win.is_priority_match:
            return win
    return None


def capture_region(rect: Rect) -> np.ndarray:
    """Capture a screen `Rect` into an OpenCV BGR uint8 image."""
    enable_dpi_awareness()
    if not rect.is_valid():
        raise ValueError(f"Capture rect must have positive size, got {rect}.")

    img = ImageGrab.grab(
        bbox=(rect.x, rect.y, rect.right, rect.bottom),
        all_screens=True,
    )
    rgb = np.asarray(img.convert("RGB"), dtype=np.uint8)
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)


def _capture_hwnd_printwindow(hwnd: int, rect: Rect) -> np.ndarray:
    """Fallback window capture via Win32 PrintWindow (PW_RENDERFULLCONTENT)."""
    w, h = rect.width, rect.height
    hwnd_dc = win32gui.GetWindowDC(hwnd)
    mfc_dc = win32ui.CreateDCFromHandle(hwnd_dc)
    save_dc = mfc_dc.CreateCompatibleDC()
    bitmap = win32ui.CreateBitmap()
    bitmap.CreateCompatibleBitmap(mfc_dc, w, h)
    save_dc.SelectObject(bitmap)

    try:
        # PW_RENDERFULLCONTENT = 2 supports DWM / Chromium / Qt / layered rendering
        res = ctypes.windll.user32.PrintWindow(hwnd, save_dc.GetSafeHdc(), 2)
        if not res:
            res = ctypes.windll.user32.PrintWindow(hwnd, save_dc.GetSafeHdc(), 0)
        if not res:
            raise OSError("PrintWindow failed to capture target window.")

        raw = bitmap.GetBitmapBits(True)
        bgra = np.frombuffer(raw, dtype=np.uint8).reshape((h, w, 4))
        return cv2.cvtColor(bgra, cv2.COLOR_BGRA2BGR)
    finally:
        win32gui.DeleteObject(bitmap.GetHandle())
        save_dc.DeleteDC()
        mfc_dc.DeleteDC()
        win32gui.ReleaseDC(hwnd, hwnd_dc)


def capture_window(hwnd: int) -> tuple[np.ndarray, Rect]:
    """Capture a specific window's visible screen rectangle."""
    rect = get_window_rect(hwnd)
    if rect is None:
        raise RuntimeError("Target window is minimized, closed, or unavailable.")
    try:
        return capture_region(rect), rect
    except OSError:
        return _capture_hwnd_printwindow(hwnd, rect), rect
