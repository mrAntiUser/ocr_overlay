"""Output module that shows the image in an OpenCV window."""
import threading
import time

import cv2

from core.logger import get_logger
from common.interfaces import OutputModule


class OpenCVOutput(OutputModule):
    def __init__(self, window_title: str = "OCR Overlay"):
        self.window_title = window_title
        try:
            cv2.startWindowThread()
        except Exception:
            pass
        cv2.namedWindow(self.window_title, cv2.WINDOW_NORMAL)

        # Background thread to pump OpenCV UI events so window stays responsive.
        self._running = True
        self._pump_thread = threading.Thread(target=self._pump, daemon=True)
        self._pump_thread.start()

    def _pump(self):
        while self._running:
            try:
                cv2.waitKey(10)
            except Exception:
                pass
            time.sleep(0.01)

    def show(self, image):
        if image is None:
            return
        try:
            cv2.imshow(self.window_title, image)
        except Exception as exc:  # noqa: BLE001
            get_logger().warn("output", f"OpenCV show failed: {exc}")

    def close(self):
        self._running = False
        try:
            cv2.destroyAllWindows()
        except Exception:
            pass


