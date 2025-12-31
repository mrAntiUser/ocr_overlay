"""Output module that saves the image to disk instead of showing a window."""
import os
from datetime import datetime

import cv2

from common.interfaces import OutputModule


class FileOutput(OutputModule):
    def __init__(self, directory: str = "outputs"):
        self.directory = directory
        os.makedirs(self.directory, exist_ok=True)

    def show(self, image, window_rect=None):
        if image is None:
            print("[output] No image to save.", flush=True)
            return
        ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
        path = os.path.join(self.directory, f"frame_{ts}.png")
        try:
            cv2.imwrite(path, image)
            print(f"[output] Saved image to {path}", flush=True)
        except Exception as exc:  # noqa: BLE001
            print(f"[output] Failed to save image: {exc}", flush=True)

    def show_loading(self, window_rect=None):
        # No-op for file output.
        pass

