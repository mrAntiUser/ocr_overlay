
"""Window discovery and active window handling."""
import ctypes
import psutil
import pywintypes
import win32gui
import win32process


def get_active_window() -> int:
    """Return handle of active window."""
    return win32gui.GetForegroundWindow()


def _matches_window(hwnd: int, exe_name: str, title_hint: str | None) -> bool:
    """Return True if hwnd belongs to the given exe and matches optional title hint."""
    if not win32gui.IsWindowVisible(hwnd):
        return False

    _, pid = win32process.GetWindowThreadProcessId(hwnd)
    try:
        process = psutil.Process(pid)
        if process.name().lower() != exe_name.lower():
            return False
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return False

    if title_hint:
        title = win32gui.GetWindowText(hwnd)
        if title_hint.lower() not in title.lower():
            return False

    return True


def find_window_by_exe(exe_name: str, title_hint: str | None = None) -> int | None:
    """
    Find the first top-level window handle that belongs to the given exe.

    Returns None if nothing is found.
    """
    found = {"hwnd": None}

    def _enum(hwnd, _):
        if _matches_window(hwnd, exe_name, title_hint):
            found["hwnd"] = hwnd
            return False  # stop enumeration
        return True

    try:
        win32gui.EnumWindows(_enum, None)
    except pywintypes.error as exc:
        # Gracefully handle enumeration errors (e.g., transient window issues).
        return None
    return found["hwnd"]


# --- Alternative finder mirroring the provided logic ---
_GetWindowText = ctypes.windll.user32.GetWindowTextW
_GetWindowTextLength = ctypes.windll.user32.GetWindowTextLengthW
_IsWindowVisible = ctypes.windll.user32.IsWindowVisible


def _get_pids_by_name(process_name: str) -> list[int]:
    if not process_name:
        return []
    name = process_name.lower()
    return [p.pid for p in psutil.process_iter() if name in p.name().lower()]


def _get_hwnds_for_pid(pid: int) -> list[int]:
    hwnds: list[int] = []

    def callback(hwnd, _hwnds):
        _, found_pid = win32process.GetWindowThreadProcessId(hwnd)
        if pid == found_pid:
            _hwnds.append(hwnd)
        return True

    win32gui.EnumWindows(callback, hwnds)
    return hwnds


def find_window_by_process_name(process_name: str) -> int | None:
    """
    Find first visible window for any process whose name contains process_name (case-insensitive).
    """
    for pid in _get_pids_by_name(process_name):
        for hwnd in _get_hwnds_for_pid(pid):
            if _IsWindowVisible(hwnd):
                return hwnd
    return None
