"""Output module that saves the image to disk instead of showing a window."""
import os
from datetime import datetime

import cv2

from core.logger import get_logger
from common.interfaces import OutputModule


class FileOutput(OutputModule):
    def __init__(self, directory: str = "outputs"):
        self.directory = directory
        os.makedirs(self.directory, exist_ok=True)

    def show(self, image, window_rect=None):
        log = get_logger()
        if image is None:
            log.warn("output", "No image to save.")
            return
        ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
        path = os.path.join(self.directory, f"frame_{ts}.png")
        try:
            cv2.imwrite(path, image)
            log.info("output", f"Saved image to {path}")
        except Exception as exc:  # noqa: BLE001
            log.error("output", f"Failed to save image: {exc}")

    def show_loading(self, window_rect=None):
        # No-op for file output.
        pass

