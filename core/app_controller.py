
"""Main application controller.
Orchestrates workflow between modules.
"""
import cv2
from datetime import datetime
from textwrap import wrap

from common.interfaces import (
    ScreenshotModule,
    OCRModule,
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
        translator: TranslationModule,
        layout: LayoutModule,
        renderer: RenderModule,
        output: OutputModule,
        source_lang: str | None = "en",
        target_lang: str = "ru",
    ):
        self.screenshot = screenshot
        self.ocr = ocr
        self.translator = translator
        self.layout = layout
        self.renderer = renderer
        self.output = output
        self.source_lang = source_lang
        self.target_lang = target_lang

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

        # For debug now: use OCR text directly (no translation) to compute layouts.
        translations = [e.text for e in ocr_result.elements]
        print(f"[{datetime.now().strftime('%H:%M:%S.%f')[:-3]}] [app] Calculating layout ...", flush=True)
        layouts = self.layout.calculate(screenshot, ocr_result, translations)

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
