"""Модуль захвата скриншотов через Win32 API (GDI BitBlt).

Этот модуль использует Win32 API для захвата клиентской области окна (без рамок).
Использует GDI BitBlt для копирования содержимого окна в буфер.

Преимущества:
- Простой и надёжный метод для большинства окон
- Захватывает только клиентскую область (без рамок окна)
- Не требует дополнительных зависимостей

Недостатки:
- Может не работать с GPU-рендерингом (Electron, Chromium, Firefox)
- Может не захватывать некоторые типы окон
"""
import numpy as np
import win32con
import win32gui
import win32ui

from common.interfaces import ScreenshotModule
from common.models import Rect, Screenshot


class Win32Screenshot(ScreenshotModule):
    """Модуль захвата скриншотов через Win32 API (GDI BitBlt).
    
    Захватывает клиентскую область окна (без рамок) используя GDI BitBlt.
    Клиентская область - это область окна без заголовка и рамок.
    """

    def capture(self, window_handle: int) -> Screenshot:
        """Захватывает клиентскую область указанного окна через GDI BitBlt.
        
        Args:
            window_handle: Дескриптор окна (HWND) для захвата
        
        Returns:
            Объект Screenshot с захваченным изображением клиентской области
        
        Raises:
            RuntimeError: Если window_handle невалиден или захват не удался
        
        Примечание:
            Захватывается только клиентская область окна (без рамок и заголовка).
            Координаты возвращаются в абсолютных координатах экрана.
        """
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



