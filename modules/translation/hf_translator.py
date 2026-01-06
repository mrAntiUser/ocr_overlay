"""Модуль перевода на основе HuggingFace Transformers.

Этот модуль использует нейросетевые модели перевода из HuggingFace Hub
для перевода текста. Поддерживает множество моделей и языковых пар.

Преимущества:
- Высокое качество перевода (нейросетевые модели)
- Поддерживает GPU для ускорения
- Множество доступных моделей в HuggingFace Hub
- Может работать офлайн после загрузки моделей

Недостатки:
- Требует больше ресурсов (память, время загрузки)
- Модели занимают много места на диске
- Первая загрузка модели может занять время
"""
from typing import List

import torch
from transformers import AutoModelForSeq2SeqLM, AutoTokenizer, pipeline

from common.interfaces import TranslationModule


class HFTranslator(TranslationModule):
    """Реализация переводчика на основе HuggingFace Transformers.
    
    Использует модели Seq2Seq (sequence-to-sequence) из HuggingFace Hub для перевода.
    Попытка использовать быстрый токенайзер для избежания зависимости от sentencepiece.
    
    Особенности:
    - Поддержка GPU для ускорения перевода
    - Сохранение переносов строк для многострочного текста
    - Пакетный перевод всех текстов за один вызов модели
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
        """Загружает токенайзер для модели HuggingFace.
        
        Пытается загрузить быстрый токенайзер (use_fast=True), который работает быстрее
        и не требует дополнительных зависимостей. Если это не удаётся, пробует медленный
        токенайзер (use_fast=False), который может требовать sentencepiece или sacremoses.
        
        Args:
            model_id: Идентификатор модели из HuggingFace Hub
        
        Returns:
            Загруженный токенайзер для указанной модели
        
        Raises:
            RuntimeError: Если токенайзер не может быть загружен (отсутствуют зависимости
                        или другая ошибка)
        
        Примечание:
            Быстрый токенайзер предпочтителен, так как он быстрее и не требует
            дополнительных зависимостей (sentencepiece, sacremoses).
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
        """Переводит список текстов пакетно с помощью HuggingFace Transformers.
        
        Использует pipeline для перевода всех текстов за один вызов модели.
        Поддерживает сохранение переносов строк для многострочного текста.
        
        Args:
            texts: Список текстов для перевода. Пустой список возвращает пустой список.
            source_lang: Исходный язык (None = используется self.source_lang или автоопределение)
            target_lang: Целевой язык (используется self.target_lang, если не указан)
        
        Returns:
            Список переведённых текстов в том же порядке, что и входные
        
        Примечание:
            Если preserve_linebreaks=True, текст разбивается на строки и переводится построчно,
            чтобы сохранить переносы строк (tokenizers могут удалять '\n'). Это немного снижает
            контекст между строками, но сохраняет форматирование для корректного размещения в оверлее.
        """
        if not texts:
            return []

        # Используем языки из конфигурации, если не указаны явно
        src = source_lang or self.source_lang
        tgt = target_lang or self.target_lang

        # Если не нужно сохранять переносы строк, переводим все тексты сразу
        if not self.preserve_linebreaks:
            outputs = self._pipe(texts, src_lang=src, tgt_lang=tgt)
            return [item["translation_text"] for item in outputs]

        # Примечание: HuggingFace translation pipeline/tokenizers часто нормализуют пробелы
        # и могут преобразовывать '\n' в пробелы. Чтобы сохранить оригинальные переносы строк
        # для корректного размещения в оверлее, переводим построчно и затем объединяем с '\n'.
        # Это сохраняет форматирование стабильным ценой немного меньшего контекста между строками.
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

