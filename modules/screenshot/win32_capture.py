"""Win32 screenshot implementation."""
import numpy as np
import win32con
import win32gui
import win32ui

from common.interfaces import ScreenshotModule
from common.models import Rect, Screenshot


class Win32Screenshot(ScreenshotModule):
    """Capture client area of a window via BitBlt."""

    def capture(self, window_handle: int) -> Screenshot:
        if not win32gui.IsWindow(window_handle):
            raise RuntimeError(f"Invalid window handle: {window_handle}")

        # Client rect gives drawable area without borders.
        left_top = win32gui.ClientToScreen(window_handle, (0, 0))
        right_bottom = win32gui.ClientToScreen(
            window_handle, win32gui.GetClientRect(window_handle)[2:]
        )
        left, top = left_top
        right, bottom = right_bottom
        width = right - left
        height = bottom - top

        hwnd_dc = win32gui.GetWindowDC(window_handle)
        src_dc = win32ui.CreateDCFromHandle(hwnd_dc)
        mem_dc = src_dc.CreateCompatibleDC()
        bitmap = win32ui.CreateBitmap()
        bitmap.CreateCompatibleBitmap(src_dc, width, height)
        mem_dc.SelectObject(bitmap)

        mem_dc.BitBlt((0, 0), (width, height), src_dc, (0, 0), win32con.SRCCOPY)
        buf = bitmap.GetBitmapBits(True)
        image = np.frombuffer(buf, dtype=np.uint8)
        image.shape = (height, width, 4)  # BGRA
        image = image[..., :3]  # drop alpha

        win32gui.DeleteObject(bitmap.GetHandle())
        mem_dc.DeleteDC()
        src_dc.DeleteDC()
        win32gui.ReleaseDC(window_handle, hwnd_dc)

        rect = Rect(x=left, y=top, width=width, height=height)
        return Screenshot(
            image=image,
            width=width,
            height=height,
            scale=1.0,
            window_rect=rect,
        )



