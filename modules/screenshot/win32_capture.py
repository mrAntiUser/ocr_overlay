"""Захват клиентской области окна через Win32 GDI BitBlt."""

from __future__ import annotations

import numpy as np
import win32con
import win32gui
import win32ui

from common.interfaces import ScreenshotModule
from common.models import Rect, Screenshot


class Win32Screenshot(ScreenshotModule):
    """Простой GDI backend без дополнительных fallback-методов."""

    def capture(self, window_handle: int) -> Screenshot:
        """Захватить клиентскую область окна и гарантированно освободить GDI."""
        if not win32gui.IsWindow(window_handle):
            raise RuntimeError(f"Invalid window handle: {window_handle}")

        left, top = win32gui.ClientToScreen(window_handle, (0, 0))
        right, bottom = win32gui.ClientToScreen(
            window_handle, win32gui.GetClientRect(window_handle)[2:]
        )
        width, height = right - left, bottom - top
        if width <= 0 or height <= 0:
            raise RuntimeError("Window client area is empty")

        hwnd_dc = None
        src_dc = None
        mem_dc = None
        bitmap = None
        old_bitmap = None
        try:
            hwnd_dc = win32gui.GetWindowDC(window_handle)
            if not hwnd_dc:
                raise RuntimeError("GetWindowDC failed")
            src_dc = win32ui.CreateDCFromHandle(hwnd_dc)
            mem_dc = src_dc.CreateCompatibleDC()
            bitmap = win32ui.CreateBitmap()
            bitmap.CreateCompatibleBitmap(src_dc, width, height)
            old_bitmap = mem_dc.SelectObject(bitmap)
            mem_dc.BitBlt(
                (0, 0), (width, height), src_dc, (0, 0), win32con.SRCCOPY
            )
            bits = bitmap.GetBitmapBits(True)
            image = np.frombuffer(bits, dtype=np.uint8).reshape(height, width, 4)
            # После выхода bitmap удаляется, поэтому нельзя возвращать view его памяти.
            image = image[..., :3].copy()
            return Screenshot(
                image, width, height, 1.0, Rect(left, top, width, height)
            )
        finally:
            # Сначала восстанавливаем старый объект, затем удаляем bitmap и DC.
            if mem_dc is not None and old_bitmap is not None:
                try:
                    mem_dc.SelectObject(old_bitmap)
                except Exception:
                    pass
            if bitmap is not None:
                try:
                    win32gui.DeleteObject(bitmap.GetHandle())
                except Exception:
                    pass
            if mem_dc is not None:
                try:
                    mem_dc.DeleteDC()
                except Exception:
                    pass
            if src_dc is not None:
                try:
                    src_dc.DeleteDC()
                except Exception:
                    pass
            if hwnd_dc is not None:
                try:
                    win32gui.ReleaseDC(window_handle, hwnd_dc)
                except Exception:
                    pass
