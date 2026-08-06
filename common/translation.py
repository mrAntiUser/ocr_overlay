"""Структурированные результаты перевода и формат пакетных маркеров."""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class TranslationStatus(str, Enum):
    """Итог обработки одного исходного текстового блока."""

    SUCCESS = "success"
    FALLBACK = "fallback"
    FAILED = "failed"


@dataclass(frozen=True)
class TranslationItem:
    """Перевод одного блока с привязкой к исходному индексу."""

    index: int
    source_text: str
    translated_text: str
    status: TranslationStatus = TranslationStatus.SUCCESS
    error: str | None = None


@dataclass
class TranslationBatchResult(Sequence[str]):
    """Результат пакетного перевода с деталями по каждому элементу.

    Класс реализует ``Sequence[str]`` для обратной совместимости с layout-модулями:
    итерация и индексирование возвращают переведённые строки. Полные сведения
    доступны через ``items``.
    """

    items: list[TranslationItem]
    backend: str = ""
    batch_error: str | None = None
    warnings: list[str] = field(default_factory=list)

    def __len__(self) -> int:
        return len(self.items)

    def __getitem__(self, index):
        if isinstance(index, slice):
            return [item.translated_text for item in self.items[index]]
        return self.items[index].translated_text

    def __iter__(self) -> Iterator[str]:
        return (item.translated_text for item in self.items)

    @property
    def texts(self) -> list[str]:
        """Вернуть отдельный список строк для внешней библиотеки."""
        return [item.translated_text for item in self.items]

    @property
    def has_fallbacks(self) -> bool:
        """Есть ли элементы, переведённые через fallback или завершившиеся ошибкой."""
        return any(item.status is not TranslationStatus.SUCCESS for item in self.items)

    @property
    def errors(self) -> list[str]:
        """Собрать непустые ошибки batch и отдельных элементов."""
        values = [item.error for item in self.items if item.error]
        if self.batch_error:
            values.insert(0, self.batch_error)
        return values

    @classmethod
    def successful(
        cls, source_texts: Sequence[str], translated_texts: Sequence[str], *, backend: str
    ) -> "TranslationBatchResult":
        """Создать успешный результат и дополнить отсутствующие элементы fallback."""
        items: list[TranslationItem] = []
        warnings: list[str] = []
        for index, source in enumerate(source_texts):
            if index < len(translated_texts) and isinstance(translated_texts[index], str):
                translated = translated_texts[index] or source
                status = (
                    TranslationStatus.SUCCESS
                    if translated_texts[index]
                    else TranslationStatus.FALLBACK
                )
                error = None if translated_texts[index] else "backend вернул пустую строку"
            else:
                translated = source
                status = TranslationStatus.FALLBACK
                error = "backend не вернул элемент"
                warnings.append(f"отсутствует перевод элемента {index}")
            items.append(TranslationItem(index, source, translated, status, error))
        if len(translated_texts) > len(source_texts):
            warnings.append(
                f"backend вернул лишние элементы: {len(translated_texts) - len(source_texts)}"
            )
        return cls(items=items, backend=backend, warnings=warnings)

    @classmethod
    def failed(
        cls, source_texts: Sequence[str], *, backend: str, error: str
    ) -> "TranslationBatchResult":
        """Создать результат полного fallback после ошибки batch."""
        return cls(
            items=[
                TranslationItem(
                    index=index,
                    source_text=source,
                    translated_text=source,
                    status=TranslationStatus.FAILED,
                    error=error,
                )
                for index, source in enumerate(source_texts)
            ],
            backend=backend,
            batch_error=error,
        )


