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
    
    def __init__(
        self,
        font_path: Optional[str] = None,
        *,
        colorize_text: bool = True,
        contrast_threshold: float = 15.0,
        background_mode: str = "blur",
    ):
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
        self.colorize_text = bool(colorize_text)
        self.contrast_threshold = float(contrast_threshold)
        self.background_mode = (background_mode or "blur").lower().strip()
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
            # OpenCV собран без freetype; используем PIL как резервный вариант.
            self.ft2 = None

        # Резервный шрифт для PIL (для кириллицы), если FreeType недоступен.
        try:
            if font_path and os.path.isfile(font_path):
                self.pil_font_path = font_path
            else:
                # Используем встроенный DejaVuSans, если он доступен.
                self.pil_font_path = "DejaVuSans.ttf"
            # Загружаем шрифт лениво в render(), чтобы поддерживать динамический размер.
        except Exception:
            self.pil_font_path = None

    @staticmethod
    def _luminance(bgr: np.ndarray) -> float:
        # bgr может быть shape (3,) и иметь тип float/int
        return float(0.299 * bgr[2] + 0.587 * bgr[1] + 0.114 * bgr[0])

    @staticmethod
    def _estimate_text_color_bgr(roi_bgr: np.ndarray) -> tuple[int, int, int] | None:
        """
        Приближённая оценка цвета *переднего плана* (текста) внутри ROI.

        Стратегия:
        - Берём выборку пикселей и запускаем k-means (k=2) в пространстве LAB.
        - Предполагаем, что меньший кластер соответствует тексту (пикселей текста обычно меньше).
        - Возвращаем центроид кластера в формате BGR.

        Возвращает None, если ROI слишком маленький или оценка не удалась.
        """
        try:
            if roi_bgr is None or roi_bgr.size == 0:
                return None
            h, w = roi_bgr.shape[:2]
            if h < 6 or w < 6:
                return None

            # Уменьшаем ROI для скорости
            max_side = 180
            if max(h, w) > max_side:
                scale = max_side / float(max(h, w))
                roi_small = cv2.resize(roi_bgr, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
            else:
                roi_small = roi_bgr

            lab = cv2.cvtColor(roi_small, cv2.COLOR_BGR2LAB)
            pixels = lab.reshape(-1, 3).astype(np.float32)

            # Берём не больше N пикселей, чтобы k-means работал быстро
            n = pixels.shape[0]
            max_n = 2500
            if n > max_n:
                idx = np.random.choice(n, size=max_n, replace=False)
                pixels = pixels[idx]

            criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 1.0)
            _compactness, labels, centers = cv2.kmeans(
                pixels,
                2,
                None,
                criteria,
                3,
                cv2.KMEANS_PP_CENTERS,
            )
            labels = labels.flatten()
            counts = np.bincount(labels, minlength=2).astype(np.int64)

            # Выбираем меньший кластер как "текст".
            # Даже если кластеры сильно несбалансированы (почти один цвет), это обычно нормально,
            # т.к. текст занимает меньшую площадь. Если кластеры близки по размеру, всё равно принимаем.
            text_idx = int(np.argmin(counts))
            lab_color = centers[text_idx].reshape(1, 1, 3).astype(np.uint8)
            bgr = cv2.cvtColor(lab_color, cv2.COLOR_LAB2BGR).reshape(3)
            return int(bgr[0]), int(bgr[1]), int(bgr[2])
        except Exception:  # noqa: BLE001
            return None

    @staticmethod
    def _estimate_fg_bg_colors_bgr(roi_bgr: np.ndarray) -> tuple[tuple[int, int, int] | None, tuple[int, int, int] | None]:
        """Оценивает цвет текста (FG) и фона (BG) внутри ROI.

        Возвращает (fg_bgr, bg_bgr). Может вернуть None для любого из цветов, если оценка не удалась.
        """
        try:
            if roi_bgr is None or roi_bgr.size == 0:
                return None, None
            h, w = roi_bgr.shape[:2]
            if h < 6 or w < 6:
                return None, None

            max_side = 180
            if max(h, w) > max_side:
                scale = max_side / float(max(h, w))
                roi_small = cv2.resize(roi_bgr, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
            else:
                roi_small = roi_bgr

            lab = cv2.cvtColor(roi_small, cv2.COLOR_BGR2LAB)
            pixels = lab.reshape(-1, 3).astype(np.float32)
            n = pixels.shape[0]
            max_n = 2500
            if n > max_n:
                idx = np.random.choice(n, size=max_n, replace=False)
                pixels = pixels[idx]

            criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 1.0)
            _compactness, labels, centers = cv2.kmeans(
                pixels,
                2,
                None,
                criteria,
                3,
                cv2.KMEANS_PP_CENTERS,
            )
            labels = labels.flatten()
            counts = np.bincount(labels, minlength=2).astype(np.int64)
            fg_idx = int(np.argmin(counts))
            bg_idx = int(np.argmax(counts))

            fg_lab = centers[fg_idx].reshape(1, 1, 3).astype(np.uint8)
            bg_lab = centers[bg_idx].reshape(1, 1, 3).astype(np.uint8)
            fg = cv2.cvtColor(fg_lab, cv2.COLOR_LAB2BGR).reshape(3)
            bg = cv2.cvtColor(bg_lab, cv2.COLOR_LAB2BGR).reshape(3)
            fg_bgr = (int(fg[0]), int(fg[1]), int(fg[2]))
            bg_bgr = (int(bg[0]), int(bg[1]), int(bg[2]))
            return fg_bgr, bg_bgr
        except Exception:  # noqa: BLE001
            return None, None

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
            # Ограничиваем координаты границами изображения
            x = max(0, x)
            y = max(0, y)
            w = max(1, min(w, screenshot.width - x))
            h = max(1, min(h, screenshot.height - y))

            # Сохраняем оригинальный ROI для оценки цвета (до размытия).
            roi_orig = img[y : y + h, x : x + w].copy()

            # Подготавливаем фон под текст: blur или заливка средним цветом фона.
            avg_color = np.array([255, 255, 255], dtype=np.float32)
            if self.background_mode == "solid":
                _fg_est, bg_est = self._estimate_fg_bg_colors_bgr(roi_orig)
                if bg_est is None:
                    # fallback: средний цвет ROI
                    if roi_orig.size > 0:
                        bg_arr = roi_orig.mean(axis=(0, 1))
                    else:
                        bg_arr = np.array([0, 0, 0], dtype=np.float32)
                else:
                    bg_arr = np.array(bg_est, dtype=np.float32)
                img[y : y + h, x : x + w] = np.clip(bg_arr, 0, 255).astype(np.uint8)
                avg_color = bg_arr
            else:
                # blur (по умолчанию)
                roi = img[y : y + h, x : x + w]
                if roi.size > 0:
                    blurred = cv2.GaussianBlur(roi, ksize=(0, 0), sigmaX=5)
                    img[y : y + h, x : x + w] = blurred
                    avg_color = blurred.mean(axis=(0, 1))  # BGR
                else:
                    avg_color = np.array([255, 255, 255], dtype=np.float32)

            # Выбираем цвет текста:
            # - если цветной режим включён: пытаемся взять цвет исходного текста (FG)
            # - если выключён или оценка ненадёжна: используем чёрный/белый по яркости фона
            bg_l = self._luminance(np.array(avg_color, dtype=np.float32))
            luminance = bg_l
            text_color = (0, 0, 0) if luminance > 128 else (255, 255, 255)
            if self.colorize_text:
                fg_est, _bg_est2 = self._estimate_fg_bg_colors_bgr(roi_orig)
                if fg_est is not None:
                    fg_arr = np.array(fg_est, dtype=np.float32)
                    fg_l = self._luminance(fg_arr)
                    if abs(bg_l - fg_l) >= self.contrast_threshold:
                        text_color = (int(fg_arr[0]), int(fg_arr[1]), int(fg_arr[2]))

            # Опционально: построчное размещение (у каждой строки свой bbox в экранных координатах).
            # При этом размываем всё равно весь bbox layout выше.
            lines = (layout.text or "").splitlines() or [""]
            line_boxes = None
            if getattr(layout, "line_bboxes", None):
                try:
                    if len(layout.line_bboxes) >= len(lines):
                        line_boxes = layout.line_bboxes[: len(lines)]
                except Exception:  # noqa: BLE001
                    line_boxes = None

            # Отрисовка текста (если доступен FreeType — используем его)
            if self.ft2:
                font_height = max(12, int(layout.font_size))
                try:
                    sizes = [self.ft2.getTextSize(line, fontHeight=font_height, thickness=-1) for line in lines]
                    # Каждый размер: ((w,h), baseline)
                    if line_boxes is not None:
                        # Рисуем каждую строку в её bbox (экранные координаты -> координаты изображения).
                        for (line, ((_, th), _bl), lb) in zip(lines, sizes, line_boxes):
                            lx = lb.x - screenshot.window_rect.x
                            ly = lb.y - screenshot.window_rect.y
                            lw = lb.width
                            lh = lb.height
                            # Ограничиваем границами изображения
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
                        # Поведение по умолчанию: центрируем многострочный блок внутри bbox.
                        line_heights = [whb[0][1] for whb in sizes]
                        total_h = sum(line_heights) + int((len(lines) - 1) * font_height * (layout.line_spacing - 1.0))
                        start_y = y + max(0, (h - total_h) // 2)

                        cy = start_y
                        for (line, ((_, lh), _bl)) in zip(lines, sizes):
                            ty = cy + lh  # приблизительная baseline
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

            # Резервный вариант: отрисовка через PIL (надёжная поддержка кириллицы).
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
                    # Рисуем построчно внутри заданных bbox строк.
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
                        draw.text((lx + 5, ty), line, font=font, fill=text_color[::-1])  # PIL ожидает RGB
                else:
                    # Поведение по умолчанию: центрируем многострочный блок внутри bbox.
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
                        draw.text((x + 5, ty), text, font=font, fill=text_color[::-1])  # PIL ожидает RGB
                img = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)
            except Exception as exc:  # noqa: BLE001
                # Последний резервный вариант: Hershey (может показывать '?' если нет глифов).
                font = cv2.FONT_HERSHEY_SIMPLEX
                font_scale = max(0.3, layout.font_size / 30.0)
                thickness = max(1, int(layout.font_size / 15))
                # Приблизительная высота строки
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



