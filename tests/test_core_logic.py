from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from common.models import OCRResult, Rect, Screenshot, TextElement
from common.translation import (
    MarkedTextCodec,
    TranslationBatchResult,
    TranslationItem,
    TranslationStatus,
    normalize_translation_result,
)
from core.config_loader import load_config_json
from core.config_schema import ConfigValidationError
from modules.layout.dummy import DummyLayout
from modules.screenshot.dxcam_utils import dxcam_frame_to_bgr
from modules.text_grouping.spatial import SpatialTextGrouping
from modules.translation.ollama_translate import OllamaTranslator


def screenshot(width: int = 300, height: int = 120) -> Screenshot:
    return Screenshot(
        image=np.zeros((height, width, 3), dtype=np.uint8),
        width=width,
        height=height,
        scale=1.0,
        window_rect=Rect(0, 0, width, height),
    )


class SpatialGroupingTests(unittest.TestCase):
    def test_words_are_joined_with_punctuation(self) -> None:
        elements = [
            TextElement("Hello", Rect(10, 10, 40, 16), 0.9, "word"),
            TextElement(",", Rect(51, 10, 5, 16), 0.9, "word"),
            TextElement("world", Rect(60, 10, 45, 16), 0.9, "word"),
        ]
        result = SpatialTextGrouping(enable_paragraph_merge=False).group(
            screenshot(), OCRResult(elements, "")
        )
        self.assertEqual([element.text for element in result.elements], ["Hello, world"])
        self.assertEqual(result.elements[0].line_bboxes, [Rect(10, 10, 95, 16)])

    def test_invalid_and_empty_elements_are_removed(self) -> None:
        elements = [
            TextElement("", Rect(0, 0, 10, 10), 1.0, "word"),
            TextElement("text", Rect(0, 0, 0, 10), 1.0, "word"),
        ]
        result = SpatialTextGrouping().group(screenshot(), OCRResult(elements, ""))
        self.assertEqual(result, OCRResult([], ""))


class LayoutTests(unittest.TestCase):
    def test_long_text_wraps_without_losing_characters(self) -> None:
        source = "A very long translated sentence"
        element = TextElement(source, Rect(0, 0, 55, 80), 1.0, "line")
        result = DummyLayout(font_path=None, padding_x=2, padding_y=2).calculate(
            screenshot(), OCRResult([element], source), [source]
        )
        self.assertEqual("".join(result[0].text.split()), "".join(source.split()))
        self.assertGreater(result[0].font_size, 0)


class DxcamColorTests(unittest.TestCase):
    def test_rgb_dxcam_frame_is_converted_to_bgr(self) -> None:
        frame_rgb = np.array([[[10, 20, 30], [40, 50, 60]]], dtype=np.uint8)

        result = dxcam_frame_to_bgr(frame_rgb, "RGB")

        np.testing.assert_array_equal(
            result,
            np.array([[[30, 20, 10], [60, 50, 40]]], dtype=np.uint8),
        )

    def test_bgr_dxcam_frame_is_preserved_and_detached(self) -> None:
        frame_bgr = np.array([[[30, 20, 10]]], dtype=np.uint8)

        result = dxcam_frame_to_bgr(frame_bgr, "BGR")
        frame_bgr[0, 0] = [1, 2, 3]

        np.testing.assert_array_equal(
            result, np.array([[[30, 20, 10]]], dtype=np.uint8)
        )


class MarkerTests(unittest.TestCase):
    def test_markers_are_parsed_at_start_and_after_crlf(self) -> None:
        parsed = MarkedTextCodec.split("1_. Первый\r\n2_. Второй", count=2)
        self.assertTrue(parsed.is_complete)
        self.assertEqual(parsed.parts, {1: "Первый", 2: "Второй"})

    def test_parser_reports_duplicate_missing_and_out_of_range(self) -> None:
        parsed = MarkedTextCodec.split(
            "1_. first\n1_. duplicate\n4_. extra", count=2
        )
        self.assertEqual(parsed.parts[1], "first")
        self.assertEqual(parsed.missing, (2,))
        self.assertEqual(parsed.duplicates, (1,))
        self.assertEqual(parsed.out_of_range, (4,))

    def test_ollama_compatibility_alias_uses_common_parser(self) -> None:
        self.assertEqual(
            OllamaTranslator._split_by_markers("1_. one\n2_. two", count=2),
            {1: "one", 2: "two"},
        )


class TranslationResultTests(unittest.TestCase):
    def test_legacy_short_list_is_aligned_with_sources(self) -> None:
        result = normalize_translation_result(["uno"], ["one", "two"], backend="test")
        self.assertEqual(result.texts, ["uno", "two"])
        self.assertEqual(result.items[1].status, TranslationStatus.FALLBACK)

    def test_duplicate_and_invalid_indices_do_not_shift_text(self) -> None:
        raw = TranslationBatchResult(
            items=[
                TranslationItem(1, "two", "dos"),
                TranslationItem(1, "two", "duplicate"),
                TranslationItem(5, "extra", "extra"),
            ],
            backend="test",
        )
        result = normalize_translation_result(raw, ["one", "two"], backend="test")
        self.assertEqual(result.texts, ["one", "dos"])
        self.assertEqual(result.items[0].status, TranslationStatus.FALLBACK)
        self.assertTrue(result.warnings)


class ConfigLoaderTests(unittest.TestCase):
    def _write(self, directory: str, data) -> Path:
        path = Path(directory) / "config.json"
        if isinstance(data, str):
            path.write_text(data, encoding="utf-8")
        else:
            path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def test_known_overrides_apply_with_current_schema(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = self._write(
                directory, {"schema_version": 1, "target_lang": "de", "// note": "ignored"}
            )
            config = load_config_json(path)
        self.assertEqual(config.target_lang, "de")
        self.assertEqual(config.schema_version, 1)

    def test_invalid_json_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = self._write(directory, "{")
            with self.assertRaises(ConfigValidationError):
                load_config_json(path)

    def test_unknown_key_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = self._write(directory, {"schema_version": 1, "target_lnag": "de"})
            with self.assertRaisesRegex(ConfigValidationError, "target_lnag"):
                load_config_json(path)

    def test_wrong_type_and_range_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            wrong_type = self._write(
                directory, {"schema_version": 1, "use_gpu_ocr": "yes"}
            )
            with self.assertRaises(ConfigValidationError):
                load_config_json(wrong_type)
            wrong_range = self._write(
                directory,
                {"schema_version": 1, "autowrap_multiline_font_scale": 2.0},
            )
            with self.assertRaises(ConfigValidationError):
                load_config_json(wrong_range)

    def test_yandex_secrets_can_come_from_environment(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = self._write(
                directory,
                {
                    "schema_version": 1,
                    "translation_backend": "yandex",
                    "yandex_translate_folder_id": "folder",
                },
            )
            config = load_config_json(
                path, environ={"OCR_OVERLAY_YANDEX_API_KEY": "secret"}
            )
        self.assertEqual(config.yandex_translate_api_key, "secret")

    def test_unsupported_schema_version_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = self._write(directory, {"schema_version": 99})
            with self.assertRaises(ConfigValidationError):
                load_config_json(path)


if __name__ == "__main__":
    unittest.main()

