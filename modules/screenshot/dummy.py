
"""Dummy screenshot module implementation."""
from common.interfaces import ScreenshotModule
from common.models import Screenshot, Rect

class DummyScreenshot(ScreenshotModule):
    def capture(self, window_handle: int) -> Screenshot:
        return Screenshot(
            image=None,
            width=0,
            height=0,
            scale=1.0,
            window_rect=Rect(0, 0, 0, 0)
        )
