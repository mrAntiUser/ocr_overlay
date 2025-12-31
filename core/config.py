
"""Application configuration handling."""
from dataclasses import dataclass


@dataclass
class AppConfig:
    """Runtime configuration for the app."""

    # Global hotkey that triggers capture/overlay flow.
    hotkey: str = "ctrl+alt+shift+F9"

    # Target executable name to capture (e.g. 'notepad.exe').
    target_exe: str = ""

    # Window title substring to narrow down selection (optional).
    window_title_hint: str | None = None

    # OCR backend: "tesseract", "easyocr", "hf_trocr".
    ocr_backend: str = "easyocr"

    # Translation backend: "argos" (Python <=3.11) или "hf".
    translation_backend: str = "hf"

    # Language codes for translation.
    source_lang: str | None = "en"
    target_lang: str = "ru"

    # HuggingFace OCR model id (используется, если выбран hf_trocr).
    hf_ocr_model: str = "microsoft/trocr-base-printed"

    # HuggingFace translation model id (используется, если выбран hf).
    hf_translation_model: str = "facebook/wmt19-en-ru"

    # Output backend: "file" or "overlay".
    output_backend: str = "overlay"
