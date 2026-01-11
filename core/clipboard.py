"""Модуль работы с буфером обмена Windows.

Этот модуль предоставляет функции для копирования текста в системный буфер обмена Windows.
Используется в режиме быстрого копирования распознанного текста без перевода.

Особенности:
- Поддержка Unicode текста
- Два метода копирования: win32clipboard (основной) и tkinter (fallback)
- Обработка ошибок с fallback на альтернативный метод
"""
from __future__ import annotations


def copy_text(text: str) -> None:
    """Копирует Unicode текст в буфер обмена Windows.
    
    Использует win32clipboard (pywin32) как основной метод. Если он недоступен,
    пробует использовать tkinter как альтернативу.
    
    Args:
        text: Текст для копирования в буфер обмена. Если None, будет преобразован в пустую строку.
    
    Raises:
        RuntimeError: Если копирование не удалось (оба метода потерпели неудачу).
    
    Примечания:
        - win32clipboard требует установленного пакета pywin32
        - tkinter обычно доступен в стандартной установке Python
        - tkinter может не работать в некоторых контекстах без message loop
    """
    text = "" if text is None else str(text)
    try:
        # Основной метод: win32clipboard (pywin32)
        import win32clipboard  # type: ignore
        import win32con  # type: ignore

        win32clipboard.OpenClipboard()
        try:
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, text)
        finally:
            win32clipboard.CloseClipboard()
    except Exception as exc:  # noqa: BLE001
        # Fallback: tkinter clipboard (может не работать без message loop в некоторых контекстах)
        try:
            import tkinter as tk

            r = tk.Tk()
            r.withdraw()  # Скрываем окно tkinter
            r.clipboard_clear()
            r.clipboard_append(text)
            r.update()  # Принудительно обновляем буфер обмена
            r.destroy()
            return
        except Exception:
            raise RuntimeError(f"Failed to copy to clipboard: {exc}") from exc


