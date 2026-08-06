"""Онлайн-перевод через неофициальную библиотеку googletrans."""

from __future__ import annotations

from typing import List

from googletrans import Translator

from common.interfaces import TranslationModule
from common.translation import (
    MarkedTextCodec,
    TranslationBatchResult,
    TranslationItem,
    TranslationStatus,
)
from core.logger import get_logger


class GoogleTransTranslator(TranslationModule):
    """Пакетный googletrans backend с поэлементным fallback."""

    def __init__(self, service_urls: list[str] | None = None):
        self.service_urls = service_urls or ["translate.googleapis.com"]
        self._translator = Translator(service_urls=self.service_urls)
        # Совместимость с различиями имён атрибута между версиями googletrans.
        if not hasattr(self._translator, "raise_Exception") and hasattr(
            self._translator, "raise_exception"
        ):
            setattr(
                self._translator,
                "raise_Exception",
                getattr(self._translator, "raise_exception"),
            )

    @classmethod
    def _join_with_markers(cls, texts: List[str]) -> str:
        """Совместимый alias общего marker codec."""
        return MarkedTextCodec.join(texts)

    @classmethod
    def _split_by_markers(cls, translated_text: str, *, count: int) -> dict[int, str]:
        """Совместимый alias общего parser без диагностических полей."""
        return MarkedTextCodec.split(translated_text, count=count).parts

    def translate_batch(
        self,
        texts: List[str],
        source_lang: str | None,
        target_lang: str,
    ) -> TranslationBatchResult:
        """Перевести пакет и вернуть статус для каждого исходного индекса."""
        if not texts:
            return TranslationBatchResult(items=[], backend="googletrans")

        source = source_lang or "auto"
        log = get_logger()
        warnings: list[str] = []

        if len(texts) > 1:
            combined = MarkedTextCodec.join(texts)
            try:
                response = self._translator.translate(
                    combined, src=source, dest=target_lang
                )
                parsed = MarkedTextCodec.split(
                    getattr(response, "text", None) or "", count=len(texts)
                )
                if parsed.is_complete:
                    return TranslationBatchResult.successful(
                        texts,
                        [parsed.parts[index] for index in range(1, len(texts) + 1)],
                        backend="googletrans",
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
                response = self._translator.translate(text, src=source, dest=target_lang)
                translated = getattr(response, "text", None) or ""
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
                            "googletrans вернул пустую строку",
                        )
                    )
            except Exception as exc:
                log.warn("googletrans", f"Не удалось перевести элемент {index}: {exc}")
                items.append(
                    TranslationItem(
                        index,
                        text,
                        text,
                        TranslationStatus.FAILED,
                        str(exc),
                    )
                )
        return TranslationBatchResult(
            items=items, backend="googletrans", warnings=warnings
        )

