"""Композитный захват окна через dxcam, PrintWindow и GDI.

Методы вызываются по порядку: сначала DXGI-захват для GPU-приложений, затем
PrintWindow и в последнюю очередь классический BitBlt. Каждый backend возвращает
``None`` при ожидаемой неудаче, чтобы следующий способ мог продолжить работу.
"""

from __future__ import annotations

import ctypes
from typing import Optional

import numpy as np
import win32con
import win32gui
import win32ui

from common.interfaces import ScreenshotModule
from common.models import Rect, Screenshot
from modules.screenshot.dxcam_utils import create_dxcam_bgr, dxcam_frame_to_bgr

PW_RENDERFULLCONTENT = getattr(win32con, "PW_RENDERFULLCONTENT", 0x00000002)


def _capture_dxcam(hwnd: int) -> Optional[Screenshot]:
    """Попытаться захватить полное окно через DXGI desktop duplication."""
    try:
        import dxcam  # type: ignore
    except ImportError:
        return None

    left, top, right, bottom = win32gui.GetWindowRect(hwnd)
    width, height = right - left, bottom - top
    if width <= 0 or height <= 0:
        return None

    camera = None
    try:
        camera, output_color = create_dxcam_bgr(
            dxcam, region=(left, top, right, bottom), output_idx=0
        )
        frame = camera.grab()
        if frame is None:
            return None
        # copy() отделяет массив от внутреннего буфера dxcam до release камеры.
        image = dxcam_frame_to_bgr(frame, output_color)
        return Screenshot(image, width, height, 1.0, Rect(left, top, width, height))
    except Exception:
        return None
    finally:
        if camera is not None:
            # Версии dxcam отличаются набором методов завершения, поэтому оба
            # вызова выполняются независимо и в best-effort режиме.
            for method_name in ("stop", "release"):
                try:
                    method = getattr(camera, method_name, None)
                    if callable(method):
                        method()
                except Exception:
                    pass


def _capture_gdi_resource(
    hwnd: int, *, client_only: bool, print_window: bool
) -> Optional[Screenshot]:
    """Общий GDI-контур для PrintWindow и BitBlt.

    Все созданные DC и bitmap освобождаются в ``finally``. Перед удалением bitmap
    в memory DC обязательно возвращается ранее выбранный GDI-объект: удаление
    объекта, который всё ещё выбран в DC, приводит к утечке дескриптора.
    """
    if client_only:
        left, top = win32gui.ClientToScreen(hwnd, (0, 0))
        right, bottom = win32gui.ClientToScreen(hwnd, win32gui.GetClientRect(hwnd)[2:])
    else:
        left, top, right, bottom = win32gui.GetWindowRect(hwnd)
    width, height = right - left, bottom - top
    if width <= 0 or height <= 0:
        return None

    hwnd_dc = None
    src_dc = None
    mem_dc = None
    bitmap = None
    old_bitmap = None
    try:
        hwnd_dc = win32gui.GetWindowDC(hwnd)
        if not hwnd_dc:
            return None
        src_dc = win32ui.CreateDCFromHandle(hwnd_dc)
        mem_dc = src_dc.CreateCompatibleDC()
        bitmap = win32ui.CreateBitmap()
        bitmap.CreateCompatibleBitmap(src_dc, width, height)
        old_bitmap = mem_dc.SelectObject(bitmap)

        if print_window:
            result = ctypes.windll.user32.PrintWindow(
                hwnd, mem_dc.GetSafeHdc(), PW_RENDERFULLCONTENT
            )
            if result != 1:
                return None
        else:
            mem_dc.BitBlt(
                (0, 0), (width, height), src_dc, (0, 0), win32con.SRCCOPY
            )

        bits = bitmap.GetBitmapBits(True)
        image = np.frombuffer(bits, dtype=np.uint8).reshape(height, width, 4)
        # Bitmap будет удалён в finally, поэтому результат должен владеть памятью.
        image = image[..., :3].copy()
        return Screenshot(image, width, height, 1.0, Rect(left, top, width, height))
    except Exception:
        return None
    finally:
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
                win32gui.ReleaseDC(hwnd, hwnd_dc)
            except Exception:
                pass


def _capture_printwindow(hwnd: int) -> Optional[Screenshot]:
    """Захватить полное окно через PrintWindow."""
    return _capture_gdi_resource(hwnd, client_only=False, print_window=True)


def _capture_gdi(hwnd: int) -> Optional[Screenshot]:
    """Захватить клиентскую область окна через BitBlt."""
    return _capture_gdi_resource(hwnd, client_only=True, print_window=False)


class CompositeScreenshot(ScreenshotModule):
    """Последовательно пробует доступные способы захвата окна."""

    def capture(self, window_handle: int) -> Screenshot:
        """Вернуть первый успешно полученный скриншот."""
        if not win32gui.IsWindow(window_handle):
            raise RuntimeError(f"Invalid window handle: {window_handle}")
        for capture in (_capture_dxcam, _capture_printwindow, _capture_gdi):
            screenshot = capture(window_handle)
            if screenshot is not None:
                return screenshot
        raise RuntimeError("Failed to capture window via dxcam/PrintWindow/GDI")

