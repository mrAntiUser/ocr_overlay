"""Потокобезопасные примитивы отмены операций приложения.

Токен создаётся на один запуск pipeline и передаётся между главным потоком,
рабочим потоком и UI оверлея. Это позволяет обработчику Escape сообщить об отмене,
не обращаясь напрямую к внутреннему состоянию контроллера.
"""

from __future__ import annotations

import threading


class OperationCancelled(RuntimeError):
    """Операция остановлена по запросу пользователя или приложения."""


class StageTimeoutError(OperationCancelled):
    """Стадия pipeline превысила разрешённое время выполнения."""


class CancellationToken:
    """Потокобезопасный флаг отмены с сохранением первой причины.

    Повторный вызов :meth:`cancel` не перезаписывает исходную причину. Благодаря
    этому в лог попадёт первичное событие, например тайм-аут OCR, а не последующая
    общая отмена при закрытии приложения.
    """

    def __init__(self) -> None:
        self._event = threading.Event()
        self._lock = threading.Lock()
        self._reason = "Операция отменена"

    @property
    def is_cancelled(self) -> bool:
        """Была ли запрошена отмена."""
        return self._event.is_set()

    @property
    def reason(self) -> str:
        """Первая зафиксированная причина отмены."""
        with self._lock:
            return self._reason

    def cancel(self, reason: str = "Операция отменена") -> None:
        """Запросить отмену операции без блокировки рабочего потока."""
        with self._lock:
            if not self._event.is_set():
                self._reason = reason
            self._event.set()

    def raise_if_cancelled(self) -> None:
        """Прервать текущую стадию в ближайшей точке проверки токена."""
        if self._event.is_set():
            raise OperationCancelled(self.reason)

