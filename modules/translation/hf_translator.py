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

    def __init__(
        self,
        model_id: str,
        source_lang: str | None = None,
        target_lang: str = "ru",
        preserve_linebreaks: bool = False,
        use_gpu: bool = False,
    ):
        """Инициализирует переводчик на основе HuggingFace Transformers.
        
        Args:
            model_id: Идентификатор модели из HuggingFace Hub
            source_lang: Исходный язык (None = автоопределение)
            target_lang: Целевой язык
            preserve_linebreaks: Сохранять ли переносы строк при переводе
            use_gpu: Использовать ли GPU (если доступен)
        """
        self.model_id = model_id
        self.source_lang = source_lang
        self.target_lang = target_lang
        self.preserve_linebreaks = preserve_linebreaks

        tokenizer = self._load_tokenizer(model_id)

        # Определяем устройство: GPU если включено и доступно, иначе CPU
        if use_gpu and torch.cuda.is_available():
            device = 0  # Первая GPU
        else:
            device = -1  # CPU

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

        if not self.preserve_linebreaks:
            outputs = self._pipe(texts, src_lang=src, tgt_lang=tgt)
            return [item["translation_text"] for item in outputs]

        # NOTE: HF translation pipeline/tokenizers often normalize whitespace and may collapse '\n'
        # into spaces. To preserve original line breaks for overlay layout, translate line-by-line
        # and then re-join with '\n'.
        # This keeps formatting stable at the cost of slightly less context across lines.
        flattened: List[str] = []
        mapping: List[List[int]] = []  # per input text -> indices in flattened

        for t in texts:
            lines = (t or "").split("\n")
            idxs: List[int] = []
            for line in lines:
                if line.strip():
                    idxs.append(len(flattened))
                    flattened.append(line)
                else:
                    # empty/whitespace-only line: keep as empty placeholder (no translation call)
                    idxs.append(-1)
            mapping.append(idxs)

        if flattened:
            outputs = self._pipe(flattened, src_lang=src, tgt_lang=tgt)
            translated_flat = [item["translation_text"] for item in outputs]
        else:
            translated_flat = []

        rebuilt: List[str] = []
        for idxs in mapping:
            out_lines: List[str] = []
            for i in idxs:
                out_lines.append("" if i == -1 else translated_flat[i])
            rebuilt.append("\n".join(out_lines))
        return rebuilt

