"""Интерактивный селектор области экрана для capture_mode='region'.

Этот модуль предоставляет полноэкранный интерфейс для выбора прямоугольной области
на экране. Показывает затемнённый скриншот всего виртуального экрана (поддерживает
несколько мониторов), и при перетаскивании мышью показывает оригинальные пиксели
внутри выбранного прямоугольника.

Особенности:
- Поддержка нескольких мониторов (виртуальный экран)
- Затемнение фона для лучшей видимости выбранной области
- Зелёный перекрестие (crosshair) для точного позиционирования
- Подсказка на каждом мониторе
- Закрытие по ESC для отмены

Примечания по реализации:
- Использует tkinter (stdlib) для полноэкранного окна поверх всех окон
- Показывает затемнённый скриншот всего виртуального экрана
- При перетаскивании ЛКМ показывает оригинальные (не затемнённые) пиксели внутри прямоугольника
- При отпускании мыши возвращает (Rect, cropped_image_bgr)
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple

import numpy as np

from common.models import Rect
from modules.screenshot.dxcam_utils import create_dxcam_bgr, dxcam_frame_to_bgr


def _get_virtual_screen_bounds() -> tuple[int, int, int, int]:
    """Возвращает границы виртуального экрана (x, y, width, height) с поддержкой нескольких мониторов.
    
    Виртуальный экран - это объединение всех мониторов в одну координатную систему.
    Используется для корректной работы с несколькими мониторами.
    
    Returns:
        Кортеж (x, y, width, height) границ виртуального экрана в пикселях.
        При ошибке возвращает границы основного монитора.
    """
    try:
        import win32api  # type: ignore
        import win32con  # type: ignore

        x = win32api.GetSystemMetrics(win32con.SM_XVIRTUALSCREEN)
        y = win32api.GetSystemMetrics(win32con.SM_YVIRTUALSCREEN)
        w = win32api.GetSystemMetrics(win32con.SM_CXVIRTUALSCREEN)
        h = win32api.GetSystemMetrics(win32con.SM_CYVIRTUALSCREEN)
        return int(x), int(y), int(w), int(h)
    except Exception:
        # Fallback: primary screen only
        import tkinter as tk

        root = tk.Tk()
        root.withdraw()
        w = root.winfo_screenwidth()
        h = root.winfo_screenheight()
        root.destroy()
        return 0, 0, int(w), int(h)


def _get_monitor_rects() -> list[tuple[int, int, int, int]]:
    """Возвращает список прямоугольников мониторов в координатах виртуального экрана.
    
    Returns:
        Список кортежей [(left, top, right, bottom), ...] для каждого монитора.
        При ошибке возвращает список с одним элементом - границами виртуального экрана.
    """
    try:
        import win32api  # type: ignore

        rects: list[tuple[int, int, int, int]] = []
        for hmon, _, _ in win32api.EnumDisplayMonitors():
            info = win32api.GetMonitorInfo(hmon)
            # "Monitor" is the full monitor rect (work area is "Work")
            l, t, r, b = info["Monitor"]
            rects.append((int(l), int(t), int(r), int(b)))
        # Fallback to at least virtual screen bounds
        if rects:
            return rects
    except Exception:
        pass

    x, y, w, h = _get_virtual_screen_bounds()
    return [(x, y, x + w, y + h)]


def _release_cursor_lock() -> None:
    """Снять Win32-захват и ограничение курсора перед выбором региона."""
    try:
        import ctypes

        user32 = ctypes.windll.user32
        user32.ReleaseCapture()
        user32.ClipCursor(None)
    except Exception:
        pass


def _activate_selector_window(root) -> None:
    """Поднять Tk-окно выбора региона и попытаться передать ему фокус."""
    try:
        import ctypes

        hwnd = root.winfo_id()
        user32 = ctypes.windll.user32
        hwnd_topmost = -1
        sw_show = 5
        swp_nosize = 0x0001
        swp_nomove = 0x0002
        swp_showwindow = 0x0040

        root.deiconify()
        root.lift()
        root.attributes("-topmost", True)
        root.focus_force()
        user32.ShowWindow(hwnd, sw_show)
        user32.SetWindowPos(
            hwnd,
            hwnd_topmost,
            0,
            0,
            0,
            0,
            swp_nomove | swp_nosize | swp_showwindow,
        )
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
        user32.SetActiveWindow(hwnd)
        user32.SetFocus(hwnd)
    except Exception:
        pass


def _grab_screen_bgr() -> tuple[np.ndarray, Rect]:
    """Захватывает весь виртуальный экран как BGR numpy array.
    
    Пытается использовать dxcam для надёжного захвата GPU-поверхностей,
    при неудаче использует Pillow ImageGrab.
    
    Returns:
        Кортеж (image_bgr, Rect(x,y,w,h)), где Rect в координатах экрана.
        image_bgr - изображение в формате BGR (numpy array)
    
    Raises:
        RuntimeError: Если захват экрана не удался всеми методами
    """
    x, y, w, h = _get_virtual_screen_bounds()

    # Prefer dxcam (already used in the project) for reliability with GPU surfaces.
    try:
        import dxcam  # type: ignore

        # Monkey-patch dxcam __del__ to avoid AttributeError on is_capturing cleanup.
        try:
            if hasattr(dxcam, "DXCamera"):
                dxcam.DXCamera.__del__ = lambda self: None  # type: ignore[attr-defined]
        except Exception:
            pass

        cam = None
        try:
            cam, output_color = create_dxcam_bgr(
                dxcam, region=(x, y, x + w, y + h), output_idx=0
            )
            setattr(cam, "is_capturing", False)
            frame = cam.grab()
            if frame is not None:
                img = dxcam_frame_to_bgr(frame, output_color)
                return img, Rect(x=x, y=y, width=w, height=h)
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
    except Exception:
        pass

    # Fallback: Pillow ImageGrab
    try:
        from PIL import ImageGrab  # type: ignore

        img = ImageGrab.grab(bbox=(x, y, x + w, y + h), all_screens=True)
        arr = np.array(img)  # RGB
        bgr = arr[..., ::-1].copy()
        return bgr, Rect(x=x, y=y, width=w, height=h)
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"Failed to capture screen for region selection: {exc}") from exc


@dataclass
class RegionSelectionResult:
    """Результат выбора области на экране.
    
    Attributes:
        rect: Прямоугольник выбранной области в абсолютных координатах экрана
        image_bgr: Обрезанное изображение выбранной области в формате BGR
    """
    rect: Rect
    image_bgr: np.ndarray


class RegionSelector:
    """Интерактивный селектор области на экране.
    
    Показывает полноэкранный интерфейс для выбора прямоугольной области.
    Пользователь может перетащить мышью область, которую нужно захватить.
    """
    
    def __init__(self, dim_factor: float = 0.55):
        """Инициализирует селектор области.
        
        Args:
            dim_factor: Коэффициент затемнения фона (0.0-1.0).
                       Меньшие значения = более тёмный фон (по умолчанию 0.55).
                       0.0 = полностью чёрный, 1.0 = без затемнения
        """
        # 0..1: меньшее значение = более тёмный фон
        self.dim_factor = float(dim_factor)

    def select(self) -> Optional[RegionSelectionResult]:
        """Показывает интерактивный селектор и возвращает результат выбора или None при отмене.
        
        Процесс:
        1. Захватывает скриншот всего виртуального экрана
        2. Показывает полноэкранное окно с затемнённым скриншотом
        3. При перетаскивании мышью показывает оригинальные пиксели в выбранной области
        4. При отпускании мыши возвращает выбранную область
        5. При нажатии ESC возвращает None (отмена)
        
        Returns:
            RegionSelectionResult с выбранной областью и обрезанным изображением,
            или None, если выбор был отменён (ESC) или область слишком мала (< 2x2 пикселя)
        
        Примечание:
            Окно закрывается автоматически после выбора или отмены.
            Минимальный размер выбранной области: 2x2 пикселя.
        """
        import tkinter as tk
        from PIL import Image, ImageEnhance, ImageTk

        screen_bgr, screen_rect = _grab_screen_bgr()
        _release_cursor_lock()
        h, w = screen_bgr.shape[:2]
        monitors = _get_monitor_rects()

        # Prepare PIL images
        screen_rgb = screen_bgr[..., ::-1]  # BGR -> RGB (view)
        pil_orig = Image.fromarray(screen_rgb)
        pil_dim = ImageEnhance.Brightness(pil_orig).enhance(self.dim_factor)

        # Mutable state
        state = {
            "start": None,  # (x,y) in window coords
            "end": None,  # (x,y)
            "cursor": None,  # (x,y) current mouse position
            "cancelled": False,
            "done": False,
            "photo": None,
            "after_id": None,
        }
        pending_after_ids: set[str] = set()

        root = tk.Tk()
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        # Fullscreen over virtual screen
        root.geometry(f"{w}x{h}+{screen_rect.x}+{screen_rect.y}")
        _release_cursor_lock()

        canvas = tk.Canvas(
            root,
            width=w,
            height=h,
            highlightthickness=0,
            bd=0,
            cursor="crosshair",
        )
        canvas.pack(fill="both", expand=True)

        # Font used for hint text (PIL). Must be available without external deps.
        from PIL import ImageFont, ImageDraw

        def _load_hint_font(size: int = 24):
            try:
                return ImageFont.truetype("segoeui.ttf", size=size)
            except Exception:
                try:
                    return ImageFont.truetype("arial.ttf", size=size)
                except Exception:
                    return ImageFont.load_default()

        def _render():
            state["after_id"] = None
            s = state["start"]
            e = state["end"]
            c = state["cursor"]
            # Start from dimmed image and draw hint on it (so it only appears on dimmed area).
            img = pil_dim.copy()
            draw = ImageDraw.Draw(img)
            help_text = "Drag to select, Esc to cancel"
            font = _load_hint_font(24)

            # Draw centered on each monitor (in image coords)
            for (ml, mt, mr, mb) in monitors:
                cx = int((ml + mr) / 2 - screen_rect.x)
                cy = int((mt + mb) / 2 - screen_rect.y)
                bbox = draw.textbbox((0, 0), help_text, font=font)
                tw = bbox[2] - bbox[0]
                th = bbox[3] - bbox[1]
                x0 = int(cx - tw / 2)
                y0 = int(cy - th / 2)
                draw.text((x0, y0), help_text, fill=(255, 255, 255), font=font)

            # If selection exists, paste original crop on top -> it "cuts out" hint inside selection.
            if s and e:
                sx0, sy0 = s
                sx1, sy1 = e
                left = max(0, min(sx0, sx1))
                top = max(0, min(sy0, sy1))
                right = min(w, max(sx0, sx1))
                bottom = min(h, max(sy0, sy1))
                if right - left >= 1 and bottom - top >= 1:
                    crop = pil_orig.crop((left, top, right, bottom))
                    img.paste(crop, (left, top))
            state["photo"] = ImageTk.PhotoImage(img)
            canvas.delete("all")
            canvas.create_image(0, 0, image=state["photo"], anchor="nw")
            # Crosshair (visual cursor)
            if c:
                cx, cy = c
                canvas.create_line(0, cy, w, cy, fill="#00FF00", width=1)
                canvas.create_line(cx, 0, cx, h, fill="#00FF00", width=1)
            if s and e:
                x0, y0 = s
                x1, y1 = e
                canvas.create_rectangle(x0, y0, x1, y1, outline="#00FF00", width=1)
            canvas.update_idletasks()

        def _schedule_after(delay_ms: int, callback):
            holder: dict[str, str] = {}

            def wrapped() -> None:
                after_id = holder.get("id")
                if after_id is not None:
                    pending_after_ids.discard(after_id)
                if not state["done"]:
                    callback()

            after_id = root.after(delay_ms, wrapped)
            holder["id"] = after_id
            pending_after_ids.add(after_id)
            return after_id

        def _cancel_pending_after() -> None:
            for after_id in list(pending_after_ids):
                try:
                    root.after_cancel(after_id)
                except Exception:
                    pass
                pending_after_ids.discard(after_id)
            state["after_id"] = None

        def _destroy_root() -> None:
            _cancel_pending_after()
            try:
                root.destroy()
            except Exception:
                pass

        def _schedule_render():
            if state["after_id"] is not None:
                return
            state["after_id"] = _schedule_after(16, _render)  # ~60fps max

        def _cancel_selection() -> None:
            if state["done"]:
                return
            state["cancelled"] = True
            state["done"] = True
            _destroy_root()

        def on_key(event):
            if event.keysym == "Escape":
                _cancel_selection()

        def on_down(event):
            state["start"] = (int(event.x), int(event.y))
            state["end"] = (int(event.x), int(event.y))
            state["cursor"] = (int(event.x), int(event.y))
            _schedule_render()

        def on_move(event):
            state["cursor"] = (int(event.x), int(event.y))
            if state["start"] is None:
                _schedule_render()
                return
            state["end"] = (int(event.x), int(event.y))
            _schedule_render()

        def on_up(event):
            if state["start"] is None:
                state["cancelled"] = True
                state["done"] = True
                _destroy_root()
                return
            state["end"] = (int(event.x), int(event.y))
            state["done"] = True
            _destroy_root()

        root.bind("<Escape>", on_key)

        canvas.bind("<Motion>", on_move)
        canvas.bind("<ButtonPress-1>", on_down)
        canvas.bind("<B1-Motion>", on_move)
        canvas.bind("<ButtonRelease-1>", on_up)

        # Initial render
        state["photo"] = ImageTk.PhotoImage(pil_dim)
        canvas.create_image(0, 0, image=state["photo"], anchor="nw")
        _render()
        _activate_selector_window(root)
        _release_cursor_lock()

        try:
            root.mainloop()
        finally:
            _cancel_pending_after()

        if state["cancelled"]:
            return None
        if not state["start"] or not state["end"]:
            return None

        x0, y0 = state["start"]
        x1, y1 = state["end"]
        left = max(0, min(x0, x1))
        top = max(0, min(y0, y1))
        right = min(w, max(x0, x1))
        bottom = min(h, max(y0, y1))
        if right - left < 2 or bottom - top < 2:
            return None

        # Crop from original BGR screen image and convert to absolute screen coords
        crop_bgr = screen_bgr[top:bottom, left:right].copy()
        rect = Rect(
            x=screen_rect.x + left,
            y=screen_rect.y + top,
            width=right - left,
            height=bottom - top,
        )
        return RegionSelectionResult(rect=rect, image_bgr=crop_bgr)


