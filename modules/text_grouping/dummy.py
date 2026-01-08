"""Заглушка модуля группировки текста.

Этот модуль возвращает результат OCR без изменений, без группировки элементов.
Используется для тестирования или когда группировка не требуется.
"""

from common.interfaces import TextGroupingModule
from common.models import OCRResult, Screenshot


class DummyTextGrouping(TextGroupingModule):
    """Заглушка модуля группировки текста, возвращающая результат OCR без изменений.
    
    Используется для:
    - Тестирования других компонентов без группировки текста
    - Отладки, когда нужно проверить работу без группировки
    - Случаев, когда группировка не требуется (каждый элемент OCR обрабатывается отдельно)
    """

    def group(self, screenshot: Screenshot, ocr_result: OCRResult) -> OCRResult:
        """Возвращает результат OCR без группировки.
        
        Args:
            screenshot: Исходный скриншот (игнорируется)
            ocr_result: Результат OCR для "группировки" (возвращается без изменений)
        
        Returns:
            Тот же OCRResult без изменений
        """
        return ocr_result


