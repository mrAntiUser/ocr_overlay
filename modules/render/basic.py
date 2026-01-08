"""Модуль отрисовки текста поверх скриншота.

Этот модуль накладывает переведённый текст поверх исходного скриншота согласно
рассчитанному размещению (TextLayout). Поддерживает несколько методов отрисовки
с fallback для обеспечения совместимости и поддержки различных символов.
"""
import os
from typing import Optional

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from core.logger import get_logger
from common.interfaces import RenderModule
from common.models import Screenshot, TextLayout


class BasicRenderer(RenderModule):
    """Модуль отрисовки текста поверх скриншота с поддержкой нескольких методов.
    
    Особенности:
    - Размытие фона под текстом для улучшения читаемости
    - Автоматический выбор цвета текста (чёрный/белый) на основе яркости фона
    - Поддержка построчного размещения (line_bboxes) для точного позиционирования
    - Несколько методов отрисовки с fallback:
      1. OpenCV FreeType (если доступен) - быстрый, хорошая поддержка символов
      2. PIL (Pillow) - надёжный, отличная поддержка кириллицы и других символов
      3. OpenCV Hershey - последний вариант (может показывать '?' для отсутствующих символов)
    """
    
    def __init__(self, font_path: Optional[str] = None):
        """Инициализирует модуль отрисовки текста.
        
        Args:
            font_path: Путь к файлу шрифта (.ttf/.otf) или None (шрифт по умолчанию)
                      Если указан, пытается использовать OpenCV FreeType для отрисовки.
                      Если FreeType недоступен, использует PIL с указанным шрифтом.
        
        Примечание:
            Приоритет методов отрисовки:
            1. OpenCV FreeType (если доступен и шрифт загружен)
            2. PIL с указанным шрифтом или DejaVuSans
            3. OpenCV Hershey (fallback)
        """
        self.font_path = font_path
        self.ft2 = None
        self._warned_no_freetype = False
        if font_path and hasattr(cv2, "freetype"):
            try:
                self.ft2 = cv2.freetype.createFreeType2()
                self.ft2.loadFontData(fontFileName=font_path, id=0)
            except Exception as exc:  # noqa: BLE001
                get_logger().err("render", f"Failed to init FreeType font '{font_path}': {exc}")
                self.ft2 = None
        elif font_path and not hasattr(cv2, "freetype"):
            # OpenCV built without freetype; we'll rely on PIL instead.
            self.ft2 = None

        # PIL font fallback for Cyrillic if FreeType is unavailable.
        try:
            if font_path and os.path.isfile(font_path):
                self.pil_font_path = font_path
            else:
                # Use bundled DejaVuSans if available.
                self.pil_font_path = "DejaVuSans.ttf"
            # Lazy load in render to allow dynamic sizing.
        except Exception:
            self.pil_font_path = None

    def render(self, screenshot: Screenshot, layouts: list[TextLayout]):
        """Отрисовывает переведённый текст поверх скриншота согласно размещению.
        
        Для каждого TextLayout:
        1. Размывает область под текстом (Gaussian blur) для улучшения читаемости
        2. Вычисляет средний цвет фона и выбирает контрастный цвет текста (чёрный/белый)
        3. Отрисовывает текст в указанной позиции с учётом line_bboxes (если есть)
        
        Args:
            screenshot: Исходный скриншот с изображением
            layouts: Список размещений текста для отрисовки
        
        Returns:
            Изображение (numpy array BGR) с наложенным переведённым текстом
            или None, если screenshot.image равен None
        
        Примечание:
            - Координаты layout.bbox конвертируются из экранных в координаты изображения
            - Если указаны line_bboxes, текст отрисовывается построчно в соответствующих позициях
            - Иначе текст центрируется внутри основного bbox
        """
        if screenshot.image is None:
            return None

        img = screenshot.image.copy()

        for layout in layouts:
            x, y, w, h = (
                layout.bbox.x - screenshot.window_rect.x,
                layout.bbox.y - screenshot.window_rect.y,
                layout.bbox.width,
                layout.bbox.height,
            )
            # Clamp to image bounds
            x = max(0, x)
            y = max(0, y)
            w = max(1, min(w, screenshot.width - x))
            h = max(1, min(h, screenshot.height - y))

            # Blur the region behind the text to improve readability.
            roi = img[y : y + h, x : x + w]
            if roi.size > 0:
                blurred = cv2.GaussianBlur(roi, ksize=(0, 0), sigmaX=5)
                img[y : y + h, x : x + w] = blurred
                avg_color = blurred.mean(axis=(0, 1))  # BGR
            else:
                avg_color = np.array([255, 255, 255])

            # Choose text color with contrast to background (simple threshold).
            luminance = 0.299 * avg_color[2] + 0.587 * avg_color[1] + 0.114 * avg_color[0]
            text_color = (0, 0, 0) if luminance > 128 else (255, 255, 255)

            # Optional: line-accurate placement (each rendered line has its own bbox in screen coords).
            # We still blur the full layout bbox above.
            lines = (layout.text or "").splitlines() or [""]
            line_boxes = None
            if getattr(layout, "line_bboxes", None):
                try:
                    if len(layout.line_bboxes) >= len(lines):
                        line_boxes = layout.line_bboxes[: len(lines)]
                except Exception:  # noqa: BLE001
                    line_boxes = None

            # Draw text in black
            if self.ft2:
                font_height = max(12, int(layout.font_size))
                try:
                    sizes = [self.ft2.getTextSize(line, fontHeight=font_height, thickness=-1) for line in lines]
                    # Each size: ((w,h), baseline)
                    if line_boxes is not None:
                        # Draw each line in its corresponding bbox (screen coords -> image coords).
                        for (line, ((_, th), _bl), lb) in zip(lines, sizes, line_boxes):
                            lx = lb.x - screenshot.window_rect.x
                            ly = lb.y - screenshot.window_rect.y
                            lw = lb.width
                            lh = lb.height
                            # Clamp to image bounds
                            lx = max(0, lx)
                            ly = max(0, ly)
                            lw = max(1, min(lw, screenshot.width - lx))
                            lh = max(1, min(lh, screenshot.height - ly))
                            baseline_y = ly + max(0, (lh - th) // 2) + th
                            self.ft2.putText(
                                img,
                                line,
                                (lx + 5, baseline_y),
                                fontHeight=font_height,
                                color=text_color,
                                thickness=-1,
                                line_type=cv2.LINE_AA,
                                bottomLeftOrigin=False,
                            )
                    else:
                        # Default behavior: center multiline block inside the bbox.
                        line_heights = [whb[0][1] for whb in sizes]
                        total_h = sum(line_heights) + int((len(lines) - 1) * font_height * (layout.line_spacing - 1.0))
                        start_y = y + max(0, (h - total_h) // 2)

                        cy = start_y
                        for (line, ((_, lh), _bl)) in zip(lines, sizes):
                            ty = cy + lh  # baseline-ish
                            self.ft2.putText(
                                img,
                                line,
                                (x + 5, ty),
                                fontHeight=font_height,
                                color=text_color,
                                thickness=-1,
                                line_type=cv2.LINE_AA,
                                bottomLeftOrigin=False,
                            )
                            cy += lh + int(font_height * (layout.line_spacing - 1.0))
                    continue
                except Exception as exc:  # noqa: BLE001
                    get_logger().err("render", f"FreeType draw failed, fallback to Hershey: {exc}")

            # Fallback to PIL draw to ensure Cyrillic glyphs.
            try:
                pil_img = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
                draw = ImageDraw.Draw(pil_img)
                font_height = max(12, int(layout.font_size))
                font = (
                    ImageFont.truetype(self.pil_font_path, font_height)
                    if self.pil_font_path
                    else ImageFont.load_default()
                )
                text = layout.text or ""
                if line_boxes is not None:
                    # Draw line-by-line inside provided line boxes.
                    for line, lb in zip(lines, line_boxes):
                        lx = lb.x - screenshot.window_rect.x
                        ly = lb.y - screenshot.window_rect.y
                        lw = lb.width
                        lh = lb.height
                        lx = max(0, lx)
                        ly = max(0, ly)
                        lw = max(1, min(lw, screenshot.width - lx))
                        lh = max(1, min(lh, screenshot.height - ly))

                        bb = draw.textbbox((0, 0), line, font=font)
                        th = bb[3] - bb[1]
                        ty = ly + (lh - th) // 2
                        draw.text((lx + 5, ty), line, font=font, fill=text_color[::-1])  # PIL expects RGB
                else:
                    # Default behavior: center multiline block inside the bbox.
                    if "\n" in text:
                        bbox = draw.multiline_textbbox(
                            (0, 0),
                            text,
                            font=font,
                            spacing=int(font_height * (layout.line_spacing - 1.0)),
                        )
                        text_h = bbox[3] - bbox[1]
                        ty = y + (h - text_h) // 2
                        draw.multiline_text(
                            (x + 5, ty),
                            text,
                            font=font,
                            fill=text_color[::-1],
                            spacing=int(font_height * (layout.line_spacing - 1.0)),
                        )
                    else:
                        bbox = draw.textbbox((0, 0), text, font=font)
                        text_h = bbox[3] - bbox[1]
                        ty = y + (h - text_h) // 2
                        draw.text((x + 5, ty), text, font=font, fill=text_color[::-1])  # PIL expects RGB
                img = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)
            except Exception as exc:  # noqa: BLE001
                # Final fallback: Hershey (may show '?' if glyphs absent).
                font = cv2.FONT_HERSHEY_SIMPLEX
                font_scale = max(0.3, layout.font_size / 30.0)
                thickness = max(1, int(layout.font_size / 15))
                # Approx line height
                (_, th), baseline = cv2.getTextSize("Ag", font, font_scale, thickness)
                line_h = th + baseline
                if line_boxes is not None:
                    for line, lb in zip(lines, line_boxes):
                        lx = lb.x - screenshot.window_rect.x
                        ly = lb.y - screenshot.window_rect.y
                        lw = lb.width
                        lh = lb.height
                        lx = max(0, lx)
                        ly = max(0, ly)
                        lw = max(1, min(lw, screenshot.width - lx))
                        lh = max(1, min(lh, screenshot.height - ly))
                        cy = ly + max(0, (lh - th) // 2) + th
                        cv2.putText(
                            img,
                            line,
                            (lx + 5, cy),
                            font,
                            font_scale,
                            text_color,
                            thickness,
                            lineType=cv2.LINE_AA,
                        )
                else:
                    total_h = line_h * len(lines) + int((len(lines) - 1) * line_h * (layout.line_spacing - 1.0))
                    cy = y + max(0, (h - total_h) // 2) + th
                    for line in lines:
                        cv2.putText(
                            img,
                            line,
                            (x + 5, cy),
                            font,
                            font_scale,
                            text_color,
                            thickness,
                            lineType=cv2.LINE_AA,
                        )
                        cy += line_h + int(line_h * (layout.line_spacing - 1.0))

        return img



