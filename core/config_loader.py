"""Модуль загрузки конфигурации из JSON файла.

Этот модуль предоставляет функциональность для загрузки пользовательских настроек
из JSON файла и применения их к объекту AppConfig.

Архитектура:
- `core/config.py` содержит схему конфигурации и значения по умолчанию (AppConfig)
- `config.json` в корне проекта содержит пользовательские переопределения
- При запуске приложения загружается config.json (если существует) и применяются переопределения
- По горячей клавише `hotkey_reload_config` можно перечитать config.json и применить
  новые настройки без перезапуска приложения

Особенности:
- Если config.json не существует, используются значения по умолчанию из AppConfig
- Неизвестные ключи в JSON игнорируются с предупреждением
- Ключи, начинающиеся с "//", считаются комментариями и игнорируются
- При ошибках загрузки используются значения по умолчанию
"""
from __future__ import annotations

import json
from dataclasses import fields
from pathlib import Path
from typing import Any

from core.config import AppConfig
from core.logger import get_logger


def _apply_overrides(cfg: AppConfig, overrides: dict[str, Any]) -> AppConfig:
    """Применяет переопределения из словаря к объекту конфигурации.
    
    Проходит по всем ключам в словаре overrides и устанавливает соответствующие
    атрибуты в объекте cfg. Игнорирует неизвестные ключи и ключи-комментарии.
    
    Args:
        cfg: Объект конфигурации AppConfig для применения переопределений
        overrides: Словарь с переопределениями (ключ -> значение)
    
    Returns:
        Объект cfg с применёнными переопределениями
    
    Примечания:
        - Ключи, начинающиеся с "//", считаются комментариями и игнорируются
        - Неизвестные ключи (не существующие в AppConfig) игнорируются с предупреждением
        - При ошибках установки значения логируется предупреждение, но процесс продолжается
    """
    known = {f.name for f in fields(AppConfig)}
    log = get_logger()
    for k, v in overrides.items():
        # Разрешаем ключи-комментарии в JSON (начинающиеся с "//")
        if isinstance(k, str) and (k == "//" or k.startswith("//")):
            continue
        if k not in known:
            log.warn("config", f"Unknown config key in JSON ignored: {k!r}")
            continue
        try:
            setattr(cfg, k, v)
        except Exception as exc:  # noqa: BLE001
            log.warn("config", f"Failed to apply config key {k!r}: {exc}")
    return cfg


def load_config_json(path: str | Path) -> AppConfig:
    """Загружает конфигурацию из JSON файла с применением переопределений.
    
    Создаёт объект AppConfig со значениями по умолчанию, затем загружает JSON файл
    (если он существует) и применяет переопределения из него.
    
    Args:
        path: Путь к JSON файлу конфигурации (обычно "config.json" в корне проекта)
    
    Returns:
        Объект AppConfig с применёнными переопределениями из JSON (если файл существует)
        или со значениями по умолчанию (если файл не найден или произошла ошибка)
    
    Примечания:
        - Если файл не существует, возвращается конфигурация со значениями по умолчанию
        - Если JSON не является объектом (dict), используется конфигурация по умолчанию
        - При ошибках парсинга JSON используется конфигурация по умолчанию
        - Все ошибки логируются, но не прерывают выполнение
    """
    cfg = AppConfig()
    p = Path(path)
    log = get_logger()
    if not p.is_file():
        log.info("config", f"Config file not found, using defaults: {str(p)!r}")
        return cfg

    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            log.warn("config", f"Config JSON must be an object/dict, got {type(data).__name__}. Using defaults.")
            return cfg
        _apply_overrides(cfg, data)
        log.info("config", f"Config loaded from {str(p)!r}")
        return cfg
    except Exception as exc:  # noqa: BLE001
        log.err("config", f"Failed to load config JSON {str(p)!r}: {exc}. Using defaults.")
        return cfg


