"""HuggingFace transformers-based translator."""
from typing import List

import torch
from transformers import AutoModelForSeq2SeqLM, AutoTokenizer, pipeline

from common.interfaces import TranslationModule


class HFTranslator(TranslationModule):
    """
    Translation via HF Seq2Seq models (e.g., Marian).
    Tries to force fast tokenizer to avoid python sentencepiece dependency.
    """

    def __init__(self, model_id: str, source_lang: str | None = None, target_lang: str = "ru"):
        self.model_id = model_id
        self.source_lang = source_lang
        self.target_lang = target_lang

        tokenizer = self._load_tokenizer(model_id)

        device = 0 if torch.cuda.is_available() else -1
        model = AutoModelForSeq2SeqLM.from_pretrained(model_id)

        self._pipe = pipeline(
            task="translation",
            model=model,
            tokenizer=tokenizer,
            device=device,
        )

    @staticmethod
    def _load_tokenizer(model_id: str):
        """
        Try fast tokenizer first; fall back to slow with clearer errors about missing deps.
        """
        try:
            return AutoTokenizer.from_pretrained(model_id, use_fast=True)
        except Exception:
            # Retry with slow tokenizer; may require sentencepiece or sacremoses.
            try:
                return AutoTokenizer.from_pretrained(model_id, use_fast=False)
            except ModuleNotFoundError as exc:
                missing = str(exc)
                raise RuntimeError(
                    f"Tokenizer for '{model_id}' требует дополнительную зависимость: {missing}. "
                    "Установите пакет (пример: pip install sentencepiece==0.2.0 sacremoses) "
                    "или выберите другую модель/translation_backend."
                ) from exc
            except Exception as exc:  # noqa: BLE001
                raise RuntimeError(
                    f"Не удалось инициализировать токенайзер для '{model_id}'. "
                    "Попробуйте установить sentencepiece/sacremoses или смените модель."
                ) from exc

    def translate_batch(
        self,
        texts: List[str],
        source_lang: str | None,
        target_lang: str
    ) -> List[str]:
        if not texts:
            return []

        src = source_lang or self.source_lang
        tgt = target_lang or self.target_lang

        outputs = self._pipe(texts, src_lang=src, tgt_lang=tgt)
        return [item["translation_text"] for item in outputs]

