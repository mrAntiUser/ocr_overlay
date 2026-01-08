"""Обнаружение окон и работа с активным окном.

Этот модуль предоставляет функции для поиска окон по имени процесса,
заголовку и получения активного окна в Windows.
"""
import ctypes
import psutil
import pywintypes
import win32gui
import win32process


def get_active_window() -> int:
    """Возвращает дескриптор активного (находящегося в фокусе) окна.
    
    Returns:
        Дескриптор окна (HWND) или 0, если окно не найдено
    """
    return win32gui.GetForegroundWindow()


def _matches_window(hwnd: int, exe_name: str, title_hint: str | None) -> bool:
    """Проверяет, соответствует ли окно заданным критериям.
    
    Args:
        hwnd: Дескриптор окна для проверки
        exe_name: Имя исполняемого файла процесса (например, "notepad.exe")
        title_hint: Подстрока в заголовке окна (опционально)
    
    Returns:
        True, если окно видимо, принадлежит указанному процессу и (если указан)
        содержит подстроку в заголовке
    """
    # Проверяем видимость окна
    if not win32gui.IsWindowVisible(hwnd):
        return False

    # Получаем PID процесса, которому принадлежит окно
    _, pid = win32process.GetWindowThreadProcessId(hwnd)
    try:
        process = psutil.Process(pid)
        # Сравниваем имя процесса (без учёта регистра)
        if process.name().lower() != exe_name.lower():
            return False
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        # Если процесс недоступен или не существует, пропускаем
        return False

    # Если указан заголовок, проверяем его
    if title_hint:
        title = win32gui.GetWindowText(hwnd)
        if title_hint.lower() not in title.lower():
            return False

    return True


def find_window_by_exe(exe_name: str, title_hint: str | None = None) -> int | None:
    """Находит первое видимое окно верхнего уровня, принадлежащее указанному процессу.
    
    Перебирает все окна в системе и возвращает первое, соответствующее критериям.
    
    Args:
        exe_name: Имя исполняемого файла процесса (например, "notepad.exe")
        title_hint: Подстрока в заголовке окна для уточнения выбора (опционально)
    
    Returns:
        Дескриптор окна (HWND) или None, если окно не найдено
    """
    found = {"hwnd": None}

    def _enum(hwnd, _):
        """Callback для перечисления окон."""
        if _matches_window(hwnd, exe_name, title_hint):
            found["hwnd"] = hwnd
            return False  # Останавливаем перечисление
        return True  # Продолжаем перечисление

    try:
        win32gui.EnumWindows(_enum, None)
    except pywintypes.error as exc:
        # Корректно обрабатываем ошибки перечисления (например, проблемы с временными окнами)
        return None
    return found["hwnd"]


# --- Alternative finder mirroring the provided logic ---
_GetWindowText = ctypes.windll.user32.GetWindowTextW
_GetWindowTextLength = ctypes.windll.user32.GetWindowTextLengthW
_IsWindowVisible = ctypes.windll.user32.IsWindowVisible


def _get_pids_by_name(process_name: str) -> list[int]:
    """Находит все PID процессов, имя которых содержит указанную подстроку.
    
    Args:
        process_name: Подстрока для поиска в имени процесса (без учёта регистра)
    
    Returns:
        Список PID процессов, соответствующих критерию
    """
    if not process_name:
        return []
    name = process_name.lower()
    return [p.pid for p in psutil.process_iter() if name in p.name().lower()]


def _get_hwnds_for_pid(pid: int) -> list[int]:
    """Находит все дескрипторы окон (HWND) для указанного PID процесса.
    
    Args:
        pid: PID процесса для поиска окон
    
    Returns:
        Список дескрипторов окон (HWND), принадлежащих процессу
    """
    hwnds: list[int] = []

    def callback(hwnd, _hwnds):
        """Callback для перечисления окон."""
        _, found_pid = win32process.GetWindowThreadProcessId(hwnd)
        if pid == found_pid:
            _hwnds.append(hwnd)
        return True

    win32gui.EnumWindows(callback, hwnds)
    return hwnds


def find_window_by_process_name(process_name: str) -> int | None:
    """Находит первое видимое окно для любого процесса, имя которого содержит process_name.
    
    Поиск выполняется без учёта регистра. Перебирает все процессы, имена которых содержат
    указанную подстроку, и возвращает первое видимое окно.
    
    Args:
        process_name: Подстрока для поиска в имени процесса (без учёта регистра)
                     Например, "chrome" найдёт окна процесса "chrome.exe"
    
    Returns:
        Дескриптор окна (HWND) или None, если окно не найдено
    """
    for pid in _get_pids_by_name(process_name):
        for hwnd in _get_hwnds_for_pid(pid):
            if _IsWindowVisible(hwnd):
                return hwnd
    return None
