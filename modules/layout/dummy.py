
"""Dummy layout engine."""
from common.interfaces import LayoutModule

class DummyLayout(LayoutModule):
    def calculate(self, screenshot, ocr_result, translations):
        return []
