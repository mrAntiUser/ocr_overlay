
"""Simple layout engine: map translations to OCR boxes with scaled font size."""
from common.interfaces import LayoutModule
from common.models import TextLayout


class DummyLayout(LayoutModule):
    """Naive layout: places translated text into original OCR boxes."""

    def calculate(self, screenshot, ocr_result, translations):
        layouts = []
        for elem, text in zip(ocr_result.elements, translations):
            font_size = max(12, elem.bbox.height * 0.6)
            layouts.append(
                TextLayout(
                    text=text,
                    bbox=elem.bbox,
                    font_size=font_size,
                    line_spacing=1.0,
                )
            )
        return layouts
