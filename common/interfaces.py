"""Абстрактные контракты модулей OCR overlay.

Контроллер зависит только от этих интерфейсов, поэтому реализации захвата, OCR,
перевода, размещения и вывода можно заменять независимо друг от друга. Пустые
методы управления UI являются опциональными: файловому output backend не нужно
создавать окно или обрабатывать отмену.
"""

from abc import ABC, abstractmethod
from functools import wraps
from typing import Callable, List

from common.models import OCRResult, Rect, Screenshot, TextLayout
from common.translation import TranslationBatchResult, normalize_translation_result


class ScreenshotModule(ABC):
    """Модуль захвата изображения окна."""

    @abstractmethod
    def capture(self, window_handle: int) -> Screenshot:
        """Захватить окно вместе с его экранными координатами."""


class OCRModule(ABC):
    """Модуль распознавания текста на изображении."""

    @abstractmethod
    def recognize(self, screenshot: Screenshot) -> OCRResult:
        """Вернуть распознанные элементы и объединённый текст."""


class TextGroupingModule(ABC):
    """Модуль объединения OCR-элементов в связанные текстовые блоки."""

    @abstractmethod
    def group(self, screenshot: Screenshot, ocr_result: OCRResult) -> OCRResult:
        """Подготовить OCR-результат к пакетному переводу и размещению."""


class TranslationModule(ABC):
    """Модуль пакетного перевода со структурированным результатом.

    Старые backend, возвращающие ``list[str]``, автоматически адаптируются при
    создании подкласса. Это сохраняет совместимость Argos/HF и одновременно
    гарантирует контроллеру точное число элементов, исходные индексы и статусы.
    """

    def __init_subclass__(cls, **kwargs) -> None:
        super().__init_subclass__(**kwargs)
        implementation = cls.__dict__.get("translate_batch")
        if implementation is None or getattr(implementation, "_structured_result", False):
            return

        @wraps(implementation)
        def structured(self, texts, source_lang, target_lang):
            raw_result = implementation(self, texts, source_lang, target_lang)
            return normalize_translation_result(
                raw_result, texts, backend=cls.__name__
            )

        structured._structured_result = True
        cls.translate_batch = structured

    @abstractmethod
    def translate_batch(
        self,
        texts: List[str],
        source_lang: str | None,
        target_lang: str,
    ) -> TranslationBatchResult:
        """Перевести строки, сохранив их исходные индексы и статусы."""


class LayoutModule(ABC):
    """Модуль расчёта положения и размера переведённого текста."""

    @abstractmethod
    def calculate(
        self,
        screenshot: Screenshot,
        ocr_result: OCRResult,
        translations: List[str],
    ) -> List[TextLayout]:
        """Рассчитать размещение перевода внутри OCR-областей."""


class RenderModule(ABC):
    """Модуль отрисовки рассчитанного layout поверх изображения."""

    @abstractmethod
    def render(self, screenshot: Screenshot, layouts: List[TextLayout]):
        """Вернуть итоговое изображение в формате backend renderer."""


class OutputModule(ABC):
    """Модуль отображения или сохранения готового изображения."""

    @abstractmethod
    def show(self, image, window_rect: Rect | None):
        """Показать или сохранить результат обработки."""

    def show_loading(self, window_rect: Rect | None) -> None:
        """Показать индикатор обработки, если backend поддерживает UI."""

    def set_cancel_callback(self, callback: Callable[[], None] | None) -> None:
        """Задать обработчик пользовательской отмены из UI."""

    def close(self, *, wait_s: float = 1.0, reset: bool = True) -> None:
        """Закрыть постоянные UI-ресурсы, если они есть у backend."""
