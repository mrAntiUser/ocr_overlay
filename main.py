"""Точка входа для приложения OCR overlay.

Этот модуль инициализирует приложение, регистрирует горячие клавиши и запускает
основной цикл обработки. При нажатии горячей клавиши выполняется захват экрана,
распознавание текста, перевод и отображение результата.
"""
import sys
import warnings
from pathlib import Path
import threading

# Добавляем корневую директорию проекта в sys.path для корректной работы импортов
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.config import AppConfig
from core.hotkeys import HotkeyManager
from core.logger import set_level, get_logger
from core.module_manager import build_app_controller
from core import window_manager
from modules.screenshot.region_selector import RegionSelector


def main():
    """Главная функция приложения.
    
    Инициализирует конфигурацию, создаёт контроллер приложения, регистрирует
    горячие клавиши и запускает бесконечный цикл ожидания нажатий.
    
    Процесс работы:
    1. Загружает конфигурацию из AppConfig
    2. Настраивает уровень логирования
    3. Создаёт контроллер приложения со всеми модулями
    4. Регистрирует глобальную горячую клавишу
    5. При нажатии горячей клавиши запускает обработку в отдельном потоке
    6. Обработка включает: захват -> OCR -> группировка -> перевод -> отображение
    """
    # Подавляем предупреждения torch о pin_memory при работе на CPU
    warnings.filterwarnings("ignore", message=".*pin_memory.*")

    # Инициализация конфигурации и компонентов
    config = AppConfig()
    set_level(getattr(config, "log_level", "info"))
    log = get_logger()
    log.debug("main", f"Log level set to: {log.level}")
    controller = build_app_controller(config)
    region_selector = RegionSelector()
    hotkeys = HotkeyManager()
    
    # Блокировка для предотвращения параллельной обработки нескольких запросов
    processing_lock = threading.Lock()
    # Флаг состояния обработки (используется словарь для передачи по ссылке)
    is_processing = {"flag": False}

    def on_trigger():
        """Обработчик нажатия горячей клавиши.
        
        Выполняется при нажатии зарегистрированной горячей клавиши.
        Запускает процесс захвата и обработки в отдельном потоке, чтобы
        не блокировать основной поток и не мешать обработке других событий.
        """
        # Проверяем, не выполняется ли уже обработка
        with processing_lock:
            if is_processing["flag"]:
                log.info("main", "Already processing, skip trigger.")
                return
            is_processing["flag"] = True

        def work():
            """Внутренняя функция для выполнения работы в отдельном потоке.
            
            В зависимости от capture_mode:
            - "region": показывает интерактивный селектор области экрана
            - "window": захватывает указанное окно или активное окно
            """
            try:
                # Режим выбора области на экране
                if getattr(config, "capture_mode", "window").lower() == "region":
                    # Показываем интерактивный селектор области
                    sel = region_selector.select()
                    if sel is None:
                        log.info("main", "Region selection cancelled.")
                        return
                    from common.models import Screenshot

                    # Создаём объект Screenshot из выбранной области
                    screenshot = Screenshot(
                        image=sel.image_bgr,
                        width=sel.rect.width,
                        height=sel.rect.height,
                        scale=1.0,
                        window_rect=sel.rect,
                    )
                    # Обрабатываем скриншот (OCR + перевод + отображение)
                    controller.process_screenshot(screenshot, window_handle=None)
                    log.info("main", "Captured region and displayed frame.")
                else:
                    # Режим захвата окна
                    # Если target_exe не указан, используем активное окно
                    if not config.target_exe:
                        hwnd = window_manager.get_active_window()
                        log.info("main", f"Using active window hwnd={hwnd}")
                    else:
                        # Ищем окно по имени процесса
                        hwnd = window_manager.find_window_by_process_name(config.target_exe)
                        if hwnd is None:
                            # Если не найдено, пробуем найти по имени exe и заголовку
                            hwnd = window_manager.find_window_by_exe(
                                exe_name=config.target_exe,
                                title_hint=config.window_title_hint,
                            )
                    if hwnd is None:
                        log.warn("main", f"Window for '{config.target_exe}' not found. Open the app and try again.")
                        return

                    # Обрабатываем окно (захват + OCR + перевод + отображение)
                    controller.process(hwnd)
                    log.info("main", "Captured and displayed frame.")
            except Exception as exc:  # noqa: BLE001
                log.error("main", f"Failed to capture: {exc}")
            finally:
                # Снимаем флаг обработки в любом случае (успех или ошибка)
                with processing_lock:
                    is_processing["flag"] = False

        # Запускаем обработку в отдельном потоке (daemon=True - завершится при выходе)
        threading.Thread(target=work, daemon=True).start()

    def on_trigger_copy():
        """Обработчик горячей клавиши для OCR->clipboard (без перевода)."""
        with processing_lock:
            if is_processing["flag"]:
                log.info("main", "Already processing, skip trigger.")
                return
            is_processing["flag"] = True

        def work():
            try:
                if getattr(config, "capture_mode", "window").lower() == "region":
                    sel = region_selector.select()
                    if sel is None:
                        log.info("main", "Region selection cancelled.")
                        return
                    from common.models import Screenshot

                    screenshot = Screenshot(
                        image=sel.image_bgr,
                        width=sel.rect.width,
                        height=sel.rect.height,
                        scale=1.0,
                        window_rect=sel.rect,
                    )
                    controller.process_screenshot_copy(screenshot)
                    log.info("main", "Captured region and copied text.")
                else:
                    if not config.target_exe:
                        hwnd = window_manager.get_active_window()
                        log.info("main", f"Using active window hwnd={hwnd}")
                    else:
                        hwnd = window_manager.find_window_by_process_name(config.target_exe)
                        if hwnd is None:
                            hwnd = window_manager.find_window_by_exe(
                                exe_name=config.target_exe,
                                title_hint=config.window_title_hint,
                            )
                    if hwnd is None:
                        log.warn("main", f"Window for '{config.target_exe}' not found. Open the app and try again.")
                        return

                    controller.process_copy_text(hwnd)
                    log.info("main", "Captured window and copied text.")
            except Exception as exc:  # noqa: BLE001
                log.error("main", f"Failed to copy text: {exc}")
            finally:
                with processing_lock:
                    is_processing["flag"] = False

        threading.Thread(target=work, daemon=True).start()

    # Регистрируем горячую клавишу из конфигурации
    hotkeys.register(config.hotkey, on_trigger)
    log.info("main", f"Hotkey '{config.hotkey}' registered. Press it to capture.")
    hotkeys.register(getattr(config, "hotkey_copy_text", "ctrl+alt+F7"), on_trigger_copy)
    log.info("main", f"Hotkey '{getattr(config, 'hotkey_copy_text', 'ctrl+alt+F7')}' registered. Press it to copy text.")
    log.info("main", "Press Ctrl+C in this console to quit.")
    # Запускаем бесконечный цикл ожидания горячих клавиш
    hotkeys.run_forever()


if __name__ == "__main__":
    main()

