"""Прозрачное Win32 overlay-окно с собственным message loop.

Окно создаётся в отдельном UI-потоке, чтобы ``GetMessageW`` не блокировал pipeline.
Кадры передаются этому потоку через пользовательское сообщение ``WM_UPDATE``.
Все временные GDI-объекты создаются только на время ``UpdateLayeredWindow`` и
гарантированно освобождаются в ``finally``.
"""

from __future__ import annotations

import ctypes
import threading
import traceback
from ctypes import wintypes
from typing import Callable

import cv2
import numpy as np
import win32con
import win32gui

from common.interfaces import OutputModule
from common.models import Rect
from core.logger import get_logger


class BITMAPINFOHEADER(ctypes.Structure):
    """ctypes-представление Win32 BITMAPINFOHEADER."""

    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    """Заголовок и резерв цветовой таблицы DIB."""

    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", ctypes.c_uint32 * 3)]


class POINT(ctypes.Structure):
    """Win32 POINT."""

    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class SIZE(ctypes.Structure):
    """Win32 SIZE."""

    _fields_ = [("cx", wintypes.LONG), ("cy", wintypes.LONG)]


class BLENDFUNCTION(ctypes.Structure):
    """Параметры альфа-смешивания для UpdateLayeredWindow."""

    _fields_ = [
        ("BlendOp", ctypes.c_byte),
        ("BlendFlags", ctypes.c_byte),
        ("SourceConstantAlpha", ctypes.c_byte),
        ("AlphaFormat", ctypes.c_byte),
    ]


def _as_bgra(image: np.ndarray) -> np.ndarray:
    """Преобразовать BGR/BGRA изображение в непрерывный BGRA-массив."""
    if image.ndim != 3 or image.shape[2] not in (3, 4):
        raise ValueError("Overlay image must be BGR or BGRA")
    if image.shape[2] == 4:
        return np.ascontiguousarray(image)
    alpha = np.full((*image.shape[:2], 1), 255, dtype=np.uint8)
    return np.ascontiguousarray(np.concatenate([image, alpha], axis=2))


def _create_dib(width: int, height: int, bgra: np.ndarray, screen_dc: int) -> int:
    """Создать top-down DIBSection и скопировать в него BGRA-пиксели.

    Отрицательная ``biHeight`` задаёт привычный порядок строк сверху вниз и
    избавляет от дополнительного переворота numpy-массива.
    """
    info = BITMAPINFO()
    info.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    info.bmiHeader.biWidth = width
    info.bmiHeader.biHeight = -height
    info.bmiHeader.biPlanes = 1
    info.bmiHeader.biBitCount = 32
    info.bmiHeader.biCompression = win32con.BI_RGB
    bits = ctypes.c_void_p()
    bitmap = ctypes.windll.gdi32.CreateDIBSection(
        screen_dc,
        ctypes.byref(info),
        win32con.DIB_RGB_COLORS,
        ctypes.byref(bits),
        None,
        0,
    )
    if not bitmap:
        raise ctypes.WinError()
    try:
        ctypes.memmove(bits, bgra.ctypes.data, bgra.nbytes)
        return bitmap
    except Exception:
        win32gui.DeleteObject(bitmap)
        raise


