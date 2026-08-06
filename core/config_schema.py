"""Строгая схема и валидация конфигурации приложения.

``AppConfig`` остаётся dataclass со значениями по умолчанию и подробной
документацией. Этот модуль отвечает за проверку внешних JSON-данных до их
применения, версию формата и загрузку секретов из переменных окружения.
"""

from __future__ import annotations

import os
import types
from dataclasses import fields
from typing import Any, get_args, get_origin, get_type_hints

from core.config import AppConfig


CURRENT_CONFIG_VERSION = 1


class ConfigValidationError(ValueError):
    """Конфигурация содержит одно или несколько недопустимых значений."""

    def __init__(self, errors: list[str]):
        self.errors = errors
        message = "Некорректная конфигурация:\n- " + "\n- ".join(errors)
        super().__init__(message)


BACKEND_CHOICES: dict[str, set[str]] = {
    "capture_mode": {"region", "window"},
    "ocr_backend": {"tesseract", "easyocr", "hf_trocr", "paddleocr", "doctr"},
    "text_grouping_backend": {"dummy", "spatial"},
    "translation_backend": {"dummy", "argos", "hf", "googletrans", "yandex", "ollama"},
    "layout_backend": {"dummy", "linefit"},
    "output_backend": {"file", "overlay"},
    "renderer_background_mode": {"blur", "solid"},
    "log_level": {"debug", "info", "warn", "error"},
}

NUMERIC_RANGES: dict[str, tuple[float | None, float | None]] = {
    "hf_trocr_max_image_size": (64, 8192),
    "hf_trocr_overlap_pixels": (0, 4096),
    "font_size_tolerance": (0.0, 1.0),
    "yandex_translate_timeout_s": (0.1, 3600.0),
    "ollama_timeout_s": (0.1, 3600.0),
    "overlay_close_delay_s": (0.0, 3600.0),
    "renderer_contrast_threshold": (0.0, 255.0),
    "autowrap_multiline_font_scale": (0.1, 1.0),
    "linefit_shrink_coeff": (0.1, 0.999),
}

# Секреты из окружения используются только когда поле не задано в JSON.
# Значения намеренно никогда не выводятся в лог.
SECRET_ENV_FIELDS = {
    "yandex_translate_api_key": "OCR_OVERLAY_YANDEX_API_KEY",
    "yandex_translate_iam_token": "OCR_OVERLAY_YANDEX_IAM_TOKEN",
}


def known_config_keys() -> set[str]:
    """Вернуть допустимые JSON-ключи, включая служебную версию схемы."""
    return {field.name for field in fields(AppConfig)} | {"schema_version"}


def _matches_type(value: Any, expected: Any) -> bool:
    """Проверить JSON-значение против аннотации dataclass без неявных cast."""
    origin = get_origin(expected)
    args = get_args(expected)
    if origin in (types.UnionType, getattr(__import__("typing"), "Union")):
        return any(_matches_type(value, option) for option in args)
    if origin is list:
        return isinstance(value, list) and all(
            _matches_type(item, args[0]) for item in value
        )
    if expected is float:
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected is int:
        return isinstance(value, int) and not isinstance(value, bool)
    if expected is bool:
        return isinstance(value, bool)
    if expected is type(None):
        return value is None
    return isinstance(value, expected)


def validate_overrides(data: dict[str, Any]) -> None:
    """Проверить имена и типы полей JSON до изменения ``AppConfig``."""
    errors: list[str] = []
    known = known_config_keys()
    hints = get_type_hints(AppConfig)
    for key, value in data.items():
        if isinstance(key, str) and (key == "//" or key.startswith("//")):
            continue
        if key not in known:
            errors.append(f"неизвестное поле {key!r}")
            continue
        if key == "schema_version":
            if not isinstance(value, int) or isinstance(value, bool):
                errors.append("schema_version должен быть целым числом")
            elif value != CURRENT_CONFIG_VERSION:
                errors.append(
                    f"schema_version={value} не поддерживается; ожидается {CURRENT_CONFIG_VERSION}"
                )
            continue
        expected = hints[key]
        if not _matches_type(value, expected):
            errors.append(
                f"поле {key!r} имеет тип {type(value).__name__}, ожидается {expected}"
            )
    if errors:
        raise ConfigValidationError(errors)


def apply_environment_secrets(
    config: AppConfig, environ: dict[str, str] | None = None
) -> None:
    """Заполнить отсутствующие секреты из переданного окружения."""
    source = os.environ if environ is None else environ
    for field_name, environment_name in SECRET_ENV_FIELDS.items():
        if not getattr(config, field_name, None):
            value = source.get(environment_name)
            if value:
                setattr(config, field_name, value)


def validate_config(config: AppConfig) -> None:
    """Проверить диапазоны, перечисления и зависимости между полями."""
    errors: list[str] = []

    for field_name, choices in BACKEND_CHOICES.items():
        value = str(getattr(config, field_name, "")).lower().strip()
        if value not in choices:
            errors.append(
                f"{field_name}={value!r}; допустимо: {', '.join(sorted(choices))}"
            )
        else:
            # Нормализация регистра выполняется после успешной проверки.
            setattr(config, field_name, value)

    for field_name, (minimum, maximum) in NUMERIC_RANGES.items():
        value = getattr(config, field_name)
        if minimum is not None and value < minimum:
            errors.append(f"{field_name} должен быть не меньше {minimum}")
        if maximum is not None and value > maximum:
            errors.append(f"{field_name} должен быть не больше {maximum}")

    for field_name in ("hotkey", "hotkey_copy_text", "hotkey_reload_config", "target_lang"):
        if not str(getattr(config, field_name, "")).strip():
            errors.append(f"{field_name} не должен быть пустым")

    if config.hf_trocr_overlap_pixels >= config.hf_trocr_max_image_size:
        errors.append("hf_trocr_overlap_pixels должен быть меньше hf_trocr_max_image_size")
    if config.translation_backend == "hf" and not config.hf_translation_model.strip():
        errors.append("для translation_backend='hf' требуется hf_translation_model")
    if config.translation_backend == "ollama":
        if not config.ollama_url.strip():
            errors.append("для translation_backend='ollama' требуется ollama_url")
        if not config.ollama_model.strip():
            errors.append("для translation_backend='ollama' требуется ollama_model")
    if config.translation_backend == "yandex":
        if not (config.yandex_translate_api_key or config.yandex_translate_iam_token):
            errors.append(
                "для translation_backend='yandex' задайте API key/IAM token в config "
                "или OCR_OVERLAY_YANDEX_API_KEY/OCR_OVERLAY_YANDEX_IAM_TOKEN"
            )
        if not config.yandex_translate_folder_id:
            errors.append("для translation_backend='yandex' требуется yandex_translate_folder_id")

    if errors:
        raise ConfigValidationError(errors)

