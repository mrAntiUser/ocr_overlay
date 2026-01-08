"""Модуль вывода, отображающий изображение в окне OpenCV.

Этот модуль использует OpenCV для отображения результата обработки в отдельном окне.
Полезен для отладки или когда нужно просмотреть результат в стандартном окне OpenCV.
"""
import threading
import time

import cv2

from core.logger import get_logger
from common.interfaces import OutputModule


class OpenCVOutput(OutputModule):
    """Модуль вывода, отображающий изображение в окне OpenCV.
    
    Использует OpenCV для создания окна и отображения изображения.
    Фоновый поток обрабатывает события UI, чтобы окно оставалось отзывчивым.
    """
    
    def __init__(self, window_title: str = "OCR Overlay"):
        """Инициализирует модуль вывода OpenCV.
        
        Args:
            window_title: Заголовок окна OpenCV (по умолчанию "OCR Overlay")
        
        Примечание:
            Создаёт фоновый поток для обработки событий UI OpenCV,
            чтобы окно оставалось отзывчивым и не зависало.
        """
        self.window_title = window_title
        try:
            cv2.startWindowThread()
        except Exception:
            pass
        cv2.namedWindow(self.window_title, cv2.WINDOW_NORMAL)

        # Фоновый поток для обработки событий UI OpenCV, чтобы окно оставалось отзывчивым
        self._running = True
        self._pump_thread = threading.Thread(target=self._pump, daemon=True)
        self._pump_thread.start()

    def _pump(self):
        """Обрабатывает события UI OpenCV в фоновом потоке.
        
        Вызывает cv2.waitKey периодически, чтобы окно OpenCV оставалось отзывчивым
        и обрабатывало события (обновление окна, закрытие и т.д.).
        """
        while self._running:
            try:
                cv2.waitKey(10)
            except Exception:
                pass
            time.sleep(0.01)

    def show(self, image, window_rect=None):
        """Отображает изображение в окне OpenCV.
        
        Args:
            image: Изображение для отображения (numpy array BGR)
            window_rect: Прямоугольник окна для позиционирования (игнорируется для OpenCV)
        
        Примечание:
            При ошибке отображения логируется сообщение, но исключение не выбрасывается.
        """
        if image is None:
            return
        try:
            cv2.imshow(self.window_title, image)
        except Exception as exc:  # noqa: BLE001
            get_logger().err("output", f"OpenCV show failed: {exc}")

    def close(self):
        """Закрывает окно OpenCV и останавливает фоновый поток.
        
        Вызывается для корректного завершения работы модуля.
        """
        self._running = False
        try:
            cv2.destroyAllWindows()
        except Exception:
            pass


