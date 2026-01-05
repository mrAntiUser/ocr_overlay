
"""Application configuration handling."""
from dataclasses import dataclass


@dataclass
class AppConfig:
    """Runtime configuration for the app."""

    # Global hotkey that triggers capture/overlay flow.
    hotkey: str = "ctrl+alt+shift+F7"

    # Target executable name to capture (e.g. 'notepad.exe').
    target_exe: str = ""

    # Window title substring to narrow down selection (optional).
    window_title_hint: str | None = None

    # Capture mode: "window" (current behavior) or "region" (user selects rectangle on screen).
    capture_mode: str = "region"

    # OCR backend: "tesseract", "easyocr", "hf_trocr", "paddleocr".
    ocr_backend: str = "paddleocr"

    # PaddleOCR language code (e.g. "en", "ru").
    # For mixed EN+RU screens, "ru" is usually the better choice (Cyrillic + often OK on Latin).
    paddleocr_lang: str = "ru"

    # HuggingFace OCR model id (используется, если выбран hf_trocr).
    hf_ocr_model: str = "microsoft/trocr-base-printed"

    # Translation backend: "argos" (Python <=3.11) или "hf".
    translation_backend: str = "argos"

    # Text grouping backend (между OCR и переводом): "dummy" или "spatial".
    text_grouping_backend: str = "spatial"

    # Merge nearby OCR lines vertically into multi-line blocks for translation/overlay.
    # If False: keep per-line elements (translation will be per-line).
    merge_lines: bool = True

    # Language codes for translation.
    source_lang: str | None = "en"
    target_lang: str = "ru"


    # HuggingFace translation model id (используется, если выбран hf).
    # hf_translation_model: str = "facebook/wmt19-en-ru"
    # hf_translation_model: str = "facebook/m2m100_418M"
    hf_translation_model: str = "facebook/m2m100_1.2B"
    # hf_translation_model: str = "Helsinki-NLP/opus-mt-en-ru"

    # Argos Translate: optional local .argosmodel path to install from (offline).
    # Example: "./.argos/translate-en_ru-1_9.argosmodel"
    # If set, the app will try to install from this file instead of downloading from the internet.
    argos_model_path: str | None = "./.argos/translate-en_ru-1_9.argosmodel"

    # Output backend: "file" or "overlay".
    output_backend: str = "overlay"

    # Font used for rendering (and for text-fit calculations in layout).
    # On Windows you can use: r"C:/Windows/Fonts/arial.ttf"
    font_path: str | None = r"C:/Windows/Fonts/arial.ttf"

    # Extra safety scale for font size when a single-line text (no '\n') gets auto-wrapped
    # into multiple lines to fit the bbox. Helps avoid overflow due to measurement differences.
    # Example: 0.5 makes the font ~2x smaller in that specific case.
    autowrap_multiline_font_scale: float = 0.5

    # Logging level: "info" (default) or "debug" (info + extra debug actions).
    log_level: str = "debug"
