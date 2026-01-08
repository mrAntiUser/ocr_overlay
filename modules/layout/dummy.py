"""Модуль расчёта размещения текста (dummy/fit layout).

Этот модуль размещает переведённый текст в ограничивающих рамках (bbox) OCR элементов,
перенося текст по ширине и подбирая максимальный размер шрифта, который умещается в bbox.
"""

from __future__ import annotations

from typing import List, Tuple

from PIL import Image, ImageDraw, ImageFont

from common.interfaces import LayoutModule
from common.models import TextLayout


class DummyLayout(LayoutModule):
    """Модуль расчёта размещения текста с автоматическим переносом и подбором размера шрифта.
    
    Алгоритм работы:
    - Переносит текст по ширине bbox, вставляя '\n' между строками
    - Подбирает максимальный размер шрифта, который умещается в bbox (по ширине и высоте)
    - Использует бинарный поиск для эффективного нахождения оптимального размера
    
    Особенности:
    - Сохраняет существующие переносы строк ('\n') в тексте
    - При автоматическом переносе однострочного текста дополнительно уменьшает шрифт
      на коэффициент autowrap_multiline_font_scale для предотвращения переполнения
    """

    def __init__(
        self,
        font_path: str | None = None,
        padding_x: int = 10,
        padding_y: int = 6,
        autowrap_multiline_font_scale: float = 0.5,
    ):
        """Инициализирует модуль расчёта размещения текста.
        
        Args:
            font_path: Путь к файлу шрифта (.ttf/.otf) или None (шрифт по умолчанию)
            padding_x: Горизонтальный отступ от краёв bbox в пикселях (по умолчанию 10)
            padding_y: Вертикальный отступ от краёв bbox в пикселях (по умолчанию 6)
            autowrap_multiline_font_scale: Коэффициент уменьшения шрифта при автоматическом переносе
                                         однострочного текста (по умолчанию 0.5)
                                         Используется для предотвращения переполнения из-за различий
                                         в измерении размера текста между расчётом и реальной отрисовкой
        """
        self.font_path = font_path
        self.padding_x = padding_x
        self.padding_y = padding_y
        self.autowrap_multiline_font_scale = float(autowrap_multiline_font_scale)
        # Создаём минимальный canvas (1x1) для измерения текста через PIL
        self._measure_img = Image.new("RGB", (1, 1))
        self._measure_draw = ImageDraw.Draw(self._measure_img)

    def _load_font(self, size: int):
        """Загружает шрифт указанного размера.
        
        Args:
            size: Размер шрифта в пикселях
        
        Returns:
            Объект шрифта PIL (ImageFont). Если указанный шрифт не загружается,
            возвращается шрифт по умолчанию.
        """
        try:
            if self.font_path:
                return ImageFont.truetype(self.font_path, size)
        except Exception:
            pass
        return ImageFont.load_default()

    def _measure_multiline(self, text: str, font, spacing: int) -> Tuple[int, int]:
        """Измеряет размеры многострочного текста (ширина, высота).
        
        Args:
            text: Многострочный текст для измерения (может содержать '\n')
            font: Шрифт PIL для измерения
            spacing: Межстрочный интервал в пикселях
        
        Returns:
            Кортеж (ширина, высота) в пикселях
        """
        bbox = self._measure_draw.multiline_textbbox((0, 0), text, font=font, spacing=spacing)
        return bbox[2] - bbox[0], bbox[3] - bbox[1]

    def _split_long_token(self, token: str, font, max_width: int) -> List[str]:
        """Разбивает слишком длинное слово по символам (крайний случай).
        
        Используется, когда даже одно слово не умещается в max_width.
        
        Args:
            token: Слово для разбиения
            font: Шрифт PIL для измерения
            max_width: Максимальная ширина в пикселях
        
        Returns:
            Список частей слова, каждая из которых умещается в max_width
        """
        out: List[str] = []
        cur = ""
        for ch in token:
            candidate = cur + ch
            w, _ = self._measure_multiline(candidate, font, spacing=0)
            if w <= max_width or not cur:
                cur = candidate
            else:
                out.append(cur)
                cur = ch
        if cur:
            out.append(cur)
        return out

    def _wrap_paragraph(self, text: str, font, max_width: int) -> List[str]:
        """Переносит абзац текста по словам, чтобы уместиться в max_width.
        
        Args:
            text: Текст абзаца для переноса
            font: Шрифт PIL для измерения ширины
            max_width: Максимальная ширина строки в пикселях
        
        Returns:
            Список строк текста после переноса
        """
        text = (text or "").strip()
        if not text:
            return [""]
        words = text.split()
        lines: List[str] = []
        cur = ""
        for w in words:
            if not cur:
                cur = w
            else:
                candidate = f"{cur} {w}"
                width, _ = self._measure_multiline(candidate, font, spacing=0)
                if width <= max_width:
                    cur = candidate
                else:
                    lines.append(cur)
                    cur = w

            # Обрабатываем сверхдлинные слова, которые всё ещё не умещаются
            width, _ = self._measure_multiline(cur, font, spacing=0)
            if width > max_width:
                parts = self._split_long_token(cur, font, max_width=max_width)
                lines.extend(parts[:-1])
                cur = parts[-1] if parts else ""
        if cur:
            lines.append(cur)
        return lines or [""]

    def _wrap_preserving_newlines(self, text: str, font, max_width: int) -> str:
        """Переносит текст, сохраняя существующие переносы строк ('\n') как жёсткие разрывы.
        
        Каждый абзац (между '\n') переносится отдельно по ширине max_width.
        
        Args:
            text: Текст для переноса (может содержать '\n')
            font: Шрифт PIL для измерения ширины
            max_width: Максимальная ширина строки в пикселях
        
        Returns:
            Текст с переносами, где существующие '\n' сохранены, а новые добавлены по ширине
        """
        parts = (text or "").split("\n")
        out_lines: List[str] = []
        for p in parts:
            if not p.strip():
                out_lines.append("")
                continue
            out_lines.extend(self._wrap_paragraph(p, font, max_width=max_width))
        return "\n".join(out_lines)

    def _fit_text(self, text: str, box_w: int, box_h: int, line_spacing: float) -> Tuple[str, float]:
        """Размещает текст в прямоугольнике, подбирая оптимальный размер шрифта.
        
        Использует бинарный поиск для нахождения максимального размера шрифта,
        при котором текст умещается в box_w x box_h с учётом отступов.
        
        Args:
            text: Текст для размещения
            box_w: Ширина прямоугольника в пикселях
            box_h: Высота прямоугольника в пикселях
            line_spacing: Межстрочный интервал (1.0 = обычный)
        
        Returns:
            Кортеж (перенесённый_текст, размер_шрифта)
        """
        max_w = max(1, box_w - self.padding_x)
        max_h = max(1, box_h - self.padding_y)

        # Бинарный поиск размера шрифта. Верхняя граница: высота bbox, но ограничена для разумности
        lo = 10
        hi = max(lo, min(96, int(box_h)))
        best_size = lo
        best_text = text or ""
        had_hard_breaks = "\n" in (text or "")

        while lo <= hi:
            mid = (lo + hi) // 2
            font = self._load_font(mid)
            spacing_px = max(0, int(mid * (line_spacing - 1.0)))
            wrapped = self._wrap_preserving_newlines(text or "", font, max_width=max_w)
            w, h = self._measure_multiline(wrapped, font, spacing=spacing_px)
            if w <= max_w and h <= max_h:
                best_size = mid
                best_text = wrapped
                lo = mid + 1
            else:
                hi = mid - 1

        # Защита: если вход был однострочным, но перенос создал несколько строк,
        # уменьшаем размер шрифта немного, чтобы учесть различия в измерении/отрисовке
        if (not had_hard_breaks) and ("\n" in (best_text or "")):
            best_size = max(8, int(best_size * self.autowrap_multiline_font_scale))

        return best_text, float(best_size)

    def calculate(self, screenshot, ocr_result, translations):
        """Вычисляет размещение переведённого текста в ограничивающих рамках OCR элементов.
        
        Для каждого элемента OCR и соответствующего перевода:
        1. Размещает текст в bbox элемента с учётом отступов
        2. Подбирает максимальный размер шрифта, при котором текст умещается
        3. Переносит текст по ширине при необходимости
        
        Args:
            screenshot: Исходный скриншот (для контекста, не используется напрямую)
            ocr_result: Результат OCR с распознанными элементами
            translations: Список переведённых текстов (соответствует ocr_result.elements)
        
        Returns:
            Список TextLayout с размещением текста для каждого элемента
        """
        layouts = []
        for elem, text in zip(ocr_result.elements, translations):
            raw = text if isinstance(text, str) else str(text)
            fitted_text, font_size = self._fit_text(
                raw,
                box_w=elem.bbox.width,
                box_h=elem.bbox.height,
                line_spacing=1.0,
            )
            layouts.append(
                TextLayout(
                    text=fitted_text,
                    bbox=elem.bbox,
                    font_size=font_size,
                    line_spacing=1.0,
                )
            )
        return layouts
