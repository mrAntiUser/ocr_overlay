"""Абстрактные интерфейсы для всех модулей.

Этот модуль определяет абстрактные базовые классы (ABC) для всех модулей приложения.
Каждый модуль должен реализовать соответствующий интерфейс, что обеспечивает
единообразный API и возможность замены реализаций.
"""
from abc import ABC, abstractmethod
from typing import List
from common.models import Screenshot, OCRResult, TextLayout, Rect


class ScreenshotModule(ABC):
    """Интерфейс модуля захвата скриншотов.
    
    Реализации должны уметь захватывать изображение окна по его дескриптору.
    """
    
    @abstractmethod
    def capture(self, window_handle: int) -> Screenshot:
        """Захватывает скриншот указанного окна.
        
        Args:
            window_handle: Дескриптор окна (HWND в Windows)
        
        Returns:
            Объект Screenshot с захваченным изображением
        
        Raises:
            RuntimeError: Если захват не удался
        """
        pass


class OCRModule(ABC):
    """Интерфейс модуля распознавания текста (OCR).
    
    Реализации должны уметь распознавать текст на изображении и возвращать
    текстовые элементы с их позициями.
    """
    
    @abstractmethod
    def recognize(self, screenshot: Screenshot) -> OCRResult:
        """Распознаёт текст на скриншоте.
        
        Args:
            screenshot: Скриншот для распознавания
        
        Returns:
            OCRResult с распознанными текстовыми элементами и полным текстом
        """
        pass


class TextGroupingModule(ABC):
    """Интерфейс модуля группировки текстовых элементов.
    
    Пост-OCR модуль, который группирует элементы OCR в блоки более высокого уровня
    (строки/предложения/абзацы), сохраняя ограничивающие рамки для последующего
    позиционирования оверлея.
    
    Группировка улучшает качество перевода, так как переводчик получает
    более связный контекст вместо отдельных слов.
    """
    
    @abstractmethod
    def group(self, screenshot: Screenshot, ocr_result: OCRResult) -> OCRResult:
        """Группирует текстовые элементы OCR в блоки.
        
        Args:
            screenshot: Исходный скриншот (для контекста)
            ocr_result: Результат OCR с отдельными элементами
        
        Returns:
            OCRResult с сгруппированными элементами (меньше элементов, больше текста в каждом)
        """
        pass


class TranslationModule(ABC):
    """Интерфейс модуля перевода текста.
    
    Реализации должны уметь переводить список текстов с одного языка на другой.
    """
    
    @abstractmethod
    def translate_batch(
        self,
        texts: List[str],
        source_lang: str | None,
        target_lang: str
    ) -> List[str]:
        """Переводит список текстов пакетно.
        
        Args:
            texts: Список текстов для перевода
            source_lang: Исходный язык (None = автоопределение, если поддерживается)
            target_lang: Целевой язык
        
        Returns:
            Список переведённых текстов в том же порядке, что и входные
        
        Raises:
            RuntimeError: Если перевод не удался (например, отсутствует модель)
        """
        pass


class LayoutModule(ABC):
    """Интерфейс модуля расчёта размещения текста.
    
    Реализации должны рассчитывать, как разместить переведённый текст
    в ограничивающих рамках оригинального текста, включая переносы строк
    и размер шрифта.
    """
    
    @abstractmethod
    def calculate(
        self,
        screenshot: Screenshot,
        ocr_result: OCRResult,
        translations: List[str]
    ) -> List[TextLayout]:
        """Рассчитывает размещение переведённого текста.
        
        Args:
            screenshot: Исходный скриншот (для контекста)
            ocr_result: Результат OCR с ограничивающими рамками
            translations: Список переведённых текстов (соответствует ocr_result.elements)
        
        Returns:
            Список TextLayout с размещением текста для каждого элемента
        """
        pass


class RenderModule(ABC):
    """Интерфейс модуля отрисовки результата.
    
    Реализации должны отрисовывать переведённый текст поверх исходного изображения
    согласно рассчитанному размещению.
    """
    
    @abstractmethod
    def render(self, screenshot: Screenshot, layouts: List[TextLayout]):
        """Отрисовывает переведённый текст поверх скриншота.
        
        Args:
            screenshot: Исходный скриншот
            layouts: Список размещений текста для отрисовки
        
        Returns:
            Изображение (numpy array BGR) с наложенным переведённым текстом
        """
        pass


class OutputModule(ABC):
    """Интерфейс модуля вывода результата.
    
    Реализации должны отображать или сохранять финальное изображение с переводом.
    """
    
    @abstractmethod
    def show(self, image, window_rect: Rect | None):
        """Отображает или сохраняет финальное изображение.
        
        Args:
            image: Изображение с наложенным переводом (numpy array BGR)
            window_rect: Прямоугольник окна для позиционирования (опционально)
        """
        pass

    def show_loading(self, window_rect: Rect | None):
        """Показывает индикатор загрузки (опционально).
        
        Вызывается до начала обработки для информирования пользователя.
        Реализация необязательна - базовый класс предоставляет пустую реализацию.
        
        Args:
            window_rect: Прямоугольник окна для позиционирования индикатора
        """
        pass
