"""googletrans-based translation module (online).

Note: googletrans uses an unofficial Google Translate API and may break or be rate-limited.
"""

from __future__ import annotations

import re
from typing import List

from googletrans import Translator

from common.interfaces import TranslationModule
from core.logger import get_logger


class GoogleTransTranslator(TranslationModule):
    """
    Translator implementation using `googletrans`.

    Designed to be lightweight: no local models, requires internet access.
    """

    _MARKER_RE = re.compile(r"\n\s*(\d+)\s*_\s*\.\s*")

    def __init__(self, service_urls: list[str] | None = None):
        # `translate.googleapis.com` endpoint is often more stable for token issues.
        self.service_urls = service_urls or ["translate.googleapis.com"]
        self._translator = Translator(service_urls=self.service_urls)
        # Compatibility shim: googletrans internal code may reference `raise_Exception`
        # while the attribute is named `raise_exception` in some builds.
        if not hasattr(self._translator, "raise_Exception") and hasattr(self._translator, "raise_exception"):
            setattr(self._translator, "raise_Exception", getattr(self._translator, "raise_exception"))

    @classmethod
    def _join_with_markers(cls, texts: List[str]) -> str:
        """
        Join blocks into a single string using markers:
        "\\n1_. ", "\\n2_. ", ...
        """
        return "".join(f"\n{i}_. {t}" for i, t in enumerate(texts, start=1))

    @classmethod
    def _split_by_markers(cls, translated_text: str, *, count: int) -> dict[int, str]:
        """
        Split translated string back into blocks using markers.
        Returns {1-based-index -> translated chunk}.
        """
        matches = list(cls._MARKER_RE.finditer(translated_text or ""))
        if not matches:
            return {}

        out: dict[int, str] = {}
        for i, m in enumerate(matches):
            try:
                idx = int(m.group(1))
            except Exception:  # noqa: BLE001
                continue
            if idx < 1 or idx > count:
                continue
            start = m.end()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(translated_text)
            out[idx] = translated_text[start:end].strip()
        return out

    def translate_batch(
        self,
        texts: List[str],
        source_lang: str | None,
        target_lang: str,
    ) -> List[str]:
        if not texts:
            return []

        src = source_lang or "auto"
        dest = target_lang

        log = get_logger()

        # Prefer translating all blocks in one request.
        # We embed stable markers and then restore per-block translations from the response.
        if len(texts) > 1:
            combined = self._join_with_markers(texts)
            log.debug("googletrans", f"Combined request: blocks={len(texts)}, chars={len(combined)}")
            # log.debug("googletrans", f"Combined request prefix: {combined[:220]!r}")
            try:
                r = self._translator.translate(combined, src=src, dest=dest)
                combined_tr = getattr(r, "text", None) or ""
                # log.debug("googletrans", f"Combined response prefix: {combined_tr[:220]!r}")

                parts = self._split_by_markers(combined_tr, count=len(texts))
                if parts:
                    return [parts.get(i, texts[i - 1]) for i in range(1, len(texts) + 1)]

                log.warn(
                    "googletrans",
                    "Combined translation response did not contain expected markers; falling back to per-item translation.",
                )
            except Exception as exc:  # noqa: BLE001
                log.warn("googletrans", f"Combined translation failed; falling back to per-item translation: {exc}")

        # Fallback: translate one-by-one.
        translated: list[str] = []
        failed = 0
        first_error: str | None = None
        for t in texts:
            try:
                r = self._translator.translate(t, src=src, dest=dest)
                translated.append(getattr(r, "text", None) or t)
            except Exception as exc:  # noqa: BLE001
                failed += 1
                if first_error is None:
                    first_error = str(exc)
                translated.append(t)
        if failed:
            details = f": {first_error}" if first_error else ""
            log.warn("googletrans", f"Translate failures: {failed}/{len(texts)}{details}")
        return translated