def normalize_translation_result(
    value: Any, source_texts: Sequence[str], *, backend: str
) -> TranslationBatchResult:
    """Привести новый или legacy-результат к точному набору исходных индексов."""
    if not isinstance(value, TranslationBatchResult):
        if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
            return TranslationBatchResult.successful(source_texts, list(value), backend=backend)
        return TranslationBatchResult.failed(
            source_texts,
            backend=backend,
            error=f"backend вернул неподдерживаемый тип {type(value).__name__}",
        )

    warnings = list(value.warnings)
    by_index: dict[int, TranslationItem] = {}
    for item in value.items:
        if item.index < 0 or item.index >= len(source_texts):
            warnings.append(f"индекс {item.index} вне диапазона")
            continue
        if item.index in by_index:
            warnings.append(f"повторный индекс {item.index} проигнорирован")
            continue
        by_index[item.index] = item

    aligned: list[TranslationItem] = []
    for index, source in enumerate(source_texts):
        result_item = by_index.get(index)
        if result_item is None:
            aligned.append(
                TranslationItem(
                    index,
                    source,
                    source,
                    TranslationStatus.FALLBACK,
                    "backend не вернул элемент",
                )
            )
            continue
        translated = result_item.translated_text or source
        status = (
            result_item.status
            if result_item.translated_text
            else TranslationStatus.FALLBACK
        )
        error = result_item.error
        if result_item.source_text != source:
            mismatch = "исходный текст результата не совпадает с запросом"
            error = f"{error}; {mismatch}" if error else mismatch
            status = TranslationStatus.FALLBACK
        aligned.append(TranslationItem(index, source, translated, status, error))
    return TranslationBatchResult(
        items=aligned,
        backend=value.backend or backend,
        batch_error=value.batch_error,
        warnings=warnings,
    )


class StructuredTranslationAdapter:
    """Адаптер legacy-переводчика, который возвращает простой ``list[str]``."""

    def __init__(self, backend: Any, backend_name: str):
        self.backend = backend
        self.backend_name = backend_name

    def __getattr__(self, name: str):
        # Сохраняем доступ к служебным свойствам backend для debug-инструментов.
        return getattr(self.backend, name)

    def translate_batch(
        self, texts: list[str], source_lang: str | None, target_lang: str
    ) -> TranslationBatchResult:
        value = self.backend.translate_batch(texts, source_lang, target_lang)
        return normalize_translation_result(value, texts, backend=self.backend_name)


@dataclass(frozen=True)
class MarkerParseResult:
    """Результат разбора ответа модели с индексными маркерами."""

    parts: dict[int, str]
    missing: tuple[int, ...]
    duplicates: tuple[int, ...]
    out_of_range: tuple[int, ...]

    @property
    def is_complete(self) -> bool:
        return not self.missing and not self.duplicates and not self.out_of_range


class MarkedTextCodec:
    """Единый формат объединения и разбора пакетного текста."""

    _MARKER_RE = re.compile(r"(?:^|\r?\n)\s*(\d+)\s*_\s*\.\s*", re.MULTILINE)

    @classmethod
    def join(cls, texts: Sequence[str]) -> str:
        """Объединить строки маркерами с индексами от единицы."""
        return "\n".join(f"{index}_. {text}" for index, text in enumerate(texts, 1))

    @classmethod
    def split(cls, translated_text: str, *, count: int) -> MarkerParseResult:
        """Разобрать ответ, сохраняя сведения о повреждённой структуре."""
        matches = list(cls._MARKER_RE.finditer(translated_text or ""))
        parts: dict[int, str] = {}
        duplicates: list[int] = []
        out_of_range: list[int] = []
        for position, match in enumerate(matches):
            index = int(match.group(1))
            if not 1 <= index <= count:
                out_of_range.append(index)
                continue
            if index in parts:
                duplicates.append(index)
                continue
            end = (
                matches[position + 1].start()
                if position + 1 < len(matches)
                else len(translated_text)
            )
            parts[index] = translated_text[match.end() : end].strip()
        missing = tuple(index for index in range(1, count + 1) if index not in parts)
        return MarkerParseResult(
            parts=parts,
            missing=missing,
            duplicates=tuple(duplicates),
            out_of_range=tuple(out_of_range),
        )
