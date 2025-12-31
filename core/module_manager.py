
"""Module manager.
Responsible for wiring implementations to interfaces.
"""
from core.app_controller import AppController
from core.config import AppConfig
from modules.layout.dummy import DummyLayout
from modules.ocr.dummy import DummyOCR
from modules.output.opencv_viewer import OpenCVOutput
from modules.render.basic import BasicRenderer
from modules.screenshot.win32_capture import Win32Screenshot
from modules.translation.dummy import DummyTranslator


def build_app_controller(config: AppConfig) -> AppController:
    """Create the app controller with default module implementations."""
    screenshot = Win32Screenshot()
    ocr = DummyOCR()
    translator = DummyTranslator()
    layout = DummyLayout()
    renderer = BasicRenderer()
    output = OpenCVOutput(window_title="OCR Overlay Preview")

    return AppController(
        screenshot=screenshot,
        ocr=ocr,
        translator=translator,
        layout=layout,
        renderer=renderer,
        output=output,
    )
