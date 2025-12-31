"""EasyOCR-based OCR module."""
import numpy as np

from common.interfaces import OCRModule
from common.models import OCRResult, Rect, Screenshot, TextElement


class EasyOCREngine(OCRModule):
    def __init__(self, languages: list[str] | None = None, gpu: bool = False):
        """
        languages: list of language codes (e.g. ['en'], ['en', 'ru']).
        gpu: enable GPU if available.
        """
        import easyocr

        self.reader = easyocr.Reader(languages or ["en"], gpu=gpu)

    def recognize(self, screenshot: Screenshot) -> OCRResult:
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



