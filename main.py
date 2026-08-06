"""Точка входа и главный цикл OCR overlay.

Глобальные hotkey могут вызываться внутренними потоками библиотеки ``keyboard``.
Поэтому обработчики только помещают команды в очередь. Главный поток забирает
команды из очереди и выполняет Tkinter region selector, а тяжёлые OCR/translation
операции передаёт единственному рабочему потоку.
"""

from __future__ import annotations

import queue
import sys
import threading
import warnings
from enum import Enum
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from common.models import Screenshot
from core import window_manager
from core.cancellation import CancellationToken
from core.config_loader import load_config_json
from core.dpi import enable_dpi_awareness
from core.hotkeys import HotkeyManager
from core.logger import get_logger, set_level
from core.module_manager import build_app_controller
from modules.screenshot.region_selector import RegionSelector


class AppState(str, Enum):
    """Явные состояния жизненного цикла приложения."""

    IDLE = "idle"
    SELECTING = "selecting"
    PROCESSING = "processing"
    SHOWING = "showing"
    CANCELLING = "cancelling"
    SHUTDOWN = "shutdown"


class ApplicationRuntime:
    """Последовательно обрабатывает UI-команды и управляет worker-потоком.

    Одновременный запуск двух pipeline запрещён. Это важно не только для UI:
    многие OCR-модели и HTTP-сессии backend не гарантируют потокобезопасность.
    """

    def __init__(self, config_path: Path) -> None:
        """Загрузить конфигурацию, собрать контроллер и зарегистрировать hotkey."""
        self.config_path = config_path
        self.config = load_config_json(config_path)
        set_level(getattr(self.config, "log_level", "info"))
        self.log = get_logger()
        self.controller = build_app_controller(self.config)
        self.region_selector = RegionSelector()
        self.hotkeys = HotkeyManager()
        self.commands: queue.Queue[str] = queue.Queue()
        self._state = AppState.IDLE
        self._state_lock = threading.Lock()
        self._worker: threading.Thread | None = None
        self._token: CancellationToken | None = None
        self._register_hotkeys()

    @property
    def state(self) -> AppState:
        """Текущее состояние приложения с потокобезопасным чтением."""
        with self._state_lock:
            return self._state

    def _set_state(self, state: AppState) -> None:
        """Атомарно изменить состояние приложения."""
        with self._state_lock:
            self._state = state

    def _enqueue(self, command: str) -> None:
        """Передать команду из callback hotkey в главный поток."""
        self.commands.put(command)

    def _register_hotkeys(self) -> None:
        """Перерегистрировать hotkey согласно актуальной конфигурации."""
        self.hotkeys.clear()
        bindings = (
            (self.config.hotkey, "translate"),
            (getattr(self.config, "hotkey_copy_text", "ctrl+alt+F7"), "copy"),
            (getattr(self.config, "hotkey_reload_config", "ctrl+shift+F7"), "reload"),
        )
        for hotkey, command in bindings:
            # Аргумент по умолчанию фиксирует command на текущей итерации цикла.
            self.hotkeys.register(hotkey, lambda value=command: self._enqueue(value))
            self.log.info("main", f"Hotkey '{hotkey}' registered for {command}.")

    def _can_start(self) -> bool:
        """Зарезервировать приложение для новой операции, если оно свободно."""
        with self._state_lock:
            if self._state not in (AppState.IDLE, AppState.SHOWING):
                return False
            # После тайм-аута библиотечный вызов может ещё завершаться в daemon-потоке.
            # Новый pipeline нельзя запускать поверх такого вызова.
            if self.controller.has_active_operations:
                return False
            self._state = AppState.PROCESSING
            return True

    def _resolve_window(self) -> int | None:
        """Найти активное или указанное в конфигурации окно."""
        if not self.config.target_exe:
            return window_manager.get_active_window()
        hwnd = window_manager.find_window_by_process_name(self.config.target_exe)
        if hwnd is None:
            hwnd = window_manager.find_window_by_exe(
                exe_name=self.config.target_exe,
                title_hint=self.config.window_title_hint,
            )
        return hwnd

    def _select_region(self) -> Screenshot | None:
        """Выбрать область экрана в главном потоке и создать Screenshot."""
        self._set_state(AppState.SELECTING)
        selection = self.region_selector.select()
        if selection is None:
            self._set_state(AppState.IDLE)
            return None
        return Screenshot(
            image=selection.image_bgr,
            width=selection.rect.width,
            height=selection.rect.height,
            scale=1.0,
            window_rect=selection.rect,
        )

    def _start_capture(self, *, copy_only: bool) -> None:
        """Подготовить источник изображения и запустить фоновый pipeline."""
        if not self._can_start():
            self.log.info("main", f"Application is busy ({self.state.value}); trigger ignored.")
            return

        output = self.controller.output
        try:
            # Новый запуск должен убрать результат предыдущего overlay.
            output.close(wait_s=0.1, reset=True)
        except Exception:
            pass

        screenshot = None
        hwnd = None
        if str(getattr(self.config, "capture_mode", "window")).lower() == "region":
            # Tkinter должен создаваться главным потоком, поэтому выбор выполняется
            # до запуска worker, а уже готовое изображение передаётся контроллеру.
            screenshot = self._select_region()
            if screenshot is None:
                return
            self._set_state(AppState.PROCESSING)
        else:
            hwnd = self._resolve_window()
            if hwnd is None:
                self.log.warn("main", f"Window for '{self.config.target_exe}' not found.")
                self._set_state(AppState.IDLE)
                return

        token = CancellationToken()
        self._token = token
        output.set_cancel_callback(lambda: self._cancel(token))
        controller = self.controller

        def work() -> None:
            """Выполнить один из четырёх сценариев захвата/копирования."""
            try:
                if screenshot is not None:
                    if copy_only:
                        controller.process_screenshot_copy(screenshot, token=token)
                    else:
                        controller.process_screenshot(screenshot, token=token)
                elif copy_only:
                    controller.process_copy_text(hwnd, token=token)
                else:
                    controller.process(hwnd, token=token)
            except Exception as exc:
                self.log.error("main", f"Processing failed: {exc}")
                try:
                    output.close(wait_s=0.2, reset=True)
                except Exception:
                    pass
            finally:
                # Callback хранит token текущего запуска, поэтому его обязательно
                # нужно снять перед переходом к следующей операции.
                output.set_cancel_callback(None)
                self._token = None
                self._set_state(
                    AppState.IDLE if token.is_cancelled else AppState.SHOWING
                )

        self._worker = threading.Thread(
            target=work, name="ocr-overlay-pipeline", daemon=True
        )
        self._worker.start()

    def _cancel(self, token: CancellationToken) -> None:
        """Принять отмену из UI-потока overlay."""
        token.cancel("Отменено пользователем")
        self._set_state(AppState.CANCELLING)

    def _reload(self) -> None:
        """Пересобрать контроллер и hotkey без перезапуска процесса."""
        if not self._can_start():
            self.log.warn("main", "Application is busy; config reload ignored.")
            return
        old_controller = self.controller

        def work() -> None:
            """Загрузить модели вне главного цикла, так как сборка может быть долгой."""
            try:
                new_config = load_config_json(self.config_path)
                set_level(getattr(new_config, "log_level", "info"))
                new_controller = build_app_controller(new_config)
                old_controller.output.close(wait_s=0.5, reset=True)
                self.config = new_config
                self.controller = new_controller
                self._register_hotkeys()
                self.log.info("main", "Config reloaded.")
            except Exception as exc:
                self.log.error("main", f"Config reload failed: {exc}")
            finally:
                self._set_state(AppState.IDLE)

        self._worker = threading.Thread(
            target=work, name="ocr-overlay-reload", daemon=True
        )
        self._worker.start()

    def run(self) -> None:
        """Запустить главный цикл обработки команд hotkey."""
        self.log.info("main", "Press Ctrl+C in this console to quit.")
        try:
            while self.state != AppState.SHUTDOWN:
                try:
                    # Короткий timeout позволяет главному потоку обработать Ctrl+C.
                    command = self.commands.get(timeout=0.1)
                except queue.Empty:
                    continue
                if command == "translate":
                    self._start_capture(copy_only=False)
                elif command == "copy":
                    self._start_capture(copy_only=True)
                elif command == "reload":
                    self._reload()
        except KeyboardInterrupt:
            pass
        finally:
            self.shutdown()

    def shutdown(self) -> None:
        """Отменить обработку и best-effort освободить UI-ресурсы."""
        self._set_state(AppState.SHUTDOWN)
        if self._token is not None:
            self._token.cancel("Приложение завершает работу")
        self.hotkeys.clear()
        try:
            self.controller.output.close(wait_s=0.5, reset=True)
        except Exception:
            pass
        worker = self._worker
        if worker and worker.is_alive():
            worker.join(timeout=2.0)


def main() -> None:
    """Настроить процесс и запустить runtime."""
    warnings.filterwarnings("ignore", message=".*pin_memory.*")
    # DPI awareness важно установить до создания Tkinter и Win32 окон.
    enable_dpi_awareness()
    ApplicationRuntime(ROOT / "config.json").run()


if __name__ == "__main__":
    main()
