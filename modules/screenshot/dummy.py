"""Заглушка модуля захвата скриншотов.

Этот модуль возвращает пустой скриншот без реального захвата.
Используется для тестирования или когда захват не требуется.
"""
from common.interfaces import ScreenshotModule
from common.models import Screenshot, Rect


class DummyScreenshot(ScreenshotModule):
    """Заглушка модуля захвата скриншотов, возвращающая пустой скриншот.
    
    Используется для:
    - Тестирования других компонентов без реального захвата экрана
    - Отладки, когда нужно проверить работу без захвата
    - Случаев, когда захват не требуется
    """
    
    def capture(self, window_handle: int) -> Screenshot:
        """Возвращает пустой скриншот без реального захвата.
        
        Args:
            window_handle: Дескриптор окна для "захвата" (игнорируется)
        
        Returns:
            Screenshot с пустым изображением (None) и нулевыми размерами
        """
        return Screenshot(
            image=None,
            width=0,
            height=0,
            scale=1.0,
            window_rect=Rect(0, 0, 0, 0)
        )
