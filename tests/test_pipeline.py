from __future__ import annotations

import threading
import unittest
from unittest.mock import patch

import numpy as np

from common.models import OCRResult, Rect, Screenshot, TextElement, TextLayout
from core.app_controller import AppController
from core.cancellation import CancellationToken


class Capture:
    def __init__(self, shot: Screenshot) -> None:
        self.shot = shot

    def capture(self, window_handle: int) -> Screenshot:
        return self.shot


class OCR:
    def recognize(self, shot: Screenshot) -> OCRResult:
        element = TextElement("hello", Rect(4, 5, 50, 20), 1.0, "line")
        return OCRResult([element], "hello")


class SlowOCR:
    def __init__(self, release: threading.Event) -> None:
        self.release = release

    def recognize(self, shot: Screenshot) -> OCRResult:
        self.release.wait(timeout=2.0)
        return OCR().recognize(shot)


class Grouping:
    def group(self, shot: Screenshot, result: OCRResult) -> OCRResult:
        return result


class ShortTranslator:
    def translate_batch(self, texts, source_lang, target_lang):
        return []


class Translator:
    def translate_batch(self, texts, source_lang, target_lang):
        return ["привет" for _ in texts]


class Layout:
    def __init__(self) -> None:
        self.translations = None

    def calculate(self, shot, result, translations):
        self.translations = translations
        return [TextLayout(translations[0], result.elements[0].bbox, 12.0)]


class Renderer:
    def render(self, shot, layouts):
        return shot.image.copy()


class Output:
    cancel_requested = False

    def __init__(self) -> None:
        self.loading = False
        self.image = None
        self.closed = False

    def show_loading(self, rect):
        self.loading = True

    def show(self, image, rect):
        self.image = image

    def show_message(self, text, rect, auto_close_s=0.0):
        self.message = text

    def close(self, wait_s=1.0, reset=True):
        self.closed = True


def make_screenshot() -> Screenshot:
    return Screenshot(
        np.zeros((40, 80, 3), dtype=np.uint8),
        80,
        40,
        1.0,
        Rect(10, 20, 80, 40),
    )


def make_controller(*, ocr=None, translator=None, layout=None, output=None, **timeouts):
    shot = make_screenshot()
    return AppController(
        screenshot=Capture(shot),
        ocr=ocr or OCR(),
        text_grouping=Grouping(),
        translator=translator or Translator(),
        layout=layout or Layout(),
        renderer=Renderer(),
        output=output or Output(),
        **timeouts,
    )


class PipelineTests(unittest.TestCase):
    def test_full_pipeline_runs_without_external_services(self) -> None:
        output = Output()
        layout = Layout()
        controller = make_controller(output=output, layout=layout)
        self.assertTrue(controller.process(123))
        self.assertTrue(output.loading)
        self.assertIsNotNone(output.image)
        self.assertEqual(layout.translations, ["привет"])

    def test_missing_translations_are_padded_with_ocr_text(self) -> None:
        layout = Layout()
        controller = make_controller(translator=ShortTranslator(), layout=layout)
        self.assertTrue(controller.process_screenshot(make_screenshot()))
        self.assertEqual(layout.translations, ["hello"])

    def test_copy_pipeline_uses_grouped_text(self) -> None:
        output = Output()
        controller = make_controller(output=output)
        with patch("core.app_controller.copy_text") as copy:
            self.assertTrue(controller.process_screenshot_copy(make_screenshot()))
        copy.assert_called_once_with("hello")
        self.assertEqual(output.message, "copied")

    def test_ocr_timeout_cancels_and_closes_loading_output(self) -> None:
        release = threading.Event()
        output = Output()
        token = CancellationToken()
        controller = make_controller(
            ocr=SlowOCR(release), output=output, ocr_timeout_s=0.05
        )
        try:
            self.assertFalse(controller.process_screenshot(make_screenshot(), token=token))
            self.assertTrue(token.is_cancelled)
            self.assertTrue(output.closed)
            self.assertTrue(controller.has_active_operations)
        finally:
            release.set()


if __name__ == "__main__":
    unittest.main()
