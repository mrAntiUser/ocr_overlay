"""Настройка DPI awareness процесса в Windows."""

from __future__ import annotations

import ctypes


def enable_dpi_awareness() -> bool:
    """Включить per-monitor DPI awareness до создания любых UI-окон.

    Без этой настройки Windows может виртуализировать координаты окна. Тогда
    скриншот получается в физических пикселях, а overlay позиционируется в
    логических, из-за чего изображение смещается при масштабе 125% и выше.

    Returns:
        ``True``, если режим включён или уже был установлен ранее.
    """
    try:
        # PROCESS_PER_MONITOR_DPI_AWARE доступен начиная с Windows 8.1.
        result = ctypes.windll.shcore.SetProcessDpiAwareness(2)
        # E_ACCESSDENIED здесь означает, что режим уже был задан ранее.
        return result in (0, -2147024891)
    except Exception:
        try:
            # Fallback для старых версий Windows без shcore API.
            return bool(ctypes.windll.user32.SetProcessDPIAware())
        except Exception:
            return False

