"""Basic renderer that draws a marker to prove overlay works."""
import cv2
import numpy as np

from common.interfaces import RenderModule
from common.models import Screenshot


class BasicRenderer(RenderModule):
    def render(self, screenshot: Screenshot, layouts):
        # Draw a simple red circle to make sure we see the updated frame.
        if screenshot.image is None:
            return None

        img = screenshot.image.copy()
        h, w = img.shape[:2]
        center = (w // 2, h // 2)
        cv2.circle(img, center, radius=min(w, h) // 20, color=(0, 0, 255), thickness=4)
        cv2.rectangle(img, (10, 10), (110, 60), (0, 255, 0), thickness=3)
        cv2.putText(
            img,
            "overlay",
            (20, 50),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.0,
            (255, 255, 255),
            2,
            lineType=cv2.LINE_AA,
        )
        return img

