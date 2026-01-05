"""Entry point for the OCR overlay preview."""
import sys
import warnings
from pathlib import Path
import threading

# Ensure project root is on sys.path so that package imports work
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.config import AppConfig
from core.hotkeys import HotkeyManager
from core.logger import set_level, get_logger
from core.module_manager import build_app_controller
from core import window_manager
from modules.screenshot.region_selector import RegionSelector


def main():
    # Suppress noisy torch pin_memory warnings when running on CPU-only.
    warnings.filterwarnings("ignore", message=".*pin_memory.*")

    config = AppConfig()
    set_level(getattr(config, "log_level", "info"))
    log = get_logger()
    controller = build_app_controller(config)
    region_selector = RegionSelector()
    hotkeys = HotkeyManager()
    processing_lock = threading.Lock()
    is_processing = {"flag": False}

    def on_trigger():
        with processing_lock:
            if is_processing["flag"]:
                log.info("main", "Already processing, skip trigger.")
                return
            is_processing["flag"] = True

        def work():
            try:
                if getattr(config, "capture_mode", "window").lower() == "region":
                    sel = region_selector.select()
                    if sel is None:
                        log.info("main", "Region selection cancelled.")
                        return
                    from common.models import Screenshot

                    screenshot = Screenshot(
                        image=sel.image_bgr,
                        width=sel.rect.width,
                        height=sel.rect.height,
                        scale=1.0,
                        window_rect=sel.rect,
                    )
                    controller.process_screenshot(screenshot, window_handle=None)
                    log.info("main", "Captured region and displayed frame.")
                else:
                    # If target_exe is empty/None, fallback to active window.
                    if not config.target_exe:
                        hwnd = window_manager.get_active_window()
                        log.info("main", f"Using active window hwnd={hwnd}")
                    else:
                        hwnd = window_manager.find_window_by_process_name(config.target_exe)
                        if hwnd is None:
                            hwnd = window_manager.find_window_by_exe(
                                exe_name=config.target_exe,
                                title_hint=config.window_title_hint,
                            )
                    if hwnd is None:
                        log.warn("main", f"Window for '{config.target_exe}' not found. Open the app and try again.")
                        return

                    controller.process(hwnd)
                    log.info("main", "Captured and displayed frame.")
            except Exception as exc:  # noqa: BLE001
                log.error("main", f"Failed to capture: {exc}")
            finally:
                with processing_lock:
                    is_processing["flag"] = False

        threading.Thread(target=work, daemon=True).start()

    hotkeys.register(config.hotkey, on_trigger)
    log.info("main", f"Hotkey '{config.hotkey}' registered. Press it to capture.")
    log.info("main", "Press Ctrl+C in this console to quit.")
    hotkeys.run_forever()


if __name__ == "__main__":
    main()

