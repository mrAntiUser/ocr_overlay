"""Tesseract-based OCR module."""
import cv2
import pytesseract

from common.interfaces import OCRModule
from common.models import OCRResult, Rect, Screenshot, TextElement


class TesseractOCR(OCRModule):
    def __init__(self, lang: str = "eng", oem: int = 3, psm: int = 3):
        """
        lang: language data installed for Tesseract (e.g. 'eng', 'rus', 'eng+rus').
        oem: OCR Engine Mode (0..3).
        psm: Page Segmentation Mode (see Tesseract docs).
        """
        self.lang = lang
        self.oem = oem
        self.psm = psm

    def recognize(self, screenshot: Screenshot) -> OCRResult:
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



