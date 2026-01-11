"""Главный контроллер приложения.

Оркестрирует работу всех модулей: от захвата скриншота до отображения результата.
Управляет последовательностью: захват -> OCR -> группировка -> перевод -> размещение -> рендеринг -> вывод.
"""
import cv2
from datetime import datetime
from itertools import zip_longest
from pathlib import Path
from textwrap import wrap

from core.logger import get_logger
from core.clipboard import copy_text
from common.interfaces import (
    ScreenshotModule,
    OCRModule,
    TextGroupingModule,
    TranslationModule,
    LayoutModule,
    RenderModule,
    OutputModule,
)

class AppController:
    """Контроллер приложения, координирующий работу всех модулей.
    
    Управляет полным циклом обработки:
    1. Захват скриншота (ScreenshotModule)
    2. Распознавание текста (OCRModule)
    3. Группировка текстовых элементов (TextGroupingModule)
    4. Перевод текста (TranslationModule)
    5. Расчёт размещения текста (LayoutModule)
    6. Отрисовка результата (RenderModule)
    7. Отображение результата (OutputModule)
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
    ):
        """Инициализирует контроллер приложения.
        
        Args:
            screenshot: Модуль для захвата скриншотов окон
            ocr: Модуль распознавания текста (OCR)
            text_grouping: Модуль группировки текстовых элементов
            translator: Модуль перевода текста
            layout: Модуль расчёта размещения текста
            renderer: Модуль отрисовки результата
            output: Модуль вывода результата (overlay или файл)
            debug: Включить режим отладки (сохранение промежуточных результатов)
            overlay_close_delay_s: Задержка (в секундах) перед автозакрытием overlay при копировании текста
            source_lang: Исходный язык для перевода (None = автоопределение)
            target_lang: Целевой язык для перевода
        """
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

    def process_copy_text(self, window_handle: int):
        """Захватывает окно, распознаёт текст и копирует его в буфер (без перевода)."""
        log = get_logger()
        t0 = datetime.now()
        log.info("app", f"[copy] Capturing window hwnd={window_handle} ...")
        screenshot = self.screenshot.capture(window_handle)
        t_cap = datetime.now()
        ts = t_cap.strftime("%Y%m%d_%H%M%S_%f")[:-3]
        log.info(
            "app",
            f"[copy] Capture done: {screenshot.width}x{screenshot.height}, "
            f"rect=({screenshot.window_rect.x},{screenshot.window_rect.y},"
            f"{screenshot.window_rect.width},{screenshot.window_rect.height})",
        )
        self._process_screenshot_copy(screenshot=screenshot, t0=t0, t_cap=t_cap, ts=ts)

    def process_screenshot_copy(self, screenshot):
        """Обрабатывает уже захваченный скриншот: OCR -> clipboard (без перевода)."""
        t0 = datetime.now()
        t_cap = datetime.now()
        ts = t_cap.strftime("%Y%m%d_%H%M%S_%f")[:-3]
        self._process_screenshot_copy(screenshot=screenshot, t0=t0, t_cap=t_cap, ts=ts)

    def _process_screenshot_copy(self, *, screenshot, t0: datetime, t_cap: datetime, ts: str):
        """Внутренний метод для обработки скриншота и копирования текста в буфер обмена.
        
        Выполняет упрощённый процесс без перевода:
        1. Сохраняет скриншот для отладки (если включен debug режим)
        2. Показывает индикатор загрузки
        3. Распознаёт текст (OCR)
        4. Группирует текстовые элементы для более читаемого результата
        5. Копирует текст в буфер обмена
        6. Показывает сообщение "copied" или "copy failed" в overlay
        7. Автоматически закрывает overlay через overlay_close_delay_s секунд
        
        Args:
            screenshot: Захваченный скриншот для обработки
            t0: Время начала процесса (для логирования)
            t_cap: Время завершения захвата скриншота (для логирования)
            ts: Временная метка в формате строки (для сохранения отладочных файлов)
        
        Примечания:
            - Этот метод не выполняет перевод текста, только распознавание и копирование
            - Сообщение в overlay закрывается автоматически через overlay_close_delay_s секунд
            - Если output модуль не поддерживает show_message, используется show_loading (без автозакрытия)
        """
        log = get_logger()

        # Сохранение скриншота для отладки (если включен debug режим)
        if self.debug:
            try:
                self._debug_dir.mkdir(parents=True, exist_ok=True)
                out_path = self._debug_dir / f"capture_{ts}.png"
                if screenshot.image is not None:
                    cv2.imwrite(str(out_path), screenshot.image)
            except Exception as exc:  # noqa: BLE001
                log.err("app", f"Debug capture save failed: {exc}")

        # Показываем индикатор загрузки сразу после захвата
        try:
            self.output.show_loading(screenshot.window_rect)
        except Exception as exc:  # noqa: BLE001
            log.err("app", f"Loading overlay failed: {exc}")

        # Распознавание текста (OCR)
        log.info("app", "[copy] Running OCR ...")
        ocr_result = self.ocr.recognize(screenshot)
        t_ocr = datetime.now()
        if getattr(self.output, "cancel_requested", False):
            log.warn("app", "[copy] Cancelled during OCR.")
            return
        log.info(
            "app",
            f"[copy] OCR done: elements={len(ocr_result.elements)}, "
            f"text_len={len(ocr_result.full_text) if ocr_result.full_text else 0}",
        )

        # Группировка текста для получения более читаемого full_text
        grouped = self.text_grouping.group(screenshot, ocr_result)
        text = (grouped.full_text or ocr_result.full_text or "").strip()
        # Если full_text пустой, собираем текст из элементов
        if not text and grouped.elements:
            text = "\n".join([e.text for e in grouped.elements if e.text]).strip()

        # Копирование текста в буфер обмена
        try:
            copy_text(text)
            copied_msg = "copied"
            log.info("app", f"[copy] Copied to clipboard: chars={len(text)}")
        except Exception as exc:  # noqa: BLE001
            copied_msg = "copy failed"
            log.err("app", f"[copy] Clipboard copy failed: {exc}")

        # Показываем сообщение "copied"/"copy failed" в overlay и автозакрываем через overlay_close_delay_s
        try:
            if hasattr(self.output, "show_message"):
                # Используем show_message для отображения сообщения с автозакрытием
                self.output.show_message(
                    copied_msg,
                    screenshot.window_rect,
                    auto_close_s=self.overlay_close_delay_s,
                )
            else:
                # Fallback: используем show_loading (без автозакрытия)
                self.output.show_loading(screenshot.window_rect)
        except Exception as exc:  # noqa: BLE001
            log.err("app", f"[copy] Overlay message failed: {exc}")

        # Логирование времени выполнения
        t_done = datetime.now()
        log.info(
            "app",
            f"[copy] Done. (capture {(t_cap-t0).total_seconds():.3f}s, "
            f"ocr {(t_ocr-t_cap).total_seconds():.3f}s, "
            f"total {(t_done-t0).total_seconds():.3f}s)",
        )

    def _debug_save_translation(
        self,
        *,
        ts: str,
        window_handle: int,
        source_lang: str | None,
        target_lang: str,
        original_texts: list[str],
        request_dump: str,
        translated_texts: list[str],
    ) -> None:
        """Сохраняет оригинальные и переведённые тексты в отладочный файл.
        
        Создаёт файл в .tmp/translation_{timestamp}.txt с парами оригинал->перевод.
        Используется для анализа качества перевода и отладки.
        
        Args:
            ts: Временная метка для имени файла
            window_handle: Дескриптор окна (для информации в файле)
            source_lang: Исходный язык
            target_lang: Целевой язык
            original_texts: Список оригинальных текстов
            translated_texts: Список переведённых текстов
        
        Примечание: Эта функция никогда не должна вызывать исключения,
        чтобы не прервать основной процесс обработки.
        """
        if not self.debug:
            return
        if not original_texts and not translated_texts:
            return

        try:
            self._debug_dir.mkdir(parents=True, exist_ok=True)
            out_path = self._debug_dir / f"translation_{ts}.txt"

            src = source_lang or ""
            tgt = target_lang or ""
            translator_name = type(self.translator).__name__ if self.translator is not None else ""

            with out_path.open("w", encoding="utf-8") as f:
                f.write(f"timestamp: {ts}\n")
                f.write(f"hwnd: {window_handle}\n")
                f.write(f"translator: {translator_name}\n")
                f.write(f"source_lang: {src}\n")
                f.write(f"target_lang: {tgt}\n")
                f.write("\n")

                f.write("=== ORIGINAL ===\n")
                for i, t in enumerate(original_texts, start=1):
                    f.write(f"[{i}] {t}\n")
                f.write("\n")

                f.write("=== REQUEST ===\n")
                f.write(request_dump)
                if not request_dump.endswith("\n"):
                    f.write("\n")
                f.write("\n")

                f.write("=== TRANSLATED ===\n")
                for i, t in enumerate(translated_texts, start=1):
                    f.write(f"[{i}] {t}\n")
                f.write("\n")

                f.write("=== PAIRS ===\n")
                for i, (o, tr) in enumerate(
                    zip_longest(original_texts, translated_texts, fillvalue=""),
                    start=1,
                ):
                    f.write(f"[{i}] {o}\n")
                    f.write(f" -> {tr}\n\n")
        except Exception as exc:  # noqa: BLE001
            get_logger().err("app", f"Debug translation save failed: {exc}")

    def _debug_init_translation_file(
        self,
        *,
        ts: str,
        window_handle: int | None,
        source_lang: str | None,
        target_lang: str,
        original_texts: list[str],
        request_dump: str,
    ) -> Path | None:
        """Создаёт отладочный файл перевода и записывает секцию ORIGINAL заранее.
        
        Это полезно, если перевод зависнет: мы всё равно сохраним OCR/сгруппированный текст.
        Файл создаётся до начала перевода, чтобы сохранить данные даже при сбое.
        
        Args:
            ts: Временная метка для имени файла
            window_handle: Дескриптор окна (может быть None)
            source_lang: Исходный язык
            target_lang: Целевой язык
            original_texts: Список оригинальных текстов для сохранения
        
        Returns:
            Path к созданному файлу или None, если режим отладки выключен или произошла ошибка
        
        Примечание: Эта функция никогда не должна вызывать исключения,
        чтобы не прервать основной процесс обработки.
        """
        if not self.debug:
            return None
        if not original_texts:
            return None

        try:
            self._debug_dir.mkdir(parents=True, exist_ok=True)
            out_path = self._debug_dir / f"translation_{ts}.txt"

            src = source_lang or ""
            tgt = target_lang or ""
            translator_name = type(self.translator).__name__ if self.translator is not None else ""

            hwnd_str = "" if window_handle is None else str(window_handle)

            with out_path.open("w", encoding="utf-8") as f:
                f.write(f"timestamp: {ts}\n")
                f.write(f"hwnd: {hwnd_str}\n")
                f.write(f"translator: {translator_name}\n")
                f.write(f"source_lang: {src}\n")
                f.write(f"target_lang: {tgt}\n")
                f.write("\n")

                f.write("=== ORIGINAL ===\n")
                for i, t in enumerate(original_texts, start=1):
                    f.write(f"[{i}] {t}\n")
                f.write("\n")

                f.write("=== REQUEST ===\n")
                f.write(request_dump)
                if not request_dump.endswith("\n"):
                    f.write("\n")
                f.write("\n")

            return out_path
        except Exception as exc:  # noqa: BLE001
            get_logger().err("app", f"Debug translation init failed: {exc}")
            return None

    def _build_translation_request_dump(
        self,
        *,
        texts: list[str],
        source_lang: str | None,
        target_lang: str,
    ) -> str:
        """
        Build a debug dump of what is sent to the translator.

        - Default: per-block list in the same order as `texts`.
        - googletrans: if translator exposes `_join_with_markers` and there are multiple blocks,
          dump the single combined request string with markers.
        """
        # googletrans combined request (single string)
        try:
            joiner = getattr(type(self.translator), "_join_with_markers", None)
            if callable(joiner) and len(texts) > 1:
                combined = joiner(texts)  # type: ignore[misc]
                return combined
        except Exception:  # noqa: BLE001
            pass

        # Default: list payload
        lines: list[str] = []
        src = source_lang or ""
        tgt = target_lang or ""
        lines.append(f"payload_type: list[str]")
        lines.append(f"source_lang: {src}")
        lines.append(f"target_lang: {tgt}")
        lines.append("")
        for i, t in enumerate(texts, start=1):
            lines.append(f"[{i}] {t}")
        lines.append("")
        return "\n".join(lines)

    def _debug_append_translation_file(
        self,
        *,
        path: Path,
        original_texts: list[str],
        translated_texts: list[str],
        error: str | None = None,
    ) -> None:
        """Добавляет секции TRANSLATED и PAIRS в существующий отладочный файл перевода.
        
        Используется после завершения перевода для дополнения файла, созданного
        _debug_init_translation_file, результатами перевода.
        
        Args:
            path: Путь к существующему отладочному файлу
            original_texts: Список оригинальных текстов
            translated_texts: Список переведённых текстов
            error: Сообщение об ошибке (если перевод не удался)
        
        Примечание: Эта функция никогда не должна вызывать исключения,
        чтобы не прервать основной процесс обработки.
        """
        if not self.debug:
            return
        if not translated_texts and not original_texts:
            return

        try:
            with path.open("a", encoding="utf-8") as f:
                if error:
                    f.write("=== ERROR ===\n")
                    f.write(f"{error}\n\n")

                f.write("=== TRANSLATED ===\n")
                for i, t in enumerate(translated_texts, start=1):
                    f.write(f"[{i}] {t}\n")
                f.write("\n")

                f.write("=== PAIRS ===\n")
                for i, (o, tr) in enumerate(
                    zip_longest(original_texts, translated_texts, fillvalue=""),
                    start=1,
                ):
                    f.write(f"[{i}] {o}\n")
                    f.write(f" -> {tr}\n\n")
        except Exception as exc:  # noqa: BLE001
            get_logger().err("app", f"Debug translation append failed: {exc}")

    def process(self, window_handle: int):
        """Обрабатывает окно: захватывает скриншот и запускает полный цикл обработки.
        
        Args:
            window_handle: Дескриптор окна для захвата (HWND в Windows)
        
        Процесс:
        1. Захватывает скриншот окна
        2. Вызывает _process_screenshot для полной обработки
        """
        log = get_logger()
        t0 = datetime.now()
        log.info("app", f"Capturing window hwnd={window_handle} ...")
        # Захватываем скриншот окна
        screenshot = self.screenshot.capture(window_handle)
        t_cap = datetime.now()
        # Генерируем временную метку для отладочных файлов
        ts = t_cap.strftime("%Y%m%d_%H%M%S_%f")[:-3]
        log.info(
            "app",
            f"Capture done: {screenshot.width}x{screenshot.height}, "
            f"rect=({screenshot.window_rect.x},{screenshot.window_rect.y},"
            f"{screenshot.window_rect.width},{screenshot.window_rect.height})",
        )
        # Запускаем полный цикл обработки скриншота
        self._process_screenshot(
            screenshot=screenshot,
            window_handle=window_handle,
            t0=t0,
            t_cap=t_cap,
            ts=ts,
        )
        return

    def process_screenshot(self, screenshot, *, window_handle: int | None = None):
        """Обрабатывает уже захваченный скриншот.
        
        Используется для capture_mode='region', где пользователь сначала выбирает
        прямоугольную область на экране, а затем она обрабатывается.
        
        Args:
            screenshot: Объект Screenshot с захваченным изображением
            window_handle: Дескриптор окна (опционально, для отладки)
        """
        t0 = datetime.now()
        t_cap = datetime.now()
        ts = t_cap.strftime("%Y%m%d_%H%M%S_%f")[:-3]
        self._process_screenshot(
            screenshot=screenshot,
            window_handle=window_handle,
            t0=t0,
            t_cap=t_cap,
            ts=ts,
        )

    def _process_screenshot(
        self,
        *,
        screenshot,
        window_handle: int | None,
        t0: datetime,
        t_cap: datetime,
        ts: str,
    ):
        """Внутренний метод для полной обработки скриншота.
        
        Выполняет полный цикл: OCR -> группировка -> перевод -> размещение -> рендеринг -> вывод.
        Измеряет время каждого этапа для логирования производительности.
        
        Args:
            screenshot: Объект Screenshot с изображением
            window_handle: Дескриптор окна (для отладки)
            t0: Время начала обработки
            t_cap: Время завершения захвата
            ts: Временная метка для отладочных файлов
        """
        log = get_logger()

        # В режиме отладки сохраняем исходный скриншот в .tmp для проверки
        if self.debug:
            try:
                self._debug_dir.mkdir(parents=True, exist_ok=True)
                out_path = self._debug_dir / f"capture_{ts}.png"
                if screenshot.image is not None:
                    cv2.imwrite(str(out_path), screenshot.image)
            except Exception as exc:  # noqa: BLE001
                # Отладочные артефакты никогда не должны прерывать основной процесс
                log.err("app", f"Debug capture save failed: {exc}")

        # Показываем индикатор загрузки сразу же
        try:
            self.output.show_loading(screenshot.window_rect)
        except Exception as exc:  # noqa: BLE001
            log.err("app", f"Loading overlay failed: {exc}")

        # Этап 1: Распознавание текста (OCR)
        log.info("app", "Running OCR ...")
        ocr_result = self.ocr.recognize(screenshot)
        t_ocr = datetime.now()
        # Проверяем, не отменил ли пользователь операцию
        if getattr(self.output, "cancel_requested", False):
            log.warn("app", "Cancelled during OCR.")
            return
        log.info(
            "app",
            f"OCR done: elements={len(ocr_result.elements)}, "
            f"text_len={len(ocr_result.full_text) if ocr_result.full_text else 0}",
        )

        # Этап 2: Группировка текстовых элементов
        log.info("app", "Grouping OCR blocks ...")
        grouped_ocr = self.text_grouping.group(screenshot, ocr_result)
        t_group = datetime.now()
        log.info("app", f"Grouping done: elements={len(grouped_ocr.elements)}")

        # Этап 3: Перевод текста
        texts = [e.text for e in grouped_ocr.elements]
        if texts:
            log.info("app", "Translating ...")

        t_trans_start = datetime.now()
        request_dump = self._build_translation_request_dump(
            texts=texts,
            source_lang=self.source_lang,
            target_lang=self.target_lang,
        )
        # Создаём отладочный файл до перевода (на случай зависания)
        debug_translation_path = self._debug_init_translation_file(
            ts=ts,
            window_handle=window_handle,
            source_lang=self.source_lang,
            target_lang=self.target_lang,
            original_texts=texts,
            request_dump=request_dump,
        )
        translation_error: str | None = None
        try:
            # Выполняем пакетный перевод всех текстов
            translations = self.translator.translate_batch(
                texts=texts,
                source_lang=self.source_lang,
                target_lang=self.target_lang,
            )
        except Exception as exc:  # noqa: BLE001
            # При ошибке перевода используем оригинальный текст
            translation_error = str(exc)
            log.err("app", f"Translation failed, fallback to OCR text: {exc}")
            translations = texts
        t_trans = datetime.now()

        # Сохраняем результаты перевода в отладочный файл
        if debug_translation_path is not None:
            self._debug_append_translation_file(
                path=debug_translation_path,
                original_texts=texts,
                translated_texts=translations,
                error=translation_error,
            )
        else:
            # Если файл не был создан заранее, создаём его сейчас
            self._debug_save_translation(
                ts=ts,
                window_handle=window_handle,
                source_lang=self.source_lang,
                target_lang=self.target_lang,
                original_texts=texts,
                request_dump=request_dump,
                translated_texts=translations,
            )
        
        # Этап 4: Расчёт размещения текста
        log.info("app", "Calculating layout ...")
        layouts = self.layout.calculate(screenshot, grouped_ocr, translations)

        # Этап 5: Отрисовка результата
        t_layout = datetime.now()
        log.info("app", "Rendering ...")
        img = self.renderer.render(screenshot, layouts)

        # В режиме отладки сохраняем финальное изображение в .tmp
        if self.debug:
            try:
                self._debug_dir.mkdir(parents=True, exist_ok=True)
                out_path = self._debug_dir / f"result_{ts}.png"
                if img is not None:
                    cv2.imwrite(str(out_path), img)
            except Exception as exc:  # noqa: BLE001
                log.err("app", f"Debug result save failed: {exc}")

        # Этап 6: Отображение результата
        try:
            self.output.show(img, screenshot.window_rect)
            # Проверяем, не отменил ли пользователь операцию
            if getattr(self.output, "cancel_requested", False):
                log.warn("app", "Cancelled after render.")
                return
        except Exception as exc:  # noqa: BLE001
            log.err("app", f"Output failed: {exc}")
        
        # Логируем время выполнения каждого этапа
        t_done = datetime.now()
        log.info(
            "app",
            "Done. "
            f"(capture {(t_cap-t0).total_seconds():.3f}s, "
            f"ocr {(t_ocr-t_cap).total_seconds():.3f}s, "
            f"group {(t_group-t_ocr).total_seconds():.3f}s, "
            f"translate {(t_trans-t_trans_start).total_seconds():.3f}s, "
            f"layout {(t_layout-t_trans).total_seconds():.3f}s, "
            f"render {(t_done-t_layout).total_seconds():.3f}s, "
            f"total {(t_done-t0).total_seconds():.3f}s)",
        )
