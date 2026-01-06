"""Простой логгер для всего проекта с временными метками, компонентом и уровнем.

Намеренно упрощённый (без конфигурации stdlib logging) для обеспечения
единообразного форматирования во всём приложении и лёгкого переиспользования в модулях.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import sys
from typing import Literal

# Тип для уровней логирования
# "err" — специальный уровень для сообщений, которые должны выводиться всегда (без фильтрации).
LogLevel = Literal["debug", "info", "warn", "error", "err"]

# Сопоставление уровней логирования с числовыми значениями (для сравнения)
_LEVEL_TO_NUM: dict[str, int] = {
    "debug": 10,    # Самый детальный уровень
    "info": 20,     # Обычная информация
    "warn": 30,     # Предупреждения
    "warning": 30,  # Альтернативное название для warn
    "error": 40,    # Ошибки
    "err": 40,      # Alias для error (используется в Logger.err, но там без фильтрации)
}


def _ts() -> str:
    """Генерирует временную метку в формате HH:MM:SS.mmm.
    
    Returns:
        Строка с временной меткой, например "14:30:45.123"
    """
    return datetime.now().strftime("%H:%M:%S.%f")[:-3]


@dataclass
class Logger:
    """Простой логгер с поддержкой уровней логирования.
    
    Формат вывода: [ВРЕМЯ] [КОМПОНЕНТ] [УРОВЕНЬ] сообщение
    Пример: [14:30:45.123] [app] [INFO] Capture done: 1920x1080
    """
    level: str = "info"

    def set_level(self, level: str) -> None:
        """Устанавливает уровень логирования.
        
        Args:
            level: Уровень логирования ("debug", "info", "warn", "error")
        """
        self.level = (level or "info").lower().strip()

    def _enabled(self, level: str) -> bool:
        """Проверяет, включён ли указанный уровень логирования.
        
        Args:
            level: Уровень для проверки
        
        Returns:
            True, если сообщения этого уровня должны выводиться
        """
        cur = _LEVEL_TO_NUM.get(self.level, 20)
        lvl = _LEVEL_TO_NUM.get(level, 20)
        return lvl >= cur

    def log(self, component: str, message: str, *, level: LogLevel = "info") -> None:
        """Выводит сообщение в лог с указанным уровнем.
        
        Args:
            component: Имя компонента/модуля (например, "app", "ocr", "translator")
            message: Текст сообщения
            level: Уровень логирования (по умолчанию "info")
        """
        level_norm = (level or "info").lower()
        # Пропускаем сообщения, если уровень ниже текущего
        if not self._enabled(level_norm):
            return

        # Normalize tag: keep "ERR" distinct from "ERROR" in output
        lvl_tag = "ERR" if level_norm == "err" else level_norm.upper()
        comp = component or "app"
        line = f"[{_ts()}] [{comp}] [{lvl_tag}] {message}"

        # Ошибки выводятся в stderr, остальное - в stdout
        stream = sys.stderr if level_norm in ("error", "err") else sys.stdout
        print(line, file=stream, flush=True)

    def debug(self, component: str, message: str) -> None:
        """Выводит отладочное сообщение.
        
        Args:
            component: Имя компонента
            message: Текст сообщения
        """
        self.log(component, message, level="debug")

    def info(self, component: str, message: str) -> None:
        """Выводит информационное сообщение.
        
        Args:
            component: Имя компонента
            message: Текст сообщения
        """
        self.log(component, message, level="info")

    def warn(self, component: str, message: str) -> None:
        """Выводит предупреждение.
        
        Args:
            component: Имя компонента
            message: Текст сообщения
        """
        self.log(component, message, level="warn")

    def error(self, component: str, message: str) -> None:
        """Выводит сообщение об ошибке.
        
        Args:
            component: Имя компонента
            message: Текст сообщения
        """
        self.log(component, message, level="error")

    def err(self, component: str, message: str) -> None:
        """Выводит сообщение уровня ERR и делает это всегда (без фильтрации по log_level).

        Используется для сообщений из except-секций: пайплайн не прерываем,
        но ошибку хотим видеть всегда, даже если log_level="error".
        """
        comp = component or "app"
        line = f"[{_ts()}] [{comp}] [ERR] {message}"
        print(line, file=sys.stderr, flush=True)


_GLOBAL_LOGGER = Logger(level="info")


def get_logger() -> Logger:
    return _GLOBAL_LOGGER


def set_level(level: str) -> None:
    _GLOBAL_LOGGER.set_level(level)


def log(component: str, message: str, *, level: LogLevel = "info") -> None:
    _GLOBAL_LOGGER.log(component, message, level=level)


def err(component: str, message: str) -> None:
    """Глобальный helper для ERR (всегда печатает)."""
    _GLOBAL_LOGGER.err(component, message)





