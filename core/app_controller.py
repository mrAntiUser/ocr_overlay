
"""Main application controller.
Orchestrates workflow between modules.
"""
import cv2
from datetime import datetime
from itertools import zip_longest
from pathlib import Path
from textwrap import wrap

from core.logger import get_logger
from common.interfaces import (
    ScreenshotModule,
    OCRModule,
    TextGroupingModule,
    TranslationModule,
    LayoutModule,
    RenderModule,
    OutputModule,
)

class AppController:
    def __init__(
        self,
        screenshot: ScreenshotModule,
        ocr: OCRModule,
        text_grouping: TextGroupingModule,
        translator: TranslationModule,
        layout: LayoutModule,
        renderer: RenderModule,
        output: OutputModule,
        debug: bool = False,
        source_lang: str | None = "en",
        target_lang: str = "ru",
    ):
        self.screenshot = screenshot
        self.ocr = ocr
        self.text_grouping = text_grouping
        self.translator = translator
        self.layout = layout
        self.renderer = renderer
        self.output = output
        self.debug = debug
        self.source_lang = source_lang
        self.target_lang = target_lang
        self._debug_dir = Path(__file__).resolve().parents[1] / ".tmp"

    def _debug_save_translation(
        self,
        *,
        ts: str,
        window_handle: int,
        source_lang: str | None,
        target_lang: str,
        original_texts: list[str],
        translated_texts: list[str],
    ) -> None:
        """
        Save original/translated texts to a debug file.

        Must never crash the pipeline.
        """
        if not self.debug:
            return
        if not original_texts and not translated_texts:
            return

        try:
            self._debug_dir.mkdir(parents=True, exist_ok=True)
            out_path = self._debug_dir / f"translation_{ts}.txt"

            src = source_lang or ""
            tgt = target_lang or ""
            translator_name = type(self.translator).__name__ if self.translator is not None else ""

            with out_path.open("w", encoding="utf-8") as f:
                f.write(f"timestamp: {ts}\n")
                f.write(f"hwnd: {window_handle}\n")
                f.write(f"translator: {translator_name}\n")
                f.write(f"source_lang: {src}\n")
                f.write(f"target_lang: {tgt}\n")
                f.write("\n")

                f.write("=== ORIGINAL ===\n")
                for i, t in enumerate(original_texts, start=1):
                    f.write(f"[{i}] {t}\n")
                f.write("\n")

                f.write("=== TRANSLATED ===\n")
                for i, t in enumerate(translated_texts, start=1):
                    f.write(f"[{i}] {t}\n")
                f.write("\n")

                f.write("=== PAIRS ===\n")
                for i, (o, tr) in enumerate(
                    zip_longest(original_texts, translated_texts, fillvalue=""),
                    start=1,
                ):
                    f.write(f"[{i}] {o}\n")
                    f.write(f" -> {tr}\n\n")
        except Exception as exc:  # noqa: BLE001
            get_logger().warn("app", f"Debug translation save failed: {exc}")

    def _debug_init_translation_file(
        self,
        *,
        ts: str,
        window_handle: int | None,
        source_lang: str | None,
        target_lang: str,
        original_texts: list[str],
    ) -> Path | None:
        """
        Create a debug translation file and write ORIGINAL section early.

        This is useful if translation hangs: we still keep the OCR/grouped text.
        Must never crash the pipeline.
        """
        if not self.debug:
            return None
        if not original_texts:
            return None

        try:
            self._debug_dir.mkdir(parents=True, exist_ok=True)
            out_path = self._debug_dir / f"translation_{ts}.txt"

            src = source_lang or ""
            tgt = target_lang or ""
            translator_name = type(self.translator).__name__ if self.translator is not None else ""

            hwnd_str = "" if window_handle is None else str(window_handle)

            with out_path.open("w", encoding="utf-8") as f:
                f.write(f"timestamp: {ts}\n")
                f.write(f"hwnd: {hwnd_str}\n")
                f.write(f"translator: {translator_name}\n")
                f.write(f"source_lang: {src}\n")
                f.write(f"target_lang: {tgt}\n")
                f.write("\n")

                f.write("=== ORIGINAL ===\n")
                for i, t in enumerate(original_texts, start=1):
                    f.write(f"[{i}] {t}\n")
                f.write("\n")

            return out_path
        except Exception as exc:  # noqa: BLE001
            get_logger().warn("app", f"Debug translation init failed: {exc}")
            return None

    def _debug_append_translation_file(
        self,
        *,
        path: Path,
        original_texts: list[str],
        translated_texts: list[str],
        error: str | None = None,
    ) -> None:
        """
        Append TRANSLATED + PAIRS sections to an existing debug translation file.

        Must never crash the pipeline.
        """
        if not self.debug:
            return
        if not translated_texts and not original_texts:
            return

        try:
            with path.open("a", encoding="utf-8") as f:
                if error:
                    f.write("=== ERROR ===\n")
                    f.write(f"{error}\n\n")

                f.write("=== TRANSLATED ===\n")
                for i, t in enumerate(translated_texts, start=1):
                    f.write(f"[{i}] {t}\n")
                f.write("\n")

                f.write("=== PAIRS ===\n")
                for i, (o, tr) in enumerate(
                    zip_longest(original_texts, translated_texts, fillvalue=""),
                    start=1,
                ):
                    f.write(f"[{i}] {o}\n")
                    f.write(f" -> {tr}\n\n")
        except Exception as exc:  # noqa: BLE001
            get_logger().warn("app", f"Debug translation append failed: {exc}")

    def process(self, window_handle: int):
        log = get_logger()
        t0 = datetime.now()
        log.info("app", f"Capturing window hwnd={window_handle} ...")
        screenshot = self.screenshot.capture(window_handle)
        t_cap = datetime.now()
        ts = t_cap.strftime("%Y%m%d_%H%M%S_%f")[:-3]
        log.info(
            "app",
            f"Capture done: {screenshot.width}x{screenshot.height}, "
            f"rect=({screenshot.window_rect.x},{screenshot.window_rect.y},"
            f"{screenshot.window_rect.width},{screenshot.window_rect.height})",
        )
        self._process_screenshot(
            screenshot=screenshot,
            window_handle=window_handle,
            t0=t0,
            t_cap=t_cap,
            ts=ts,
        )
        return

    def process_screenshot(self, screenshot, *, window_handle: int | None = None):
        """
        Process an already captured screenshot.
        Used for capture_mode='region' where we first let user select a screen rectangle.
        """
        t0 = datetime.now()
        t_cap = datetime.now()
        ts = t_cap.strftime("%Y%m%d_%H%M%S_%f")[:-3]
        self._process_screenshot(
            screenshot=screenshot,
            window_handle=window_handle,
            t0=t0,
            t_cap=t_cap,
            ts=ts,
        )

    def _process_screenshot(
        self,
        *,
        screenshot,
        window_handle: int | None,
        t0: datetime,
        t_cap: datetime,
        ts: str,
    ):
        log = get_logger()

        # In debug mode save raw capture image to .tmp for inspection.
        if self.debug:
            try:
                self._debug_dir.mkdir(parents=True, exist_ok=True)
                out_path = self._debug_dir / f"capture_{ts}.png"
                if screenshot.image is not None:
                    cv2.imwrite(str(out_path), screenshot.image)
            except Exception as exc:  # noqa: BLE001
                # Debug artifacts must never crash the pipeline.
                log.warn("app", f"Debug capture save failed: {exc}")

        # Show loading overlay immediately.
        try:
            self.output.show_loading(screenshot.window_rect)
        except Exception as exc:  # noqa: BLE001
            log.warn("app", f"Loading overlay failed: {exc}")

        log.info("app", "Running OCR ...")
        ocr_result = self.ocr.recognize(screenshot)
        t_ocr = datetime.now()
        if getattr(self.output, "cancel_requested", False):
            log.warn("app", "Cancelled during OCR.")
            return
        log.info(
            "app",
            f"OCR done: elements={len(ocr_result.elements)}, "
            f"text_len={len(ocr_result.full_text) if ocr_result.full_text else 0}",
        )

        log.info("app", "Grouping OCR blocks ...")
        grouped_ocr = self.text_grouping.group(screenshot, ocr_result)
        t_group = datetime.now()
        log.info("app", f"Grouping done: elements={len(grouped_ocr.elements)}")

        texts = [e.text for e in grouped_ocr.elements]
        if texts:
            log.info("app", "Translating ...")

        t_trans_start = datetime.now()
        debug_translation_path = self._debug_init_translation_file(
            ts=ts,
            window_handle=window_handle,
            source_lang=self.source_lang,
            target_lang=self.target_lang,
            original_texts=texts,
        )
        translation_error: str | None = None
        try:
            translations = self.translator.translate_batch(
                texts=texts,
                source_lang=self.source_lang,
                target_lang=self.target_lang,
            )
        except Exception as exc:  # noqa: BLE001
            translation_error = str(exc)
            log.warn("app", f"Translation failed, fallback to OCR text: {exc}")
            translations = texts
        t_trans = datetime.now()

        # In debug mode persist original+translated (independent of translation backend).
        if debug_translation_path is not None:
            self._debug_append_translation_file(
                path=debug_translation_path,
                original_texts=texts,
                translated_texts=translations,
                error=translation_error,
            )
        else:
            self._debug_save_translation(
                ts=ts,
                window_handle=window_handle,
                source_lang=self.source_lang,
                target_lang=self.target_lang,
                original_texts=texts,
                translated_texts=translations,
            )
        log.info("app", "Calculating layout ...")
        layouts = self.layout.calculate(screenshot, grouped_ocr, translations)

        t_layout = datetime.now()
        log.info("app", "Rendering ...")
        img = self.renderer.render(screenshot, layouts)

        # In debug mode save final rendered image to .tmp (same folder as OCR debug artifacts).
        if self.debug:
            try:
                self._debug_dir.mkdir(parents=True, exist_ok=True)
                out_path = self._debug_dir / f"result_{ts}.png"
                if img is not None:
                    cv2.imwrite(str(out_path), img)
            except Exception as exc:  # noqa: BLE001
                log.warn("app", f"Debug result save failed: {exc}")

        try:
            self.output.show(img, screenshot.window_rect)
            if getattr(self.output, "cancel_requested", False):
                log.warn("app", "Cancelled after render.")
                return
        except Exception as exc:  # noqa: BLE001
            log.error("app", f"Output failed: {exc}")
        t_done = datetime.now()
        log.info(
            "app",
            "Done. "
            f"(capture {(t_cap-t0).total_seconds():.3f}s, "
            f"ocr {(t_ocr-t_cap).total_seconds():.3f}s, "
            f"group {(t_group-t_ocr).total_seconds():.3f}s, "
            f"translate {(t_trans-t_trans_start).total_seconds():.3f}s, "
            f"layout {(t_layout-t_trans).total_seconds():.3f}s, "
            f"render {(t_done-t_layout).total_seconds():.3f}s, "
            f"total {(t_done-t0).total_seconds():.3f}s)",
        )
