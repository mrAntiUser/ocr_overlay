
"""Window discovery and active window handling."""
import psutil
import win32con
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

    win32gui.EnumWindows(lambda hwnd, _: _enum(hwnd, _), None)
    return found["hwnd"]
