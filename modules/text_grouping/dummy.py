"""No-op text grouping module."""

from common.interfaces import TextGroupingModule
from common.models import OCRResult, Screenshot


class DummyTextGrouping(TextGroupingModule):
    """Returns OCRResult as-is."""

    def group(self, screenshot: Screenshot, ocr_result: OCRResult) -> OCRResult:
        return ocr_result


