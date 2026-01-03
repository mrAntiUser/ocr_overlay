"""Simple project-wide logger with timestamp, component and level.

We intentionally keep it lightweight (no stdlib logging config) to ensure consistent
formatting across the app and easy reuse in modules.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import sys
from typing import Literal

LogLevel = Literal["debug", "info", "warn", "error"]


_LEVEL_TO_NUM: dict[str, int] = {
    "debug": 10,
    "info": 20,
    "warn": 30,
    "warning": 30,
    "error": 40,
}


def _ts() -> str:
    # Match existing app format: HH:MM:SS.mmm
    return datetime.now().strftime("%H:%M:%S.%f")[:-3]


@dataclass
class Logger:
    level: str = "info"

    def set_level(self, level: str) -> None:
        self.level = (level or "info").lower().strip()

    def _enabled(self, level: str) -> bool:
        cur = _LEVEL_TO_NUM.get(self.level, 20)
        lvl = _LEVEL_TO_NUM.get(level, 20)
        return lvl >= cur

    def log(self, component: str, message: str, *, level: LogLevel = "info") -> None:
        level_norm = (level or "info").lower()
        if not self._enabled(level_norm):
            return

        lvl_tag = level_norm.upper()
        comp = component or "app"
        line = f"[{_ts()}] [{comp}] [{lvl_tag}] {message}"

        stream = sys.stderr if level_norm in ("error",) else sys.stdout
        print(line, file=stream, flush=True)

    def debug(self, component: str, message: str) -> None:
        self.log(component, message, level="debug")

    def info(self, component: str, message: str) -> None:
        self.log(component, message, level="info")

    def warn(self, component: str, message: str) -> None:
        self.log(component, message, level="warn")

    def error(self, component: str, message: str) -> None:
        self.log(component, message, level="error")


_GLOBAL_LOGGER = Logger(level="info")


def get_logger() -> Logger:
    return _GLOBAL_LOGGER


def set_level(level: str) -> None:
    _GLOBAL_LOGGER.set_level(level)


def log(component: str, message: str, *, level: LogLevel = "info") -> None:
    _GLOBAL_LOGGER.log(component, message, level=level)





