"""Типизированные результаты и метрики выполнения pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from common.models import OCRResult, Screenshot, TextLayout
from common.translation import TranslationBatchResult


class PipelineMode(str, Enum):
    """Поддерживаемые сценарии обработки изображения."""

    TRANSLATE = "translate"
    COPY_TEXT = "copy_text"


@dataclass
class PipelineTimings:
    """Продолжительность отдельных стадий и всей операции в секундах."""

    stages: dict[str, float] = field(default_factory=dict)
    total_s: float = 0.0

    def record(self, stage: str, elapsed_s: float) -> None:
        """Записать или накопить время повторно вызванной стадии."""
        self.stages[stage] = self.stages.get(stage, 0.0) + max(0.0, elapsed_s)

    def summary(self) -> str:
        """Сформировать компактную строку для журнала производительности."""
        parts = [f"{name}={duration:.3f}s" for name, duration in self.stages.items()]
        parts.append(f"total={self.total_s:.3f}s")
        return ", ".join(parts)


@dataclass
class PipelineResult:
    """Полный результат одного запуска контроллера.

    Для режима копирования поля перевода, layout и rendered_image остаются
    ``None``, а распознанный текст доступен через ``copied_text``.
    """

    mode: PipelineMode
    screenshot: Screenshot
    ocr_result: OCRResult
    grouped_ocr: OCRResult
    timings: PipelineTimings
    window_handle: int | None = None
    translation: TranslationBatchResult | None = None
    layouts: list[TextLayout] | None = None
    rendered_image: Any | None = None
    copied_text: str | None = None
