
"""Dummy OCR implementation."""
from common.interfaces import OCRModule
from common.models import OCRResult

class DummyOCR(OCRModule):
    def recognize(self, screenshot):
        return OCRResult(elements=[], full_text="")