class OverlayWindow(OutputModule):
    """Безрамное layered-окно поверх исходного приложения.

    Состояние кадра защищено ``_state_lock``, а создание UI-потока — отдельным
    ``_thread_lock``. Такое разделение не удерживает state lock во время ожидания
    Win32 message loop и предотвращает гонку двух одновременных ``show``.
    """

    WM_UPDATE = win32con.WM_USER + 1

    def __init__(self) -> None:
        """Зарегистрировать уникальный класс окна и подготовить состояние."""
        self.hinst = win32gui.GetModuleHandle(None)
        # Уникальное имя важно после reload: WNDPROC привязан к экземпляру Python.
        self.class_name = f"OverlayWindowClass_{id(self)}"
        self.hwnd: int | None = None
        self._thread: threading.Thread | None = None
        self._hwnd_ready = threading.Event()
        self._thread_lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._latest_frame: np.ndarray | None = None
        self._latest_rect: Rect | None = None
        self._mode = "idle"
        self.cancel_requested = False
        self._cancel_callback: Callable[[], None] | None = None
        self._close_timer: threading.Timer | None = None
        self._register_class()

    def _register_class(self) -> None:
        """Зарегистрировать Win32 WNDCLASS с обработчиками экземпляра."""
        window_class = win32gui.WNDCLASS()
        window_class.style = win32con.CS_HREDRAW | win32con.CS_VREDRAW
        window_class.lpfnWndProc = {
            win32con.WM_DESTROY: self._on_destroy,
            win32con.WM_KEYDOWN: self._on_keydown,
            win32con.WM_LBUTTONDOWN: self._on_click,
            win32con.WM_KILLFOCUS: self._on_killfocus,
            win32con.WM_SETCURSOR: self._on_setcursor,
            self.WM_UPDATE: self._on_update,
        }
        window_class.hInstance = self.hinst
        window_class.hCursor = 0
        window_class.hbrBackground = win32con.COLOR_WINDOW
        window_class.lpszClassName = self.class_name
        win32gui.RegisterClass(window_class)

    def set_cancel_callback(self, callback: Callable[[], None] | None) -> None:
        """Задать callback для передачи Escape в CancellationToken runtime."""
        with self._state_lock:
            self._cancel_callback = callback

    def _on_destroy(self, hwnd, msg, wparam, lparam):
        """Остановить message loop текущего UI-потока."""
        win32gui.PostQuitMessage(0)
        return 0

    def _on_keydown(self, hwnd, msg, wparam, lparam):
        """Отменить loading по Escape либо закрыть готовый результат."""
        if self._mode == "loading" and wparam == win32con.VK_ESCAPE:
            with self._state_lock:
                self.cancel_requested = True
                callback = self._cancel_callback
            if callback is not None:
                try:
                    callback()
                except Exception:
                    get_logger().error("overlay", "Cancellation callback failed")
            win32gui.DestroyWindow(hwnd)
            return 0
        if self._mode != "loading" and wparam in (
            win32con.VK_ESCAPE,
            win32con.VK_SPACE,
            win32con.VK_RETURN,
        ):
            win32gui.DestroyWindow(hwnd)
            return 0
        return win32gui.DefWindowProc(hwnd, msg, wparam, lparam)

    def _on_click(self, hwnd, msg, wparam, lparam):
        """Закрыть результат или короткое сообщение кликом мыши."""
        if self._mode in ("result", "message"):
            win32gui.DestroyWindow(hwnd)
            return 0
        return win32gui.DefWindowProc(hwnd, msg, wparam, lparam)

    def _on_killfocus(self, hwnd, msg, wparam, lparam):
        """Убрать готовый результат при переключении пользователя на другое окно."""
        if self._mode == "result":
            win32gui.DestroyWindow(hwnd)
            return 0
        return win32gui.DefWindowProc(hwnd, msg, wparam, lparam)

    def _on_setcursor(self, hwnd, msg, wparam, lparam):
        """Скрыть системный курсор над overlay-окном."""
        ctypes.windll.user32.SetCursor(0)
        return 1

    def _on_update(self, hwnd, msg, wparam, lparam):
        """Применить последний кадр в потоке, которому принадлежит HWND."""
        try:
            with self._state_lock:
                frame = self._latest_frame
                rect = self._latest_rect
            if frame is not None and rect is not None:
                self._apply_frame(hwnd, frame, rect)
        except Exception:
            get_logger().error("overlay", "Update failed:\n" + traceback.format_exc())
        return 0

    def _ui_thread(self) -> None:
        """Создать окно и обслуживать его Win32 message loop."""
        try:
            hwnd = win32gui.CreateWindowEx(
                win32con.WS_EX_LAYERED | win32con.WS_EX_TOPMOST | win32con.WS_EX_TOOLWINDOW,
                self.class_name,
                "",
                win32con.WS_POPUP,
                0,
                0,
                0,
                0,
                0,
                0,
                self.hinst,
                None,
            )
            with self._state_lock:
                self.hwnd = hwnd
            self._hwnd_ready.set()
            message = wintypes.MSG()
            user32 = ctypes.windll.user32
            while user32.GetMessageW(ctypes.byref(message), 0, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(message))
                user32.DispatchMessageW(ctypes.byref(message))
        except Exception:
            get_logger().error("overlay", "UI thread failed:\n" + traceback.format_exc())
        finally:
            # Event выставляется и при ошибке, чтобы _ensure_thread не ждал 2 секунды.
            with self._state_lock:
                self.hwnd = None
            self._hwnd_ready.set()
            with self._thread_lock:
                self._thread = None

    def _ensure_thread(self) -> None:
        """Запустить UI-поток при необходимости и дождаться создания HWND."""
        with self._thread_lock:
            if self.hwnd and win32gui.IsWindow(self.hwnd):
                return
            if self._thread is None or not self._thread.is_alive():
                self._hwnd_ready.clear()
                self._thread = threading.Thread(
                    target=self._ui_thread, name="ocr-overlay-window", daemon=True
                )
                self._thread.start()
        if not self._hwnd_ready.wait(timeout=2.0) or not self.hwnd:
            raise RuntimeError("Overlay window did not initialize")

    def _set_frame(self, frame: np.ndarray, rect: Rect, mode: str) -> None:
        """Атомарно сохранить кадр и отправить WM_UPDATE UI-потоку."""
        self._cancel_auto_close()
        with self._state_lock:
            self._latest_frame = np.ascontiguousarray(frame)
            self._latest_rect = rect
            self._mode = mode
            self.cancel_requested = False
        self._ensure_thread()
        hwnd = self.hwnd
        if hwnd and win32gui.IsWindow(hwnd):
            win32gui.PostMessage(hwnd, self.WM_UPDATE, 0, 0)

    def show(self, image, window_rect: Rect | None) -> None:
        """Показать итоговое BGR/BGRA изображение поверх исходного окна."""
        if image is None:
            return
        rect = window_rect or Rect(0, 0, image.shape[1], image.shape[0])
        self._set_frame(_as_bgra(image), rect, "result")

    def show_loading(self, window_rect: Rect | None) -> None:
        """Показать полупрозрачный индикатор с поддержкой отмены по Escape."""
        if window_rect is None:
            return
        frame = self._message_frame("wait... in progress", window_rect, 160)
        self._set_frame(frame, window_rect, "loading")

    def show_message(
        self, text: str, window_rect: Rect | None, *, auto_close_s: float = 0.0
    ) -> None:
        """Показать короткое сообщение и при необходимости закрыть его по таймеру."""
        if window_rect is None:
            return
        self._set_frame(
            self._message_frame(text, window_rect, 160), window_rect, "message"
        )
        self._schedule_auto_close(auto_close_s)

    @staticmethod
    def _message_frame(text: str, rect: Rect, alpha_value: int) -> np.ndarray:
        """Создать BGRA-кадр с центрированным служебным текстом."""
        image = np.zeros((rect.height, rect.width, 3), dtype=np.uint8)
        (text_width, text_height), _ = cv2.getTextSize(
            text, cv2.FONT_HERSHEY_SIMPLEX, 0.9, 2
        )
        x = max(10, (rect.width - text_width) // 2)
        y = max(text_height + 10, (rect.height + text_height) // 2)
        cv2.putText(
            image,
            text,
            (x, y),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.9,
            (255, 255, 255),
            2,
            lineType=cv2.LINE_AA,
        )
        alpha = np.full((rect.height, rect.width, 1), alpha_value, dtype=np.uint8)
        return np.ascontiguousarray(np.concatenate([image, alpha], axis=2))

    def _apply_frame(self, hwnd: int, bgra: np.ndarray, rect: Rect) -> None:
        """Обновить layered window и освободить все временные GDI-ресурсы."""
        height, width = bgra.shape[:2]
        screen_dc = None
        memory_dc = None
        bitmap = None
        old_bitmap = None
        try:
            screen_dc = win32gui.GetDC(0)
            if not screen_dc:
                raise RuntimeError("GetDC failed")
            memory_dc = win32gui.CreateCompatibleDC(screen_dc)
            if not memory_dc:
                raise RuntimeError("CreateCompatibleDC failed")
            bitmap = _create_dib(width, height, bgra, screen_dc)
            old_bitmap = win32gui.SelectObject(memory_dc, bitmap)

            blend = BLENDFUNCTION(win32con.AC_SRC_OVER, 0, 255, win32con.AC_SRC_ALPHA)
            result = ctypes.windll.user32.UpdateLayeredWindow(
                hwnd,
                screen_dc,
                ctypes.byref(POINT(rect.x, rect.y)),
                ctypes.byref(SIZE(width, height)),
                memory_dc,
                ctypes.byref(POINT(0, 0)),
                0,
                ctypes.byref(blend),
                win32con.ULW_ALPHA,
            )
            if not result:
                raise ctypes.WinError()
            win32gui.SetWindowPos(
                hwnd,
                win32con.HWND_TOPMOST,
                rect.x,
                rect.y,
                width,
                height,
                win32con.SWP_SHOWWINDOW,
            )
        finally:
            # Bitmap нельзя удалять, пока он выбран в memory DC.
            if memory_dc and old_bitmap:
                try:
                    win32gui.SelectObject(memory_dc, old_bitmap)
                except Exception:
                    pass
            if bitmap:
                try:
                    win32gui.DeleteObject(bitmap)
                except Exception:
                    pass
            if memory_dc:
                try:
                    win32gui.DeleteDC(memory_dc)
                except Exception:
                    pass
            if screen_dc:
                try:
                    win32gui.ReleaseDC(0, screen_dc)
                except Exception:
                    pass

    def close(self, *, wait_s: float = 1.0, reset: bool = True) -> None:
        """Закрыть HWND и ограниченно дождаться завершения UI-потока."""
        self._cancel_auto_close()
        with self._state_lock:
            hwnd = self.hwnd
            thread = self._thread
            if reset:
                self._latest_frame = None
                self._latest_rect = None
                self._mode = "idle"
                self.cancel_requested = False
        if hwnd and win32gui.IsWindow(hwnd):
            try:
                win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
            except Exception:
                pass
        if thread and thread is not threading.current_thread():
            thread.join(timeout=max(0.0, float(wait_s)))

    def _cancel_auto_close(self) -> None:
        """Отменить ранее установленный таймер закрытия сообщения."""
        timer = self._close_timer
        self._close_timer = None
        if timer is not None:
            timer.cancel()

    def _schedule_auto_close(self, delay_s: float) -> None:
        """Закрыть служебное сообщение через указанное число секунд."""
        self._cancel_auto_close()
        if delay_s <= 0:
            self.close(wait_s=0.0, reset=False)
            return
        self._close_timer = threading.Timer(
            delay_s, lambda: self.close(wait_s=0.0, reset=False)
        )
        self._close_timer.daemon = True
        self._close_timer.start()


