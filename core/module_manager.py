"""Реестры фабрик и сборка модулей приложения.

Каждая категория backend хранит отображение ``имя -> фабрика``. Добавление новой
реализации больше не требует расширять центральную цепочку ``if/elif``: достаточно
зарегистрировать фабрику через :func:`register_backend`.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from core.app_controller import AppController
from core.config import AppConfig


BackendFactory = Callable[[AppConfig], Any]


@dataclass(frozen=True)
class BackendSpec:
    """Описание зарегистрированного backend."""

    factory: BackendFactory
    dependency_hint: str | None = None


_REGISTRIES: dict[str, dict[str, BackendSpec]] = {
    "screenshot": {},
    "ocr": {},
    "text_grouping": {},
    "translation": {},
    "layout": {},
    "renderer": {},
    "output": {},
}


def register_backend(
    category: str, name: str, *, dependency_hint: str | None = None
):
    """Зарегистрировать фабрику backend и вернуть decorator."""
    normalized_category = category.lower().strip()
    normalized_name = name.lower().strip()
    if normalized_category not in _REGISTRIES:
        raise ValueError(f"Неизвестная категория backend: {category!r}")

    def decorator(factory: BackendFactory) -> BackendFactory:
        registry = _REGISTRIES[normalized_category]
        if normalized_name in registry:
            raise ValueError(
                f"Backend {normalized_category}/{normalized_name} уже зарегистрирован"
            )
        registry[normalized_name] = BackendSpec(factory, dependency_hint)
        return factory

    return decorator


def available_backends(category: str) -> tuple[str, ...]:
    """Вернуть отсортированный список backend выбранной категории."""
    registry = _REGISTRIES.get(category.lower().strip())
    if registry is None:
        raise ValueError(f"Неизвестная категория backend: {category!r}")
    return tuple(sorted(registry))


def build_backend(category: str, name: str, config: AppConfig):
    """Создать backend и дополнить ошибку подсказкой об optional dependency."""
    normalized_category = category.lower().strip()
    normalized_name = name.lower().strip()
    registry = _REGISTRIES.get(normalized_category)
    if registry is None:
        raise RuntimeError(f"Неизвестная категория backend: {category!r}")
    spec = registry.get(normalized_name)
    if spec is None:
        choices = ", ".join(sorted(registry))
        raise RuntimeError(
            f"Неизвестный backend {normalized_category}={normalized_name!r}; "
            f"доступно: {choices}"
        )
    try:
        return spec.factory(config)
    except ModuleNotFoundError as exc:
        hint = f" {spec.dependency_hint}" if spec.dependency_hint else ""
        missing = exc.name or "неизвестный пакет"
        raise RuntimeError(
            f"Не удалось создать backend {normalized_category}/{normalized_name}: "
            f"не найден модуль {missing!r}.{hint}"
        ) from exc


def _debug_enabled(config: AppConfig) -> bool:
    return str(getattr(config, "log_level", "info")).lower() == "debug"


@register_backend("screenshot", "composite")
def _build_composite_screenshot(config: AppConfig):
    from modules.screenshot.composite import CompositeScreenshot

    return CompositeScreenshot()


@register_backend("ocr", "dummy")
def _build_dummy_ocr(config: AppConfig):
    from modules.ocr.dummy import DummyOCR

    return DummyOCR()


@register_backend("ocr", "tesseract", dependency_hint="Установите Tesseract OCR и pytesseract.")
def _build_tesseract(config: AppConfig):
    from modules.ocr.tesseract_ocr import TesseractOCR

    return TesseractOCR(lang="eng")


@register_backend("ocr", "easyocr", dependency_hint="Установите пакет easyocr.")
def _build_easyocr(config: AppConfig):
    from modules.ocr.easyocr_ocr import EasyOCREngine

    return EasyOCREngine(languages=["en", "ru"], gpu=config.use_gpu_ocr)


@register_backend("ocr", "hf_trocr", dependency_hint="Установите torch и transformers.")
def _build_hf_trocr(config: AppConfig):
    import torch

    from modules.ocr.hf_trocr import HFTrocrConfig, HFTrocrOCR

    device = "cuda" if config.use_gpu_ocr and torch.cuda.is_available() else "cpu"
    return HFTrocrOCR(
        config=HFTrocrConfig(
            model_id=config.hf_ocr_model,
            device=device,
            split_image=config.hf_trocr_split_image,
            max_image_size=config.hf_trocr_max_image_size,
            overlap_pixels=config.hf_trocr_overlap_pixels,
        )
    )


@register_backend("ocr", "paddleocr", dependency_hint="Установите paddleocr и paddlepaddle.")
def _build_paddleocr(config: AppConfig):
    from modules.ocr.paddleocr_ocr import PaddleOCREngine

    return PaddleOCREngine(
        lang=config.paddleocr_lang,
        use_angle_cls=True,
        use_gpu=config.use_gpu_ocr,
        show_log=False,
        debug=_debug_enabled(config),
    )


@register_backend("ocr", "doctr", dependency_hint='Установите: pip install "python-doctr[torch]".')
def _build_doctr(config: AppConfig):
    from modules.ocr.doctr_ocr import DoctrConfig, DoctrOCREngine

    return DoctrOCREngine(
        config=DoctrConfig(
            det_arch=config.doctr_det_arch,
            reco_arch=config.doctr_reco_arch,
            pretrained=True,
            assume_straight_pages=config.doctr_assume_straight_pages,
        ),
        use_gpu=config.use_gpu_ocr,
        debug=_debug_enabled(config),
    )


@register_backend("text_grouping", "dummy")
def _build_dummy_grouping(config: AppConfig):
    from modules.text_grouping.dummy import DummyTextGrouping

    return DummyTextGrouping()


@register_backend("text_grouping", "spatial")
def _build_spatial_grouping(config: AppConfig):
    from modules.text_grouping.spatial import SpatialTextGrouping

    return SpatialTextGrouping(
        enable_paragraph_merge=config.merge_lines,
        font_size_tolerance=config.font_size_tolerance,
    )


@register_backend("translation", "dummy")
def _build_dummy_translation(config: AppConfig):
    from modules.translation.dummy import DummyTranslator

    return DummyTranslator()


@register_backend(
    "translation",
    "argos",
    dependency_hint="Установите argostranslate или выберите другой backend.",
)
def _build_argos(config: AppConfig):
    from modules.translation.argos import ArgosTranslator

    return ArgosTranslator(auto_install=True, local_model_path=config.argos_model_path)


@register_backend("translation", "hf", dependency_hint="Установите torch и transformers.")
def _build_hf_translation(config: AppConfig):
    from modules.translation.hf_translator import HFTranslator

    return HFTranslator(
        model_id=config.hf_translation_model,
        source_lang=config.source_lang,
        target_lang=config.target_lang,
        preserve_linebreaks=config.merge_lines,
        use_gpu=config.use_gpu_translation,
    )


@register_backend(
    "translation",
    "googletrans",
    dependency_hint="Установите googletrans==4.0.0-rc1.",
)
def _build_googletrans(config: AppConfig):
    from modules.translation.googletrans import GoogleTransTranslator

    return GoogleTransTranslator(service_urls=config.googletrans_service_urls)


@register_backend("translation", "yandex", dependency_hint="Установите пакет requests.")
def _build_yandex(config: AppConfig):
    from modules.translation.yandex_translate import YandexTranslateConfig, YandexTranslator

    return YandexTranslator(
        config=YandexTranslateConfig(
            endpoint=config.yandex_translate_endpoint,
            api_key=config.yandex_translate_api_key,
            iam_token=config.yandex_translate_iam_token,
            folder_id=config.yandex_translate_folder_id,
            timeout_s=config.yandex_translate_timeout_s,
        )
    )


@register_backend("translation", "ollama", dependency_hint="Установите пакет requests.")
def _build_ollama(config: AppConfig):
    from modules.translation.ollama_translate import OllamaTranslateConfig, OllamaTranslator

    return OllamaTranslator(
        config=OllamaTranslateConfig(
            url=config.ollama_url,
            model=config.ollama_model,
            prompt=config.ollama_prompt,
            timeout_s=config.ollama_timeout_s,
        )
    )


@register_backend("layout", "dummy")
def _build_dummy_layout(config: AppConfig):
    from modules.layout.dummy import DummyLayout

    return DummyLayout(
        font_path=config.font_path,
        autowrap_multiline_font_scale=config.autowrap_multiline_font_scale,
    )


@register_backend("layout", "linefit")
def _build_linefit(config: AppConfig):
    from modules.layout.linefit import LineFitLayout

    return LineFitLayout(
        font_path=config.font_path, shrink_coeff=config.linefit_shrink_coeff
    )


@register_backend("renderer", "basic")
def _build_basic_renderer(config: AppConfig):
    from modules.render.basic import BasicRenderer

    return BasicRenderer(
        font_path=config.font_path,
        colorize_text=config.renderer_colorize_text,
        contrast_threshold=config.renderer_contrast_threshold,
        background_mode=config.renderer_background_mode,
    )


@register_backend("output", "file")
def _build_file_output(config: AppConfig):
    from modules.output.file_output import FileOutput

    return FileOutput(directory="outputs")


@register_backend("output", "overlay")
def _build_overlay(config: AppConfig):
    from modules.output.overlay_window import OverlayWindow

    return OverlayWindow()


def build_app_controller(config: AppConfig) -> AppController:
    """Собрать AppController из выбранных в конфигурации backend."""
    return AppController(
        screenshot=build_backend("screenshot", "composite", config),
        ocr=build_backend("ocr", config.ocr_backend, config),
        text_grouping=build_backend(
            "text_grouping", config.text_grouping_backend, config
        ),
        translator=build_backend("translation", config.translation_backend, config),
        layout=build_backend("layout", config.layout_backend, config),
        renderer=build_backend("renderer", "basic", config),
        output=build_backend("output", config.output_backend, config),
        debug=_debug_enabled(config),
        overlay_close_delay_s=config.overlay_close_delay_s,
        source_lang=config.source_lang,
        target_lang=config.target_lang,
    )
