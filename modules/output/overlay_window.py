"""Модуль вывода через прозрачное наложение (overlay window).

Этот модуль создаёт безрамное прозрачное окно поверх других окон для отображения
переведённого текста. Окно закрывается по ESC, Space, Enter или клику мыши.

Особенности:
- Прозрачное наложение поверх других окон
- Безрамное окно (borderless)
- Закрытие по ESC/Space/Enter/клику
- Поддержка индикатора загрузки
- Поддержка отмены обработки (ESC во время загрузки)
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import threading
import time

import cv2
import numpy as np
import win32con
import win32gui
import traceback

from common.interfaces import OutputModule
from common.models import Rect
from core.logger import get_logger


def _bgra_from_bgr(img: np.ndarray) -> np.ndarray:
    """Конвертирует изображение BGR в BGRA, добавляя альфа-канал.
    
    Args:
        img: Изображение в формате BGR (3 канала) или BGRA (4 канала)
    
    Returns:
        Изображение в формате BGRA (4 канала).
        Если входное изображение уже BGRA, возвращается без изменений.
        Если BGR, добавляется альфа-канал со значением 255 (полная непрозрачность).
    """
    if img.shape[2] == 3:
        alpha = np.full((img.shape[0], img.shape[1], 1), 255, dtype=np.uint8)
        return np.concatenate([img, alpha], axis=2)
    return img


class BITMAPINFOHEADER(ctypes.Structure):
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
    _fields_ = [
        ("bmiHeader", BITMAPINFOHEADER),
        ("bmiColors", ctypes.c_uint32 * 3),
    ]


class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class SIZE(ctypes.Structure):
    _fields_ = [("cx", wintypes.LONG), ("cy", wintypes.LONG)]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [
        ("BlendOp", ctypes.c_byte),
        ("BlendFlags", ctypes.c_byte),
        ("SourceConstantAlpha", ctypes.c_byte),
        ("AlphaFormat", ctypes.c_byte),
    ]


def _bitmap_from_buffer(width: int, height: int, bgra: np.ndarray, hdc_screen):
    """Создаёт DIBSection (32bpp, top-down) и возвращает дескриптор HBITMAP.
    
    DIBSection (Device Independent Bitmap Section) - это растровое изображение,
    которое может быть использовано для прозрачного наложения через UpdateLayeredWindow.
    
    Args:
        width: Ширина изображения в пикселях
        height: Высота изображения в пикселях
        bgra: Изображение в формате BGRA (numpy array)
        hdc_screen: Дескриптор контекста устройства экрана (HDC)
    
    Returns:
        Дескриптор растрового изображения (HBITMAP)
    
    Raises:
        RuntimeError: Если создание DIBSection не удалось
    """
    bmi = BITMAPINFO()
    bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.bmiHeader.biWidth = width
    bmi.bmiHeader.biHeight = -height  # top-down
    bmi.bmiHeader.biPlanes = 1
    bmi.bmiHeader.biBitCount = 32
    bmi.bmiHeader.biCompression = win32con.BI_RGB
    bmi.bmiHeader.biSizeImage = 0
    bmi.bmiHeader.biXPelsPerMeter = 0
    bmi.bmiHeader.biYPelsPerMeter = 0
    bmi.bmiHeader.biClrUsed = 0
    bmi.bmiHeader.biClrImportant = 0

    ppv_bits = ctypes.c_void_p()
    hbitmap = ctypes.windll.gdi32.CreateDIBSection(
        hdc_screen,
        ctypes.byref(bmi),
        win32con.DIB_RGB_COLORS,
        ctypes.byref(ppv_bits),
        None,
        0,
    )
    if not hbitmap:
        raise RuntimeError("Failed to create DIBSection")

    # Copy image data into the DIB
    ctypes.memmove(ppv_bits, bgra.ctypes.data, bgra.nbytes)
    return hbitmap


class OverlayWindow(OutputModule):
    """Модуль вывода через прозрачное наложение поверх других окон.
    
    Создаёт безрамное прозрачное окно Windows (layered window) для отображения
    переведённого текста поверх исходного окна. Окно работает в отдельном потоке
    для обработки сообщений Windows.
    
    Особенности:
    - Прозрачное наложение с поддержкой альфа-канала
    - Окно поверх всех других окон (topmost)
    - Закрытие по ESC/Space/Enter/клику мыши
    - Индикатор загрузки во время обработки
    - Поддержка отмены обработки (ESC во время загрузки)
    """
    
    # Пользовательское сообщение Windows для обновления окна
    WM_UPDATE = win32con.WM_USER + 1

    def __init__(self):
        """Инициализирует модуль прозрачного наложения.
        
        Регистрирует класс окна Windows и готовит структуры для создания окна.
        Окно создаётся в отдельном потоке при первом вызове show() или show_loading().
        """
        self.hinst = win32gui.GetModuleHandle(None)
        # Важно: WNDCLASS.lpfnWndProc здесь привязан к *экземпляру* (bound methods).
        # Поэтому нельзя переиспользовать одно и то же имя класса для разных экземпляров:
        # Windows будет использовать wndproc первого зарегистрированного класса, и новые
        # экземпляры не смогут получать WM_UPDATE корректно (после reload это выглядит
        # как "оверлей пропал и больше не появляется").
        self.class_name = f"OverlayWindowClass_{id(self)}"
        self._register_class()
        self.hwnd = None
        self._hwnd_ready = threading.Event()
        self._latest_frame = None
        self._latest_rect = None
        self._thread = None
        self._mode = "idle"  # "loading" or "result"
        self.cancel_requested = False
        self._close_timer: threading.Timer | None = None

    def _register_class(self):
        """Регистрирует класс окна Windows для прозрачного наложения.
        
        Создаёт класс окна с обработчиками сообщений для закрытия по ESC/клику
        и обновления содержимого окна.
        
        Примечание:
            Если класс уже зарегистрирован, ошибка игнорируется.
        """
        wndclass = win32gui.WNDCLASS()
        wndclass.style = win32con.CS_HREDRAW | win32con.CS_VREDRAW
        wndclass.lpfnWndProc = {
            win32con.WM_DESTROY: self._on_destroy,
            win32con.WM_KEYDOWN: self._on_keydown,
            self.WM_UPDATE: self._on_update,
            win32con.WM_LBUTTONDOWN: self._on_click,
            win32con.WM_KILLFOCUS: self._on_killfocus,
        }
        wndclass.hInstance = self.hinst
        wndclass.hCursor = win32gui.LoadCursor(0, win32con.IDC_ARROW)
        wndclass.hbrBackground = win32con.COLOR_WINDOW
        wndclass.lpszClassName = self.class_name
        try:
            win32gui.RegisterClass(wndclass)
        except win32gui.error:
            pass

    def _on_destroy(self, hwnd, msg, wparam, lparam):
        """Обработчик сообщения WM_DESTROY - закрытие окна.
        
        Отправляет сообщение о выходе из цикла сообщений и очищает состояние.
        """
        win32gui.PostQuitMessage(0)
        self.hwnd = None
        self._thread = None
        # Сбрасываем кадр, чтобы при будущих show() не было шансов "всплыть" старому содержимому.
        self._latest_frame = None
        self._latest_rect = None
        return 0

    def close(self, *, wait_s: float = 1.0, reset: bool = True) -> None:
        """Закрывает overlay-окно и (по возможности) останавливает UI-поток.

        Используется при reload конфигурации: нужно гарантированно убрать старый кадр/размер.
        Best-effort: не должен бросать исключений.
        """
        self._cancel_auto_close()
        if reset:
            self._latest_frame = None
            self._latest_rect = None
            self._mode = "idle"
            self.cancel_requested = False

        hwnd = self.hwnd
        th = self._thread
        try:
            if hwnd and win32gui.IsWindow(hwnd):
                try:
                    win32gui.ShowWindow(hwnd, win32con.SW_HIDE)
                except Exception:
                    pass
                try:
                    win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
                except Exception:
                    pass
                # Подождём, чтобы окно реально закрылось (иначе может "висеть" старый кадр).
                try:
                    deadline = time.time() + max(0.0, float(wait_s))
                    while time.time() < deadline:
                        if not win32gui.IsWindow(hwnd):
                            break
                        time.sleep(0.02)
                except Exception:
                    pass
        except Exception:
            pass

        # Пробуем дождаться завершения UI-потока (он daemon, но это помогает на reload).
        try:
            if th and th.is_alive():
                th.join(timeout=max(0.0, float(wait_s)))
        except Exception:
            pass

        # Best-effort: освобождаем зарегистрированный класс окна.
        try:
            win32gui.UnregisterClass(self.class_name, self.hinst)
        except Exception:
            pass

    def _on_keydown(self, hwnd, msg, wparam, lparam):
        """Обработчик нажатия клавиши.
        
        В режиме "loading": ESC отменяет обработку и закрывает окно.
        В режиме "result": ESC/Space/Enter закрывает окно.
        """
        if self._mode == "loading":
            if wparam == win32con.VK_ESCAPE:
                self.cancel_requested = True
                win32gui.DestroyWindow(hwnd)
                return 0
        elif self._mode == "message":
            if wparam in (win32con.VK_ESCAPE, win32con.VK_SPACE, win32con.VK_RETURN):
                win32gui.DestroyWindow(hwnd)
                return 0
        else:  # result
            if wparam in (win32con.VK_ESCAPE, win32con.VK_SPACE, win32con.VK_RETURN):
                win32gui.DestroyWindow(hwnd)
                return 0
        return win32gui.DefWindowProc(hwnd, msg, wparam, lparam)

    def _on_click(self, hwnd, msg, wparam, lparam):
        """Обработчик клика мыши.
        
        В режиме "result": клик закрывает окно.
        """
        if self._mode == "result":
            win32gui.DestroyWindow(hwnd)
            return 0
        return win32gui.DefWindowProc(hwnd, msg, wparam, lparam)

    def _on_killfocus(self, hwnd, msg, wparam, lparam):
        """Обработчик потери фокуса окном.
        
        В режиме "result": потеря фокуса закрывает окно.
        """
        if self._mode == "result":
            win32gui.DestroyWindow(hwnd)
            return 0
        return win32gui.DefWindowProc(hwnd, msg, wparam, lparam)

    def _on_update(self, hwnd, msg, wparam, lparam):
        """Обработчик пользовательского сообщения WM_UPDATE - обновление содержимого окна.
        
        Применяет новое изображение к окну через UpdateLayeredWindow.
        """
        try:
            if self._latest_frame is None or self._latest_rect is None:
                return 0
            self._apply_frame(hwnd, self._latest_frame, self._latest_rect)
        except Exception:
            get_logger().error("overlay", "Update failed:\n" + traceback.format_exc())
        return 0

    def _ui_thread(self):
        """Поток обработки сообщений Windows для окна.
        
        Создаёт окно и запускает цикл обработки сообщений Windows.
        Окно создаётся как layered window (прозрачное наложение) поверх всех окон.
        
        Примечание:
            Этот метод выполняется в отдельном потоке для изоляции UI от основного потока.
        """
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
            self.hwnd = hwnd
            self._hwnd_ready.set()
            msg = wintypes.MSG()
            user32 = ctypes.windll.user32
            while user32.GetMessageW(ctypes.byref(msg), 0, 0, 0) != 0:
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        except Exception:
            get_logger().error("overlay", "UI thread failed:\n" + traceback.format_exc())

    def show(self, image, window_rect: Rect | None):
        """Отображает изображение в прозрачном окне поверх других окон.
        
        Args:
            image: Изображение для отображения (numpy array BGR)
            window_rect: Прямоугольник окна для позиционирования overlay.
                        Если None, используется размер изображения с позицией (0, 0)
        
        Примечание:
            Изображение конвертируется в BGRA для поддержки прозрачности.
            Окно позиционируется согласно window_rect и отображается поверх всех окон.
            Окно можно закрыть по ESC/Space/Enter/клику мыши.
        """
        if image is None:
            return
        if window_rect is None:
            window_rect = Rect(0, 0, image.shape[1], image.shape[0])

        bgra = _bgra_from_bgr(image)
        self._latest_frame = bgra
        self._latest_rect = window_rect
        self._mode = "result"
        self.cancel_requested = False
        self._cancel_auto_close()
        self._ensure_thread()
        if self.hwnd:
            win32gui.PostMessage(self.hwnd, self.WM_UPDATE, 0, 0)

    def show_message(self, text: str, window_rect: Rect | None, *, auto_close_s: float = 0.0):
        """Показывает короткое сообщение в оверлее и (опционально) автоматически закрывает окно."""
        if window_rect is None:
            return
        w, h = window_rect.width, window_rect.height
        overlay = np.zeros((h, w, 3), dtype=np.uint8)
        # Centered text
        msg = text or ""
        (tw, th), baseline = cv2.getTextSize(msg, cv2.FONT_HERSHEY_SIMPLEX, 1.0, 2)
        x = max(10, (w - tw) // 2)
        y = max(10 + th, (h + th) // 2)
        cv2.putText(
            overlay,
            msg,
            (x, y),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.0,
            (255, 255, 255),
            2,
            lineType=cv2.LINE_AA,
        )
        alpha = np.full((h, w, 1), 160, dtype=np.uint8)
        bgra = np.concatenate([overlay, alpha], axis=2)
        try:
            self._latest_frame = bgra
            self._latest_rect = window_rect
            self._mode = "message"
            self.cancel_requested = False
            self._ensure_thread()
            if self.hwnd:
                win32gui.PostMessage(self.hwnd, self.WM_UPDATE, 0, 0)
            self._schedule_auto_close(auto_close_s)
        except Exception as exc:  # noqa: BLE001
            get_logger().err("overlay", f"show_message failed: {exc}")

    def _apply_frame(self, hwnd: int, bgra: np.ndarray, window_rect: Rect):
        """Применяет изображение к прозрачному окну через UpdateLayeredWindow.
        
        Создаёт DIBSection из изображения и обновляет содержимое layered window.
        Окно позиционируется согласно window_rect и показывается поверх всех окон.
        
        Args:
            hwnd: Дескриптор окна (HWND)
            bgra: Изображение в формате BGRA (numpy array)
            window_rect: Прямоугольник для позиционирования окна
        
        Raises:
            ctypes.WinError: Если UpdateLayeredWindow не удался
        """
        h, w = bgra.shape[:2]

        hdc_screen = win32gui.GetDC(0)
        mem_dc = win32gui.CreateCompatibleDC(hdc_screen)

        hbitmap = _bitmap_from_buffer(w, h, bgra, hdc_screen)
        win32gui.SelectObject(mem_dc, hbitmap)

        blend = BLENDFUNCTION()
        blend.BlendOp = win32con.AC_SRC_OVER
        blend.BlendFlags = 0
        blend.SourceConstantAlpha = 255
        blend.AlphaFormat = win32con.AC_SRC_ALPHA

        pt_dst = POINT(window_rect.x, window_rect.y)
        sz = SIZE(w, h)
        pt_src = POINT(0, 0)
        res = ctypes.windll.user32.UpdateLayeredWindow(
            hwnd,
            hdc_screen,
            ctypes.byref(pt_dst),
            ctypes.byref(sz),
            mem_dc,
            ctypes.byref(pt_src),
            0,
            ctypes.byref(blend),
            win32con.ULW_ALPHA,
        )
        if res == 0:
            raise ctypes.WinError()

        win32gui.ShowWindow(hwnd, win32con.SW_SHOW)
        try:
            win32gui.SetWindowPos(
                hwnd,
                win32con.HWND_TOPMOST,
                window_rect.x,
                window_rect.y,
                window_rect.width,
                window_rect.height,
                win32con.SWP_SHOWWINDOW,
            )
        except Exception:
            pass

        win32gui.DeleteObject(hbitmap)
        win32gui.DeleteDC(mem_dc)
        win32gui.ReleaseDC(0, hdc_screen)

    def show_loading(self, window_rect: Rect | None):
        """Показывает индикатор загрузки в прозрачном окне.
        
        Создаёт полупрозрачное окно с текстом "wait... in progress" для информирования
        пользователя о процессе обработки. В этом режиме можно отменить обработку по ESC.
        
        Args:
            window_rect: Прямоугольник окна для позиционирования индикатора.
                        Если None, индикатор не показывается.
        
        Примечание:
            Индикатор имеет полупрозрачный фон (альфа = 160) для видимости фона.
            В режиме "loading" ESC устанавливает флаг cancel_requested для отмены обработки.
        """
        if window_rect is None:
            return
        w, h = window_rect.width, window_rect.height
        overlay = np.zeros((h, w, 3), dtype=np.uint8)
        cv2.putText(
            overlay,
            "wait... in progress",
            (max(10, w // 2 - 120), h // 2),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.9,
            (255, 255, 255),
            2,
            lineType=cv2.LINE_AA,
        )
        alpha = np.full((h, w, 1), 160, dtype=np.uint8)
        bgra = np.concatenate([overlay, alpha], axis=2)
        try:
            self._latest_frame = bgra
            self._latest_rect = window_rect
            self._mode = "loading"
            self.cancel_requested = False
            self._cancel_auto_close()
            self._ensure_thread()
            if self.hwnd:
                win32gui.PostMessage(self.hwnd, self.WM_UPDATE, 0, 0)
        except Exception as exc:  # noqa: BLE001
            get_logger().err("overlay", f"show_loading failed: {exc}")

    def _cancel_auto_close(self):
        t = self._close_timer
        self._close_timer = None
        if t is not None:
            try:
                t.cancel()
            except Exception:
                pass

    def _schedule_auto_close(self, auto_close_s: float):
        self._cancel_auto_close()
        try:
            sec = float(auto_close_s)
        except Exception:
            sec = 0.0
        if sec <= 0:
            if self.hwnd and win32gui.IsWindow(self.hwnd):
                try:
                    win32gui.PostMessage(self.hwnd, win32con.WM_CLOSE, 0, 0)
                except Exception:
                    pass
            return

        def _close():
            try:
                if self.hwnd and win32gui.IsWindow(self.hwnd):
                    win32gui.PostMessage(self.hwnd, win32con.WM_CLOSE, 0, 0)
            except Exception:
                pass

        self._close_timer = threading.Timer(sec, _close)
        self._close_timer.daemon = True
        self._close_timer.start()

    def _ensure_thread(self):
        """Убеждается, что поток UI запущен и окно создано.
        
        Проверяет, существует ли окно. Если нет, создаёт новый поток UI и ждёт
        создания окна (до 2 секунд).
        
        Примечание:
            Используется перед отправкой сообщений окну, чтобы гарантировать,
            что окно существует и готово к обновлению.
        """
        if self.hwnd and win32gui.IsWindow(self.hwnd):
            return
        if self._thread is None or not self._thread.is_alive():
            self._hwnd_ready.clear()
            self._thread = threading.Thread(target=self._ui_thread, daemon=True)
            self._thread.start()
            self._hwnd_ready.wait(timeout=2.0)

