
"""Main application controller.
Orchestrates workflow between modules.
"""
from common.interfaces import (
    ScreenshotModule, OCRModule, TranslationModule,
    LayoutModule, RenderModule, OutputModule
)

class AppController:
    def __init__(
        self,
        screenshot: ScreenshotModule,
        ocr: OCRModule,
        translator: TranslationModule,
        layout: LayoutModule,
        renderer: RenderModule,
        output: OutputModule
    ):
        self.screenshot = screenshot
        self.ocr = ocr
        self.translator = translator
        self.layout = layout
        self.renderer = renderer
        self.output = output

    def process(self, window_handle: int):
        screenshot = self.screenshot.capture(window_handle)
        ocr_result = self.ocr.recognize(screenshot)
        translations = self.translator.translate_batch(
            [e.text for e in ocr_result.elements],
            source_lang="en",
            target_lang="ru"
        )
        layouts = self.layout.calculate(screenshot, ocr_result, translations)
        image = self.renderer.render(screenshot, layouts)
        self.output.show(image)
