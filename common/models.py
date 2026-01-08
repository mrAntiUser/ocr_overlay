"""Общие модели данных.

Этот модуль содержит dataclass-модели, используемые для передачи данных
между модулями приложения. Все модели используют dataclass для удобства.
"""
from dataclasses import dataclass
from typing import List, Optional

@dataclass
class Rect:
    """Прямоугольник с координатами и размерами.
    
    Используется для представления ограничивающих рамок (bounding boxes)
    текстовых элементов, окон и областей на экране.
    
    Attributes:
        x: Координата X левого верхнего угла
        y: Координата Y левого верхнего угла
        width: Ширина прямоугольника
        height: Высота прямоугольника
    """
    x: int
    y: int
    width: int
    height: int

@dataclass
class Screenshot:
    """Скриншот окна или области экрана.
    
    Содержит изображение и метаданные о его размерах и положении.
    
    Attributes:
        image: Изображение в формате numpy array (BGR) или None
        width: Ширина изображения в пикселях
        height: Высота изображения в пикселях
        scale: Масштаб изображения (обычно 1.0)
        window_rect: Прямоугольник окна в координатах экрана
    """
    image: object
    width: int
    height: int
    scale: float
    window_rect: Rect

@dataclass
class TextElement:
    """Текстовый элемент, распознанный OCR или сгруппированный.
    
    Представляет один фрагмент текста с его позицией и метаданными.
    
    Attributes:
        text: Распознанный текст
        bbox: Ограничивающий прямоугольник текста в координатах экрана
        confidence: Уверенность распознавания (0.0-1.0)
        level: Уровень элемента ("word", "line", "group", "paragraph")
        language: Код языка текста (опционально)
    """
    text: str
    bbox: Rect
    confidence: float
    level: str
    language: str | None = None
    # Optional per-line bounding boxes (top-to-bottom) for multi-line grouped elements.
    # When present, enables line-accurate placement in layout/render stages.
    line_bboxes: Optional[List["Rect"]] = None

@dataclass
class OCRResult:
    """Результат распознавания текста (OCR).
    
    Содержит все распознанные текстовые элементы и полный текст.
    
    Attributes:
        elements: Список текстовых элементов, распознанных OCR
        full_text: Полный текст, объединённый из всех элементов
    """
    elements: List[TextElement]
    full_text: str


@dataclass
class TextLayout:
    """Размещение текста для отрисовки.
    
    Содержит текст, подготовленный для отображения, с рассчитанным размером шрифта
    и позицией. Текст может быть перенесён на несколько строк для размещения в bbox.
    
    Attributes:
        text: Текст для отрисовки (может содержать '\n' для переносов)
        bbox: Прямоугольник для размещения текста
        font_size: Размер шрифта в пикселях
        line_spacing: Межстрочный интервал (1.0 = обычный, 1.5 = увеличенный)
    """
    text: str
    bbox: Rect
    font_size: float
    line_spacing: float = 1.0
    # Optional per-line boxes (screen coordinates) to draw each line in.
    # If provided, renderer should draw line i within line_bboxes[i] (while blurring bbox).
    line_bboxes: Optional[List[Rect]] = None
