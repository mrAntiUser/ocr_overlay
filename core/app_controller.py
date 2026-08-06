"""Оркестрация pipeline с результатами, метриками, отменой и тайм-аутами."""

from __future__ import annotations

import queue
import threading
import time
from datetime import datetime
from pathlib import Path

import cv2

from common.interfaces import (
    LayoutModule,
    OCRModule,
    OutputModule,
    RenderModule,
    ScreenshotModule,
    TextGroupingModule,
    TranslationModule,
)
from common.pipeline import PipelineMode, PipelineResult, PipelineTimings
from common.translation import (
    TranslationBatchResult,
    normalize_translation_result,
)
from core.cancellation import CancellationToken, OperationCancelled, StageTimeoutError
from core.clipboard import copy_text
from core.logger import get_logger


class AppController:
    """Координирует модули и возвращает полный результат каждого запуска.

    Контроллер знает только интерфейсы модулей. Детали Win32, Tkinter, HTTP и
    конкретных моделей остаются внутри соответствующих backend.
    """

    def __init__(
        self,
        screenshot: ScreenshotModule,
        ocr: OCRModule,
        text_grouping: TextGroupingModule,
        translator: TranslationModule,
        layout: LayoutModule,
        renderer: RenderModule,
        output: OutputModule,
        debug: bool = False,
        overlay_close_delay_s: float = 2.0,
        source_lang: str | None = "en",
        target_lang: str = "ru",
        capture_timeout_s: float = 15.0,
        ocr_timeout_s: float = 300.0,
        translation_timeout_s: float = 120.0,
        layout_timeout_s: float = 30.0,
        render_timeout_s: float = 60.0,
        output_timeout_s: float = 10.0,
    ) -> None:
        self.screenshot = screenshot
        self.ocr = ocr
        self.text_grouping = text_grouping
        self.translator = translator
        self.layout = layout
        self.renderer = renderer
        self.output = output
        self.debug = debug
        self.overlay_close_delay_s = float(overlay_close_delay_s)
        self.source_lang = source_lang
        self.target_lang = target_lang
        self._debug_dir = Path(__file__).resolve().parents[1] / ".tmp"
        self._timeouts = {
            "capture": float(capture_timeout_s),
            "ocr": float(ocr_timeout_s),
            "grouping": float(layout_timeout_s),
            "translation": float(translation_timeout_s),
            "layout": float(layout_timeout_s),
            "render": float(render_timeout_s),
            "output": float(output_timeout_s),
            "clipboard": float(output_timeout_s),
        }
        self._stage_threads: set[threading.Thread] = set()
        self._stage_threads_lock = threading.Lock()

    @property
    def has_active_operations(self) -> bool:
        """Есть ли библиотечный вызов, продолжающий работу после отмены."""
        with self._stage_threads_lock:
            self._stage_threads = {thread for thread in self._stage_threads if thread.is_alive()}
            return bool(self._stage_threads)

    def _run_stage(
        self,
        name: str,
        func,
        token: CancellationToken,
        timings: PipelineTimings,
        *,
        timeout_group: str | None = None,
    ):
        """Выполнить стадию, измеряя время ожидания и проверяя отмену."""
        token.raise_if_cancelled()
        started = time.monotonic()
        result_queue: queue.Queue = queue.Queue(maxsize=1)

        def invoke() -> None:
            try:
                result_queue.put((True, func()))
            except BaseException as exc:
                result_queue.put((False, exc))
            finally:
                with self._stage_threads_lock:
                    self._stage_threads.discard(threading.current_thread())

        thread = threading.Thread(target=invoke, name=f"ocr-overlay-{name}", daemon=True)
        with self._stage_threads_lock:
            self._stage_threads.add(thread)
        thread.start()

        timeout_name = timeout_group or name
        timeout_s = self._timeouts.get(timeout_name, 0.0)
        deadline = time.monotonic() + timeout_s if timeout_s > 0 else None
        try:
            while True:
                if getattr(self.output, "cancel_requested", False):
                    token.cancel("Отменено пользователем")
                token.raise_if_cancelled()
                if deadline is not None and time.monotonic() >= deadline:
                    reason = f"Стадия '{name}' превысила тайм-аут {timeout_s:g} с"
                    token.cancel(reason)
                    raise StageTimeoutError(reason)
                try:
                    ok, value = result_queue.get(timeout=0.05)
                except queue.Empty:
                    continue
                if ok:
                    return value
                raise value
        finally:
            timings.record(name, time.monotonic() - started)

    def _run_operation(
        self,
        operation,
        token: CancellationToken,
        timings: PipelineTimings,
    ) -> PipelineResult | None:
        """Выполнить публичную операцию и единообразно завершить её."""
        started = time.monotonic()
        try:
            result = operation()
            return result
        except OperationCancelled as exc:
            get_logger().warn("app", str(exc))
            try:
                self.output.close(wait_s=0.2, reset=True)
            except Exception:
                pass
            return None
        finally:
            timings.total_s = time.monotonic() - started

    @staticmethod
    def _timestamp() -> str:
        return datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]

    def _save_debug_image(self, prefix: str, timestamp: str, image) -> None:
        """Best-effort сохранить изображение, не влияя на основной результат."""
        if not self.debug or image is None:
            return
        try:
            self._debug_dir.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(self._debug_dir / f"{prefix}_{timestamp}.png"), image)
        except Exception as exc:
            get_logger().error("app", f"Не удалось сохранить debug-изображение: {exc}")

    def _save_debug_translation(
        self,
        timestamp: str,
        translation: TranslationBatchResult,
    ) -> None:
        """Сохранить тексты вместе со статусами и ошибками элементов."""
        if not self.debug or not translation.items:
            return
        try:
            self._debug_dir.mkdir(parents=True, exist_ok=True)
            path = self._debug_dir / f"translation_{timestamp}.txt"
            lines = [
                f"backend: {translation.backend}",
                f"source_lang: {self.source_lang or ''}",
                f"target_lang: {self.target_lang}",
                f"batch_error: {translation.batch_error or ''}",
                "",
            ]
            for item in translation.items:
                lines.extend(
                    [
                        f"[{item.index + 1}] status={item.status.value}",
                        item.source_text,
                        f" -> {item.translated_text}",
                        f" error: {item.error}" if item.error else "",
                        "",
                    ]
                )
            if translation.warnings:
                lines.extend(["=== WARNINGS ===", *translation.warnings, ""])
            path.write_text("\n".join(lines), encoding="utf-8")
        except Exception as exc:
            get_logger().error("app", f"Не удалось сохранить debug-перевод: {exc}")

    def _log_result(self, result: PipelineResult) -> None:
        """Записать единый итоговый лог производительности."""
        get_logger().info(
            "app",
            f"Pipeline {result.mode.value} done: {result.timings.summary()}",
        )

    def process(
        self, window_handle: int, token: CancellationToken | None = None
    ) -> PipelineResult | None:
        """Захватить окно и выполнить полный переводческий pipeline."""
        token = token or CancellationToken()
        timings = PipelineTimings()

        def operation() -> PipelineResult:
            screenshot = self._run_stage(
                "capture",
                lambda: self.screenshot.capture(window_handle),
                token,
                timings,
            )
            return self._process_screenshot(
                screenshot, window_handle, token, timings, self._timestamp()
            )

        result = self._run_operation(operation, token, timings)
        if result is not None:
            self._log_result(result)
        return result

    def process_screenshot(
        self,
        screenshot,
        *,
        window_handle: int | None = None,
        token: CancellationToken | None = None,
    ) -> PipelineResult | None:
        """Выполнить полный pipeline для уже захваченного изображения."""
        token = token or CancellationToken()
        timings = PipelineTimings()
        result = self._run_operation(
            lambda: self._process_screenshot(
                screenshot, window_handle, token, timings, self._timestamp()
            ),
            token,
            timings,
        )
        if result is not None:
            self._log_result(result)
        return result

    def _process_screenshot(
        self,
        screenshot,
        window_handle: int | None,
        token: CancellationToken,
        timings: PipelineTimings,
        timestamp: str,
    ) -> PipelineResult:
        """Выполнить OCR, перевод, layout, render и output."""
        log = get_logger()
        self._save_debug_image("capture", timestamp, screenshot.image)
        self._run_stage(
            "output_loading",
            lambda: self.output.show_loading(screenshot.window_rect),
            token,
            timings,
            timeout_group="output",
        )

        ocr_result = self._run_stage(
            "ocr", lambda: self.ocr.recognize(screenshot), token, timings
        )
        grouped = self._run_stage(
            "grouping",
            lambda: self.text_grouping.group(screenshot, ocr_result),
            token,
            timings,
        )
        texts = [element.text for element in grouped.elements]

        if texts:
            try:
                raw_translation = self._run_stage(
                    "translation",
                    lambda: self.translator.translate_batch(
                        texts, self.source_lang, self.target_lang
                    ),
                    token,
                    timings,
                )
                translation = normalize_translation_result(
                    raw_translation,
                    texts,
                    backend=type(self.translator).__name__,
                )
            except OperationCancelled:
                raise
            except Exception as exc:
                translation = TranslationBatchResult.failed(
                    texts,
                    backend=type(self.translator).__name__,
                    error=str(exc),
                )
        else:
            translation = TranslationBatchResult(
                items=[], backend=type(self.translator).__name__
            )

        for warning in translation.warnings:
            log.warn("app", f"Translation warning: {warning}")
        if translation.has_fallbacks:
            failed = sum(
                1 for item in translation.items if item.status.value != "success"
            )
            log.warn("app", f"Translation fallbacks: {failed}/{len(translation.items)}")
        self._save_debug_translation(timestamp, translation)

        layouts = self._run_stage(
            "layout",
            lambda: self.layout.calculate(screenshot, grouped, translation.texts),
            token,
            timings,
        )
        rendered_image = self._run_stage(
            "render", lambda: self.renderer.render(screenshot, layouts), token, timings
        )
        self._save_debug_image("result", timestamp, rendered_image)
        self._run_stage(
            "output_show",
            lambda: self.output.show(rendered_image, screenshot.window_rect),
            token,
            timings,
            timeout_group="output",
        )
        return PipelineResult(
            mode=PipelineMode.TRANSLATE,
            screenshot=screenshot,
            ocr_result=ocr_result,
            grouped_ocr=grouped,
            translation=translation,
            layouts=layouts,
            rendered_image=rendered_image,
            timings=timings,
            window_handle=window_handle,
        )

    def process_copy_text(
        self, window_handle: int, token: CancellationToken | None = None
    ) -> PipelineResult | None:
        """Захватить окно и выполнить pipeline копирования OCR-текста."""
        token = token or CancellationToken()
        timings = PipelineTimings()

        def operation() -> PipelineResult:
            screenshot = self._run_stage(
                "capture",
                lambda: self.screenshot.capture(window_handle),
                token,
                timings,
            )
            return self._process_screenshot_copy(
                screenshot, window_handle, token, timings, self._timestamp()
            )

        result = self._run_operation(operation, token, timings)
        if result is not None:
            self._log_result(result)
        return result

    def process_screenshot_copy(
        self, screenshot, token: CancellationToken | None = None
    ) -> PipelineResult | None:
        """Скопировать OCR-текст из уже захваченного изображения."""
        token = token or CancellationToken()
        timings = PipelineTimings()
        result = self._run_operation(
            lambda: self._process_screenshot_copy(
                screenshot, None, token, timings, self._timestamp()
            ),
            token,
            timings,
        )
        if result is not None:
            self._log_result(result)
        return result

    def _process_screenshot_copy(
        self,
        screenshot,
        window_handle: int | None,
        token: CancellationToken,
        timings: PipelineTimings,
        timestamp: str,
    ) -> PipelineResult:
        """Выполнить OCR, группировку и запись текста в clipboard."""
        self._save_debug_image("capture", timestamp, screenshot.image)
        self._run_stage(
            "output_loading",
            lambda: self.output.show_loading(screenshot.window_rect),
            token,
            timings,
            timeout_group="output",
        )
        ocr_result = self._run_stage(
            "ocr", lambda: self.ocr.recognize(screenshot), token, timings
        )
        grouped = self._run_stage(
            "grouping",
            lambda: self.text_grouping.group(screenshot, ocr_result),
            token,
            timings,
        )
        text = (grouped.full_text or ocr_result.full_text or "").strip()
        if not text:
            text = "\n".join(element.text for element in grouped.elements if element.text).strip()
        self._run_stage("clipboard", lambda: copy_text(text), token, timings)
        if hasattr(self.output, "show_message"):
            self._run_stage(
                "output_message",
                lambda: self.output.show_message(
                    "copied",
                    screenshot.window_rect,
                    auto_close_s=self.overlay_close_delay_s,
                ),
                token,
                timings,
                timeout_group="output",
            )
        return PipelineResult(
            mode=PipelineMode.COPY_TEXT,
            screenshot=screenshot,
            ocr_result=ocr_result,
            grouped_ocr=grouped,
            copied_text=text,
            timings=timings,
            window_handle=window_handle,
        )
