"""Модуль OCR на основе EasyOCR.

EasyOCR - это простой в использовании OCR движок, который поддерживает множество языков
и может работать как на CPU, так и на GPU. Хорошо работает с различными типами текста,
но может быть медленнее других движков.

Преимущества:
- Простой в использовании
- Поддерживает множество языков
- Хорошая точность для большинства случаев

Недостатки:
- Медленнее других движков (особенно на CPU)
- Требует больше памяти
"""
import numpy as np

from common.interfaces import OCRModule
from common.models import OCRResult, Rect, Screenshot, TextElement


class EasyOCREngine(OCRModule):
    """OCR движок на основе EasyOCR.
    
    Использует библиотеку EasyOCR для распознавания текста на изображениях.
    Поддерживает работу на GPU для ускорения обработки.
    """
    
    def __init__(self, languages: list[str] | None = None, gpu: bool = False):
        """Инициализирует OCR движок EasyOCR.
        
        Args:
            languages: Список кодов языков для распознавания (например, ['en'], ['en', 'ru']).
                      Если None, используется ['en'] по умолчанию.
                      Можно указать несколько языков для смешанного текста.
            gpu: Использовать ли GPU для ускорения (если доступен CUDA).
                 True - использовать GPU, False - использовать CPU.
        
        Raises:
            RuntimeError: Если библиотека easyocr не установлена
        
        Примечание:
            При первом запуске EasyOCR загружает модели для указанных языков.
            Это может занять время и требует интернет-соединение.
        """
        import easyocr

        self.reader = easyocr.Reader(languages or ["en"], gpu=gpu)

    def recognize(self, screenshot: Screenshot) -> OCRResult:
        """Распознаёт текст на скриншоте с помощью EasyOCR.
        
        Args:
            screenshot: Скриншот для распознавания
        
        Returns:
            OCRResult с распознанными текстовыми элементами и полным текстом.
            Каждый элемент имеет уровень "line" (строка).
        
        Примечание:
            EasyOCR возвращает координаты в виде списка из 4 точек для каждого элемента.
            Эти координаты конвертируются в прямоугольник (Rect) с учётом позиции окна.
        """
        if screenshot.image is None:
            return OCRResult(elements=[], full_text="")

        results = self.reader.readtext(
            np.array(screenshot.image),
            detail=1,
            paragraph=False,
        )

        elements = []
        texts_for_full = []
        base_x = screenshot.window_rect.x
        base_y = screenshot.window_rect.y

        for bbox, text, conf in results:
            # bbox is list of 4 points [[x1,y1],...]
            xs = [pt[0] for pt in bbox]
            ys = [pt[1] for pt in bbox]
            x_min, y_min = int(min(xs)), int(min(ys))
            x_max, y_max = int(max(xs)), int(max(ys))
            rect = Rect(
                x=base_x + x_min,
                y=base_y + y_min,
                width=x_max - x_min,
                height=y_max - y_min,
            )
            elements.append(
                TextElement(
                    text=text,
                    bbox=rect,
                    confidence=float(conf),
                    level="line",
                    language=None,
                )
            )
            texts_for_full.append(text)

        full_text = " ".join(texts_for_full)
        return OCRResult(elements=elements, full_text=full_text)



