"""Перевод текста через HTTP API Ollama.

Пакетный формат и его разбор находятся в ``common.translation``, поэтому Ollama
и googletrans одинаково обрабатывают маркеры в начале ответа, CRLF, дубли и
пропущенные индексы.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List

import requests

from common.interfaces import TranslationModule
from common.translation import (
    MarkedTextCodec,
    TranslationBatchResult,
    TranslationItem,
    TranslationStatus,
)
from core.logger import get_logger


@dataclass
class OllamaTranslateConfig:
    """Адрес, модель, системный prompt и HTTP-тайм-аут Ollama."""

    url: str
    model: str
    prompt: str
    timeout_s: float = 60.0


class OllamaTranslator(TranslationModule):
    """Пакетный переводчик Ollama с поэлементным fallback."""

    def __init__(self, *, config: OllamaTranslateConfig):
        self.config = config
        self._base_url = self._normalize_base_url(config.url)
        self._session = requests.Session()
        if not config.model:
            raise RuntimeError("Ollama translator model is empty")

    @staticmethod
    def _normalize_base_url(url: str) -> str:
        value = (url or "").strip()
        if not value:
            raise RuntimeError("Ollama translator URL is empty")
        if not value.startswith(("http://", "https://")):
            value = "http://" + value
        return value.rstrip("/")

    @classmethod
    def _join_with_markers(cls, texts: List[str]) -> str:
        """Совместимый alias общего marker codec."""
        return MarkedTextCodec.join(texts)

    @classmethod
    def _split_by_markers(cls, translated_text: str, *, count: int) -> dict[int, str]:
        """Совместимый alias общего parser без диагностических полей."""
        return MarkedTextCodec.split(translated_text, count=count).parts

    def _chat(self, *, system_prompt: str, user_text: str) -> str:
        """Выполнить один запрос к синхронному endpoint ``/api/chat``."""
        try:
            response = self._session.post(
                f"{self._base_url}/api/chat",
                json={
                    "model": self.config.model,
                    "stream": False,
                    "messages": [
                        {"role": "system", "content": system_prompt or ""},
                        {"role": "user", "content": user_text or ""},
                    ],
                },
                timeout=self.config.timeout_s,
            )
            response.raise_for_status()
            data = response.json()
        except Exception as exc:
            raise RuntimeError(f"Ollama request failed: {exc}") from exc
        message = data.get("message")
        if isinstance(message, dict) and isinstance(message.get("content"), str):
            return message["content"]
        if isinstance(data.get("response"), str):
            return data["response"]
        raise RuntimeError(f"Ollama returned an unexpected response: {data!r}")

    def translate_batch(
        self, texts: List[str], source_lang: str | None, target_lang: str
    ) -> TranslationBatchResult:
        """Перевести блоки с сохранением индексов, статусов и ошибок."""
        if not texts:
            return TranslationBatchResult(items=[], backend="ollama")
        log = get_logger()
        warnings: list[str] = []

        if len(texts) > 1:
            combined = MarkedTextCodec.join(texts)
            prompt = (
                f"Source language: {source_lang or 'auto'}.\n"
                f"Target language: {target_lang}.\n\n{combined}\n\n"
                "Keep markers such as '1_.' at the start of each corresponding line. "
                "Return only the translation."
            )
            try:
                translated = self._chat(
                    system_prompt=self.config.prompt, user_text=prompt
                ).strip()
                parsed = MarkedTextCodec.split(translated, count=len(texts))
                if parsed.is_complete:
                    return TranslationBatchResult.successful(
                        texts,
                        [parsed.parts[index] for index in range(1, len(texts) + 1)],
                        backend="ollama",
                    )
                warnings.append(
                    "пакетный ответ повреждён: "
                    f"missing={parsed.missing}, duplicates={parsed.duplicates}, "
                    f"out_of_range={parsed.out_of_range}"
                )
            except Exception as exc:
                warnings.append(f"ошибка пакетного запроса: {exc}")

        items: list[TranslationItem] = []
        for index, text in enumerate(texts):
            try:
                prompt = (
                    f"Source language: {source_lang or 'auto'}.\n"
                    f"Target language: {target_lang}.\n\n{text}"
                )
                translated = self._chat(
                    system_prompt=self.config.prompt, user_text=prompt
                ).strip()
                if translated:
                    items.append(
                        TranslationItem(index, text, translated, TranslationStatus.SUCCESS)
                    )
                else:
                    items.append(
                        TranslationItem(
                            index,
                            text,
                            text,
                            TranslationStatus.FALLBACK,
                            "Ollama вернул пустую строку",
                        )
                    )
            except Exception as exc:
                log.warn("ollama", f"Не удалось перевести элемент {index}: {exc}")
                items.append(
                    TranslationItem(
                        index,
                        text,
                        text,
                        TranslationStatus.FAILED,
                        str(exc),
                    )
                )
        return TranslationBatchResult(items=items, backend="ollama", warnings=warnings)
