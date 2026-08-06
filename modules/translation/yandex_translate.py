"""Перевод через официальный Yandex Cloud Translate API v2."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

import requests

from common.interfaces import TranslationModule
from common.translation import (
    TranslationBatchResult,
    TranslationItem,
    TranslationStatus,
)


@dataclass
class YandexTranslateConfig:
    """Параметры endpoint, авторизации и HTTP-тайм-аута Yandex Cloud."""

    endpoint: str = "https://translate.api.cloud.yandex.net/translate/v2/translate"
    folder_id: str | None = None
    api_key: str | None = None
    iam_token: str | None = None
    timeout_s: float = 20.0


class YandexTranslator(TranslationModule):
    """Официальный пакетный переводчик Yandex Cloud."""

    def __init__(self, *, config: YandexTranslateConfig):
        if not (config.api_key or config.iam_token):
            raise RuntimeError("Для Yandex Translate требуется api_key или iam_token")
        if not config.folder_id:
            raise RuntimeError("Для Yandex Translate требуется folder_id")
        self.config = config
        self._session = requests.Session()

    def _headers(self) -> dict[str, str]:
        """Сформировать Authorization без логирования значения секрета."""
        if self.config.api_key:
            return {"Authorization": f"Api-Key {self.config.api_key}"}
        return {"Authorization": f"Bearer {self.config.iam_token}"}

    def translate_batch(
        self,
        texts: List[str],
        source_lang: Optional[str],
        target_lang: str,
    ) -> TranslationBatchResult:
        """Выполнить один HTTP-запрос и проверить каждый элемент ответа."""
        if not texts:
            return TranslationBatchResult(items=[], backend="yandex")
        payload: dict = {
            "folderId": self.config.folder_id,
            "texts": texts,
            "targetLanguageCode": target_lang,
        }
        if source_lang:
            payload["sourceLanguageCode"] = source_lang

        try:
            response = self._session.post(
                self.config.endpoint,
                headers=self._headers(),
                json=payload,
                timeout=self.config.timeout_s,
            )
            response.raise_for_status()
            data = response.json()
        except Exception as exc:
            return TranslationBatchResult.failed(
                texts, backend="yandex", error=f"Yandex Translate request failed: {exc}"
            )

        translations = data.get("translations")
        if not isinstance(translations, list):
            return TranslationBatchResult.failed(
                texts,
                backend="yandex",
                error=f"Yandex Translate unexpected response: {data!r}",
            )

        items: list[TranslationItem] = []
        for index, source in enumerate(texts):
            raw = translations[index] if index < len(translations) else None
            if isinstance(raw, dict) and isinstance(raw.get("text"), str) and raw["text"]:
                items.append(
                    TranslationItem(
                        index, source, raw["text"], TranslationStatus.SUCCESS
                    )
                )
            else:
                reason = (
                    "API не вернул элемент"
                    if raw is None
                    else "элемент ответа не содержит непустое поле text"
                )
                items.append(
                    TranslationItem(
                        index,
                        source,
                        source,
                        TranslationStatus.FALLBACK,
                        reason,
                    )
                )
        warnings = []
        if len(translations) > len(texts):
            warnings.append(
                f"API вернул лишние элементы: {len(translations) - len(texts)}"
            )
        return TranslationBatchResult(items=items, backend="yandex", warnings=warnings)

