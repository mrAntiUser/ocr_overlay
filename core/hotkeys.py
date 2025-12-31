
"""Hotkey registration and handling."""
import keyboard


class HotkeyManager:
    """Small wrapper around keyboard to register global hotkeys."""

    def __init__(self):
        self._handlers = []

    def register(self, hotkey: str, callback):
        """Register a global hotkey."""
        handle = keyboard.add_hotkey(hotkey, callback)
        self._handlers.append(handle)

    def run_forever(self):
        """Block the main thread to keep hotkeys alive."""
        try:
            while True:
                keyboard.wait()
        except KeyboardInterrupt:
            return
