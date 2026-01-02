
"""Abstract interfaces for all modules."""
from abc import ABC, abstractmethod
from typing import List
from common.models import Screenshot, OCRResult, TextLayout, Rect


class ScreenshotModule(ABC):
    @abstractmethod
    def capture(self, window_handle: int) -> Screenshot:
        pass


class OCRModule(ABC):
    @abstractmethod
    def recognize(self, screenshot: Screenshot) -> OCRResult:
        pass


class TextGroupingModule(ABC):
    """
    Post-OCR module that groups OCR elements into higher-level blocks (lines/sentences),
    preserving bounding boxes for later overlay positioning.
    """

    @abstractmethod
    def group(self, screenshot: Screenshot, ocr_result: OCRResult) -> OCRResult:
        pass


class TranslationModule(ABC):
    @abstractmethod
    def translate_batch(
        self,
        texts: List[str],
        source_lang: str | None,
        target_lang: str
    ) -> List[str]:
        pass


class LayoutModule(ABC):
    @abstractmethod
    def calculate(
        self,
        screenshot: Screenshot,
        ocr_result: OCRResult,
        translations: List[str]
    ) -> List[TextLayout]:
        pass


class RenderModule(ABC):
    @abstractmethod
    def render(self, screenshot: Screenshot, layouts: List[TextLayout]):
        pass


class OutputModule(ABC):
    @abstractmethod
    def show(self, image, window_rect: Rect | None):
        pass

    # Optional: show intermediate state
    def show_loading(self, window_rect: Rect | None):
        pass
