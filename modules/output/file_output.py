"""Модуль вывода, сохраняющий изображение на диск вместо отображения в окне.

Этот модуль сохраняет результат обработки (изображение с наложенным переводом)
в файлы PNG в указанной директории. Полезно для сохранения результатов или отладки.
"""
import os
from datetime import datetime

import cv2

from core.logger import get_logger
from common.interfaces import OutputModule


class FileOutput(OutputModule):
    """Модуль вывода, сохраняющий изображения в файлы на диск.
    
    Сохраняет каждое изображение в отдельный файл PNG с временной меткой в имени.
    Файлы сохраняются в указанной директории (по умолчанию "outputs/").
    
    Формат имени файла: frame_YYYYMMDD_HHMMSS_mmm.png
    """
    
    def __init__(self, directory: str = "outputs"):
        """Инициализирует модуль вывода в файлы.
        
        Args:
            directory: Путь к директории для сохранения файлов (по умолчанию "outputs")
                      Директория создаётся автоматически, если не существует
        """
        self.directory = directory
        os.makedirs(self.directory, exist_ok=True)

    def show(self, image, window_rect=None):
        """Сохраняет изображение в файл PNG на диск.
        
        Args:
            image: Изображение для сохранения (numpy array BGR)
            window_rect: Прямоугольник окна для позиционирования (игнорируется)
        
        Примечание:
            Имя файла генерируется на основе текущего времени для уникальности.
            При ошибке сохранения логируется сообщение, но исключение не выбрасывается.
        """
        log = get_logger()
        if image is None:
            log.warn("output", "No image to save.")
            return
        # Генерируем временную метку для уникального имени файла
        ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
        path = os.path.join(self.directory, f"frame_{ts}.png")
        try:
            cv2.imwrite(path, image)
            log.info("output", f"Saved image to {path}")
        except Exception as exc:  # noqa: BLE001
            log.error("output", f"Failed to save image: {exc}")

    def show_loading(self, window_rect=None):
        """Показывает индикатор загрузки (не реализовано для файлового вывода).
        
        Для файлового вывода индикатор загрузки не нужен, так как изображение
        сохраняется только после завершения обработки.
        
        Args:
            window_rect: Прямоугольник окна для позиционирования (игнорируется)
        """
        pass

