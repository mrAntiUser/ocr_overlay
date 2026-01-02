
"""Main application controller.
Orchestrates workflow between modules.
"""
import cv2
from datetime import datetime
from pathlib import Path
from textwrap import wrap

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

    def process(self, window_handle: int):
        t0 = datetime.now()
        print(f"[{t0.strftime('%H:%M:%S.%f')[:-3]}] [app] Capturing window hwnd={window_handle} ...", flush=True)
        screenshot = self.screenshot.capture(window_handle)
        t_cap = datetime.now()
        print(
            f"[{t_cap.strftime('%H:%M:%S.%f')[:-3]}] [app] Capture done: {screenshot.width}x{screenshot.height}, "
            f"rect=({screenshot.window_rect.x},{screenshot.window_rect.y},"
            f"{screenshot.window_rect.width},{screenshot.window_rect.height})",
            flush=True,
        )

        # In debug mode save raw capture image to .tmp for inspection.
        if self.debug:
            try:
                self._debug_dir.mkdir(parents=True, exist_ok=True)
                ts = t_cap.strftime("%Y%m%d_%H%M%S_%f")[:-3]
                out_path = self._debug_dir / f"capture_{ts}.png"
                if screenshot.image is not None:
                    cv2.imwrite(str(out_path), screenshot.image)
            except Exception as exc:  # noqa: BLE001
                # Debug artifacts must never crash the pipeline.
                print(
                    f"[{datetime.now().strftime('%H:%M:%S.%f')[:-3]}] [app] Debug capture save failed: {exc}",
                    flush=True,
                )

        # Show loading overlay immediately.
        try:
            self.output.show_loading(screenshot.window_rect)
        except Exception as exc:  # noqa: BLE001
            print(f"[{datetime.now().strftime('%H:%M:%S.%f')[:-3]}] [app] Loading overlay failed: {exc}", flush=True)

        print(f"[{datetime.now().strftime('%H:%M:%S.%f')[:-3]}] [app] Running OCR ...", flush=True)
        ocr_result = self.ocr.recognize(screenshot)
        t_ocr = datetime.now()
        if getattr(self.output, "cancel_requested", False):
            print(f"[{datetime.now().strftime('%H:%M:%S.%f')[:-3]}] [app] Cancelled during OCR.")
            return
        print(
            f"[{t_ocr.strftime('%H:%M:%S.%f')[:-3]}] [app] OCR done: elements={len(ocr_result.elements)}, "
            f"text_len={len(ocr_result.full_text) if ocr_result.full_text else 0}",
            flush=True,
        )

        print(f"[{datetime.now().strftime('%H:%M:%S.%f')[:-3]}] [app] Grouping OCR blocks ...", flush=True)
        grouped_ocr = self.text_grouping.group(screenshot, ocr_result)
        t_group = datetime.now()
        print(
            f"[{t_group.strftime('%H:%M:%S.%f')[:-3]}] [app] Grouping done: elements={len(grouped_ocr.elements)}",
            flush=True,
        )

        texts = [e.text for e in grouped_ocr.elements]
        if texts:
            print(f"[{datetime.now().strftime('%H:%M:%S.%f')[:-3]}] [app] Translating ...", flush=True)
        try:
            translations = self.translator.translate_batch(
                texts=texts,
                source_lang=self.source_lang,
                target_lang=self.target_lang,
            )
        except Exception as exc:  # noqa: BLE001
            print(f"[{datetime.now().strftime('%H:%M:%S.%f')[:-3]}] [app] Translation failed, fallback to OCR text: {exc}", flush=True)
            translations = texts
        print(f"[{datetime.now().strftime('%H:%M:%S.%f')[:-3]}] [app] Calculating layout ...", flush=True)
        layouts = self.layout.calculate(screenshot, grouped_ocr, translations)

        t_render = datetime.now()
        print(f"[{t_render.strftime('%H:%M:%S.%f')[:-3]}] [app] Rendering ...", flush=True)
        img = self.renderer.render(screenshot, layouts)

        try:
            self.output.show(img, screenshot.window_rect)
            if getattr(self.output, "cancel_requested", False):
                print(f"[{datetime.now().strftime('%H:%M:%S.%f')[:-3]}] [app] Cancelled after render.")
                return
        except Exception as exc:  # noqa: BLE001
            print(f"[{datetime.now().strftime('%H:%M:%S.%f')[:-3]}] [app] Output failed: {exc}", flush=True)
        t_done = datetime.now()
        print(
            f"[{t_done.strftime('%H:%M:%S.%f')[:-3]}] [app] Done. "
            f"(capture {(t_cap-t0).total_seconds():.3f}s, "
            f"ocr {(t_ocr-t_cap).total_seconds():.3f}s, "
            f"layout {(t_render-t_ocr).total_seconds():.3f}s, "
            f"render {(t_done-t_render).total_seconds():.3f}s, "
            f"total {(t_done-t0).total_seconds():.3f}s)",
            flush=True,
        )
