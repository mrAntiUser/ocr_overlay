"""Композитный модуль захвата скриншотов с несколькими методами fallback.

Этот модуль пытается захватить окно используя несколько методов в порядке приоритета:
1) DXGI desktop duplication через dxcam (обрабатывает окна, отрендеренные на GPU, такие как Electron/Chromium/Firefox)
2) PrintWindow (PW_RENDERFULLCONTENT) для некоторых окон
3) GDI BitBlt как последний вариант

Преимущества:
- Надёжный захват различных типов окон
- Поддержка GPU-рендеринга через dxcam
- Fallback на альтернативные методы при неудаче

Недостатки:
- Требует установки dxcam для метода 1 (опционально)
- Может быть медленнее, чем специализированные методы
"""
from __future__ import annotations

import ctypes
from typing import Optional

import numpy as np
import win32gui
import win32ui

from common.interfaces import ScreenshotModule
from common.models import Rect, Screenshot
PW_RENDERFULLCONTENT = getattr(ctypes.windll.user32, "PW_RENDERFULLCONTENT", 0x00000002)
# win32con may miss this constant in some builds.
try:
    import win32con
    PW_RENDERFULLCONTENT = getattr(win32con, "PW_RENDERFULLCONTENT", PW_RENDERFULLCONTENT)
except Exception:
    pass


def _rect_from_hwnd(hwnd: int) -> Rect:
    left, top, right, bottom = win32gui.GetWindowRect(hwnd)
    return Rect(x=left, y=top, width=right - left, height=bottom - top)


def _capture_dxcam(hwnd: int) -> Optional[Screenshot]:
    try:
        import dxcam  # type: ignore
    except ImportError:
        return None

    # Monkey-patch dxcam __del__ to avoid AttributeError on is_capturing cleanup.
    try:
        if hasattr(dxcam, "DXCamera"):
            dxcam.DXCamera.__del__ = lambda self: None  # type: ignore[attr-defined]
    except Exception:
        pass

    rect = win32gui.GetWindowRect(hwnd)
    left, top, right, bottom = rect
    width, height = right - left, bottom - top
    if width <= 0 or height <= 0:
        return None

    cam = None
    try:
        cam = dxcam.create(region=(left, top, right, bottom), output_idx=0)
        # Workaround dxcam bug: ensure attribute exists to avoid __del__ AttributeError.
        setattr(cam, "is_capturing", False)
        frame = cam.grab()
        if frame is None:
            return None
        # dxcam returns BGRA
        image = np.array(frame)[..., :3]
        return Screenshot(
            image=image,
            width=width,
            height=height,
            scale=1.0,
            window_rect=Rect(left, top, width, height),
        )
    except Exception:
        return None
    finally:
        if cam:
            try:
                setattr(cam, "is_capturing", False)
                cam.stop()
            except Exception:
                pass
            try:
                cam.release()
            except Exception:
                pass


def _capture_printwindow(hwnd: int) -> Optional[Screenshot]:
    left, top, right, bottom = win32gui.GetWindowRect(hwnd)
    width, height = right - left, bottom - top
    if width <= 0 or height <= 0:
        return None

    hwnd_dc = win32gui.GetWindowDC(hwnd)
    src_dc = win32ui.CreateDCFromHandle(hwnd_dc)
    mem_dc = src_dc.CreateCompatibleDC()
    bitmap = win32ui.CreateBitmap()
    bitmap.CreateCompatibleBitmap(src_dc, width, height)
    mem_dc.SelectObject(bitmap)

    res = ctypes.windll.user32.PrintWindow(hwnd, mem_dc.GetSafeHdc(), PW_RENDERFULLCONTENT)
    if res != 1:
        # cleanup
        win32gui.DeleteObject(bitmap.GetHandle())
        mem_dc.DeleteDC()
        src_dc.DeleteDC()
        win32gui.ReleaseDC(hwnd, hwnd_dc)
        return None

    buf = bitmap.GetBitmapBits(True)
    image = np.frombuffer(buf, dtype=np.uint8)
    image.shape = (height, width, 4)  # BGRA
    image = image[..., :3]

    win32gui.DeleteObject(bitmap.GetHandle())
    mem_dc.DeleteDC()
    src_dc.DeleteDC()
    win32gui.ReleaseDC(hwnd, hwnd_dc)

    return Screenshot(
        image=image,
        width=width,
        height=height,
        scale=1.0,
        window_rect=Rect(left, top, width, height),
    )


def _capture_gdi(hwnd: int) -> Optional[Screenshot]:
    # Client rect to avoid borders.
    left_top = win32gui.ClientToScreen(hwnd, (0, 0))
    right_bottom = win32gui.ClientToScreen(hwnd, win32gui.GetClientRect(hwnd)[2:])
    left, top = left_top
    right, bottom = right_bottom
    width = right - left
    height = bottom - top
    if width <= 0 or height <= 0:
        return None

    hwnd_dc = win32gui.GetWindowDC(hwnd)
    src_dc = win32ui.CreateDCFromHandle(hwnd_dc)
    mem_dc = src_dc.CreateCompatibleDC()
    bitmap = win32ui.CreateBitmap()
    bitmap.CreateCompatibleBitmap(src_dc, width, height)
    mem_dc.SelectObject(bitmap)

    mem_dc.BitBlt((0, 0), (width, height), src_dc, (0, 0), win32con.SRCCOPY)
    buf = bitmap.GetBitmapBits(True)
    image = np.frombuffer(buf, dtype=np.uint8)
    image.shape = (height, width, 4)  # BGRA
    image = image[..., :3]

    win32gui.DeleteObject(bitmap.GetHandle())
    mem_dc.DeleteDC()
    src_dc.DeleteDC()
    win32gui.ReleaseDC(hwnd, hwnd_dc)

    rect = Rect(x=left, y=top, width=width, height=height)
    return Screenshot(
        image=image,
        width=width,
        height=height,
        scale=1.0,
        window_rect=rect,
    )


class CompositeScreenshot(ScreenshotModule):
    """Композитный модуль захвата скриншотов с несколькими методами fallback.
    
    Пытается захватить окно используя несколько методов в порядке приоритета:
    1. dxcam (DXGI desktop duplication) - для GPU-рендеринга
    2. PrintWindow - для некоторых окон Windows
    3. GDI BitBlt - последний вариант
    
    Если один метод не работает, автоматически пробует следующий.
    """
    
    def capture(self, window_handle: int) -> Screenshot:
        """Захватывает скриншот указанного окна, используя несколько методов fallback.
        
        Args:
            window_handle: Дескриптор окна (HWND) для захвата
        
        Returns:
            Объект Screenshot с захваченным изображением
        
        Raises:
            RuntimeError: Если все методы захвата не удались или window_handle невалиден
        """
        if not win32gui.IsWindow(window_handle):
            raise RuntimeError(f"Invalid window handle: {window_handle}")

        # 1) dxcam
        shot = _capture_dxcam(window_handle)
        if shot:
            return shot

        # 2) PrintWindow
        shot = _capture_printwindow(window_handle)
        if shot:
            return shot

        # 3) GDI
        shot = _capture_gdi(window_handle)
        if shot:
            return shot

        raise RuntimeError("Failed to capture window via dxcam/PrintWindow/GDI")

