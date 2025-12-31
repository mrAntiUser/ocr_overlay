
"""Module manager.
Responsible for wiring implementations to interfaces.
"""
from core.app_controller import AppController
from core.config import AppConfig
from modules.layout.dummy import DummyLayout
from modules.ocr.dummy import DummyOCR
from modules.ocr.easyocr_ocr import EasyOCREngine
from modules.ocr.hf_trocr import HFTrocrOCR, HFTrocrConfig
from modules.ocr.tesseract_ocr import TesseractOCR
from modules.output.file_output import FileOutput
from modules.render.basic import BasicRenderer
from modules.screenshot.composite import CompositeScreenshot
from modules.translation.dummy import DummyTranslator
from modules.translation.hf_translator import HFTranslator


def build_app_controller(config: AppConfig) -> AppController:
    """Create the app controller with default module implementations."""
    screenshot = CompositeScreenshot()
    if config.ocr_backend.lower() == "easyocr":
        ocr = EasyOCREngine(languages=["en", "ru"], gpu=False)
    elif config.ocr_backend.lower() == "hf_trocr":
        ocr = HFTrocrOCR(
            config=HFTrocrConfig(
                model_id=config.hf_ocr_model,
            )
        )
    else:
        ocr = TesseractOCR(lang="eng")

    if config.translation_backend.lower() == "argos":
        try:
            from modules.translation.argos import ArgosTranslator
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                "Argos translation selected, но пакет argostranslate не установлен. "
                "Установите его (Python <=3.11) или смените translation_backend на 'hf'."
            ) from exc
        translator = ArgosTranslator(auto_install=True)
    elif config.translation_backend.lower() == "hf":
        translator = HFTranslator(
            model_id=config.hf_translation_model,
            source_lang=config.source_lang,
            target_lang=config.target_lang,
        )
    else:
        translator = DummyTranslator()

    layout = DummyLayout()
    # For Cyrillic, you can point to a TTF/OTF with Cyrillic glyphs, e.g. "C:/Windows/Fonts/arial.ttf"
    renderer = BasicRenderer(font_path=r"C:/Windows/Fonts/arial.ttf")

    if getattr(config, "output_backend", "file") == "overlay":
        # Lazy import to avoid creating overlay resources when not needed.
        from modules.output.overlay_window import OverlayWindow

        output = OverlayWindow()
    else:
        output = FileOutput(directory="outputs")

    return AppController(
        screenshot=screenshot,
        ocr=ocr,
        translator=translator,
        layout=layout,
        renderer=renderer,
        output=output,
        source_lang=config.source_lang,
        target_lang=config.target_lang,
    )
