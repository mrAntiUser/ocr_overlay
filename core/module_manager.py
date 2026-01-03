
"""Module manager.
Responsible for wiring implementations to interfaces.
"""
from core.app_controller import AppController
from core.config import AppConfig
from modules.layout.dummy import DummyLayout
from modules.ocr.dummy import DummyOCR
from modules.ocr.easyocr_ocr import EasyOCREngine
from modules.ocr.hf_trocr import HFTrocrOCR, HFTrocrConfig
from modules.ocr.paddleocr_ocr import PaddleOCREngine
from modules.ocr.tesseract_ocr import TesseractOCR
from modules.output.file_output import FileOutput
from modules.render.basic import BasicRenderer
from modules.screenshot.composite import CompositeScreenshot
from modules.text_grouping.dummy import DummyTextGrouping
from modules.text_grouping.spatial import SpatialTextGrouping
from modules.translation.dummy import DummyTranslator
from modules.translation.hf_translator import HFTranslator


def build_app_controller(config: AppConfig) -> AppController:
    """Create the app controller with default module implementations."""
    screenshot = CompositeScreenshot()
    debug = getattr(config, "log_level", "info").lower() == "debug"
    if config.ocr_backend.lower() == "easyocr":
        ocr = EasyOCREngine(languages=["en", "ru"], gpu=False)
    elif config.ocr_backend.lower() == "hf_trocr":
        ocr = HFTrocrOCR(
            config=HFTrocrConfig(
                model_id=config.hf_ocr_model,
            )
        )
    elif config.ocr_backend.lower() == "paddleocr":
        # Note: PaddleOCR has different APIs across versions. Wrapper will adapt.
        ocr = PaddleOCREngine(
            lang=getattr(config, "paddleocr_lang", "ru"),
            use_angle_cls=True,
            use_gpu=False,
            show_log=False,
            debug=debug,
        )
    else:
        ocr = TesseractOCR(lang="eng")

    merge_lines = bool(getattr(config, "merge_lines", True))
    font_path = getattr(config, "font_path", r"C:/Windows/Fonts/arial.ttf")
    autowrap_scale = float(getattr(config, "autowrap_multiline_font_scale", 0.5))

    if getattr(config, "text_grouping_backend", "spatial").lower() == "dummy":
        text_grouping = DummyTextGrouping()
    else:
        text_grouping = SpatialTextGrouping(enable_paragraph_merge=merge_lines)

    if config.translation_backend.lower() == "argos":
        try:
            from modules.translation.argos import ArgosTranslator
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                "Argos translation selected, но пакет argostranslate не установлен. "
                "Установите его (Python <=3.11) или смените translation_backend на 'hf'."
            ) from exc
        translator = ArgosTranslator(
            auto_install=True,
            local_model_path=getattr(config, "argos_model_path", None),
        )
    elif config.translation_backend.lower() == "hf":
        translator = HFTranslator(
            model_id=config.hf_translation_model,
            source_lang=config.source_lang,
            target_lang=config.target_lang,
            # If we merge multiple lines into one block (contains '\n'), preserve line breaks.
            preserve_linebreaks=merge_lines,
        )
    else:
        translator = DummyTranslator()

    layout = DummyLayout(font_path=font_path, autowrap_multiline_font_scale=autowrap_scale)
    renderer = BasicRenderer(font_path=font_path)

    if getattr(config, "output_backend", "file") == "overlay":
        # Lazy import to avoid creating overlay resources when not needed.
        from modules.output.overlay_window import OverlayWindow

        output = OverlayWindow()
    else:
        output = FileOutput(directory="outputs")

    return AppController(
        screenshot=screenshot,
        ocr=ocr,
        text_grouping=text_grouping,
        translator=translator,
        layout=layout,
        renderer=renderer,
        output=output,
        debug=debug,
        source_lang=config.source_lang,
        target_lang=config.target_lang,
    )
