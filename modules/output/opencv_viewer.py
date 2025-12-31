"""Output module that shows the image in an OpenCV window."""
import cv2

from common.interfaces import OutputModule


class OpenCVOutput(OutputModule):
    def __init__(self, window_title: str = "OCR Overlay"):
        self.window_title = window_title
        cv2.namedWindow(self.window_title, cv2.WINDOW_NORMAL)

    def show(self, image):
        if image is None:
            return
        cv2.imshow(self.window_title, image)
        cv2.waitKey(1)

