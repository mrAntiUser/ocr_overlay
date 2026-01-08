"""Модуль OCR на основе Tesseract.

Tesseract - это классический OCR движок от Google, который требует отдельной установки
и языковых данных. Хорошо работает с печатным текстом и поддерживает множество языков.

Преимущества:
- Классический, проверенный временем движок
- Хорошая точность для печатного текста
- Поддерживает множество языков
- Работает офлайн после установки

Недостатки:
- Требует отдельной установки Tesseract и языковых данных
- Медленнее современных нейросетевых моделей
- Может хуже работать с нестандартными шрифтами
"""
import cv2
import pytesseract

from common.interfaces import OCRModule
from common.models import OCRResult, Rect, Screenshot, TextElement


class TesseractOCR(OCRModule):
    """OCR движок на основе Tesseract.
    
    Использует библиотеку pytesseract для доступа к Tesseract OCR.
    Требует установленного Tesseract и языковых данных.
    """
    
    def __init__(self, lang: str = "eng", oem: int = 3, psm: int = 3):
        """Инициализирует OCR движок Tesseract.
        
        Args:
            lang: Код языка для Tesseract (например, 'eng', 'rus', 'eng+rus').
                  Должен соответствовать установленным языковым данным.
                  Можно указать несколько языков через '+' для смешанного текста.
            oem: OCR Engine Mode (0-3).
                 - 0: Legacy engine only
                 - 1: Neural nets LSTM engine only
                 - 2: Legacy + LSTM engines
                 - 3: Default, based on what is available (рекомендуется)
            psm: Page Segmentation Mode (0-13).
                 - 3: Fully automatic page segmentation, but no OSD (рекомендуется для скриншотов)
                 - 6: Assume a single uniform block of text
                 - 7: Treat the image as a single text line
                 - См. документацию Tesseract для полного списка режимов
        
        Raises:
            RuntimeError: Если Tesseract не установлен или не найден в PATH
        
        Примечание:
            Tesseract должен быть установлен отдельно и добавлен в PATH.
            Языковые данные должны быть установлены для указанного языка.
        """
        self.lang = lang
        self.oem = oem
        self.psm = psm

    def recognize(self, screenshot: Screenshot) -> OCRResult:
        """Распознаёт текст на скриншоте с помощью Tesseract.
        
        Args:
            screenshot: Скриншот для распознавания
        
        Returns:
            OCRResult с распознанными текстовыми элементами и полным текстом.
            Каждый элемент имеет уровень "word" (слово).
            Элементы с confidence < 0 или пустым текстом пропускаются.
        
        Примечание:
            Tesseract возвращает координаты в пикселях изображения.
            Эти координаты конвертируются в абсолютные координаты экрана с учётом window_rect.
        """
        if screenshot.image is None:
            return OCRResult(elements=[], full_text="")

        rgb = cv2.cvtColor(screenshot.image, cv2.COLOR_BGR2RGB)
        config = f"--oem {self.oem} --psm {self.psm}"
        data = pytesseract.image_to_data(
            rgb, lang=self.lang, output_type=pytesseract.Output.DICT, config=config
        )

        elements = []
        texts_for_full = []
        n = len(data["text"])
        base_x = screenshot.window_rect.x
        base_y = screenshot.window_rect.y

        for i in range(n):
            text = data["text"][i]
            if not text.strip():
                continue

            try:
                conf = float(data["conf"][i])
            except (ValueError, TypeError):
                conf = 0.0
            if conf < 0:
                continue

            x, y, w, h = (
                int(data["left"][i]),
                int(data["top"][i]),
                int(data["width"][i]),
                int(data["height"][i]),
            )
            rect = Rect(x=base_x + x, y=base_y + y, width=w, height=h)
            elements.append(
                TextElement(
                    text=text,
                    bbox=rect,
                    confidence=conf / 100.0,
                    level="word",
                    language=None,
                )
            )
            texts_for_full.append(text)

        full_text = " ".join(texts_for_full)
        return OCRResult(elements=elements, full_text=full_text)



