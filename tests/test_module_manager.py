from __future__ import annotations

import unittest

from common.translation import TranslationBatchResult
from core.config import AppConfig
from core.module_manager import available_backends, build_backend


class ModuleRegistryTests(unittest.TestCase):
    def test_expected_backend_categories_are_registered(self) -> None:
        self.assertIn("paddleocr", available_backends("ocr"))
        self.assertIn("ollama", available_backends("translation"))
        self.assertEqual(available_backends("layout"), ("dummy", "linefit"))

    def test_unknown_backend_error_lists_available_values(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "доступно"):
            build_backend("translation", "missing", AppConfig())

    def test_legacy_dummy_translator_is_automatically_structured(self) -> None:
        translator = build_backend("translation", "dummy", AppConfig())
        result = translator.translate_batch(["hello"], "en", "ru")
        self.assertIsInstance(result, TranslationBatchResult)
        self.assertEqual(result.texts, ["hello"])


if __name__ == "__main__":
    unittest.main()
