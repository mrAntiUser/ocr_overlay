"""Entry point for the OCR overlay preview."""
import sys
from core.config import AppConfig
from core.hotkeys import HotkeyManager
from core.module_manager import build_app_controller
from core import window_manager


def main():
    config = AppConfig()
    controller = build_app_controller(config)
    hotkeys = HotkeyManager()

    def on_trigger():
        hwnd = window_manager.find_window_by_exe(
            exe_name=config.target_exe,
            title_hint=config.window_title_hint,
        )
        if hwnd is None:
            print(
                f"Window for '{config.target_exe}' not found. "
                "Open the app and try again."
            )
            return

        try:
            controller.process(hwnd)
            print("Captured and displayed frame.")
        except Exception as exc:  # noqa: BLE001
            print(f"Failed to capture: {exc}", file=sys.stderr)

    hotkeys.register(config.hotkey, on_trigger)
    print(f"Hotkey '{config.hotkey}' registered. Press it to capture.")
    print("Press Ctrl+C in this console to quit.")
    hotkeys.run_forever()


if __name__ == "__main__":
    main()

