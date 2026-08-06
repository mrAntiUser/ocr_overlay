from __future__ import annotations

import unittest
from unittest.mock import patch

from common.pipeline import PipelineMode, PipelineResult
from common.translation import TranslationStatus
from test_pipeline import Output, make_controller, make_screenshot


class PipelineResultTests(unittest.TestCase):
    def test_translation_pipeline_returns_artifacts_and_timings(self) -> None:
        result = make_controller(output=Output()).process_screenshot(make_screenshot())

        self.assertIsInstance(result, PipelineResult)
        self.assertEqual(result.mode, PipelineMode.TRANSLATE)
        self.assertEqual(result.translation.texts, ["привет"])
        self.assertEqual(
            result.translation.items[0].status, TranslationStatus.SUCCESS
        )
        self.assertEqual(len(result.layouts), 1)
        self.assertIsNotNone(result.rendered_image)
        self.assertIn("ocr", result.timings.stages)
        self.assertIn("render", result.timings.stages)
        self.assertGreaterEqual(result.timings.total_s, 0.0)

    def test_copy_pipeline_uses_same_result_contract(self) -> None:
        controller = make_controller(output=Output())
        with patch("core.app_controller.copy_text"):
            result = controller.process_screenshot_copy(make_screenshot())

        self.assertIsInstance(result, PipelineResult)
        self.assertEqual(result.mode, PipelineMode.COPY_TEXT)
        self.assertEqual(result.copied_text, "hello")
        self.assertIsNone(result.translation)
        self.assertIsNone(result.rendered_image)
        self.assertIn("clipboard", result.timings.stages)


if __name__ == "__main__":
    unittest.main()
