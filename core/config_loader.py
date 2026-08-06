"""Загрузка и строгая проверка JSON-конфигурации."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from core.config import AppConfig
from core.config_schema import (
    CURRENT_CONFIG_VERSION,
    ConfigValidationError,
    apply_environment_secrets,
    validate_config,
    validate_overrides,
)
from core.logger import get_logger


def _apply_overrides(cfg: AppConfig, overrides: dict[str, Any]) -> AppConfig:
    """Применить уже проверенные значения к dataclass-конфигурации."""
    for key, value in overrides.items():
        if key == "schema_version" or key == "//" or key.startswith("//"):
            continue
        setattr(cfg, key, value)
    return cfg


def load_config_json(
    path: str | Path, *, environ: dict[str, str] | None = None
) -> AppConfig:
    """Загрузить конфигурацию либо вернуть проверенные значения по умолчанию.

    Отсутствующий файл допустим. Некорректный JSON, неизвестное поле или неверное
    значение теперь считаются ошибкой запуска, а не молча заменяются defaults.
    Это позволяет обнаружить опечатку непосредственно рядом с её причиной.
    """
    cfg = AppConfig()
    source_path = Path(path)
    log = get_logger()
    data: dict[str, Any] = {}

    if source_path.is_file():
        try:
            loaded = json.loads(source_path.read_text(encoding="utf-8"))
        except Exception as exc:
            error = ConfigValidationError([f"не удалось прочитать {source_path}: {exc}"])
            log.error("config", str(error))
            raise error from exc
        if not isinstance(loaded, dict):
            error = ConfigValidationError(
                [f"корневое значение JSON должно быть объектом, получено {type(loaded).__name__}"]
            )
            log.error("config", str(error))
            raise error
        data = loaded
        validate_overrides(data)
        if "schema_version" not in data:
            log.warn(
                "config",
                f"schema_version отсутствует; используется совместимый формат {CURRENT_CONFIG_VERSION}",
            )
        _apply_overrides(cfg, data)
    else:
        log.info("config", f"Config file not found, using defaults: {str(source_path)!r}")

    apply_environment_secrets(cfg, environ)
    validate_config(cfg)
    # Поле динамическое, чтобы не дублировать большую документированную AppConfig.
    cfg.schema_version = CURRENT_CONFIG_VERSION
    if source_path.is_file():
        log.info("config", f"Config loaded from {str(source_path)!r}")
    return cfg
