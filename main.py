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
from core.config_loader import load_config_json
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
    1. Загружает конфигурацию из config.json (если существует) или использует значения по умолчанию
    2. Настраивает уровень логирования согласно конфигурации
    3. Создаёт контроллер приложения со всеми модулями (OCR, перевод, группировка и т.д.)
    4. Инициализирует компоненты (селектор области, менеджер горячих клавиш)
    5. Регистрирует глобальные горячие клавиши:
       - hotkey: захват и перевод
       - hotkey_copy_text: быстрый захват и копирование в буфер обмена
       - hotkey_reload_config: перезагрузка конфигурации
    6. Запускает бесконечный цикл ожидания нажатий горячих клавиш
    7. При нажатии горячей клавиши запускает обработку в отдельном потоке
    
    Обработка включает:
    - Захват (окно или область) -> OCR -> группировка -> перевод -> отображение
    - Или для копирования: захват -> OCR -> группировка -> копирование в буфер
    
    Примечания:
    - Приложение работает до получения KeyboardInterrupt (Ctrl+C)
    - Все обработки выполняются в отдельных потоках, чтобы не блокировать основной поток
    - Используется блокировка для предотвращения параллельной обработки нескольких запросов
    """
    # Подавляем предупреждения torch о pin_memory при работе на CPU
    warnings.filterwarnings("ignore", message=".*pin_memory.*")

    # Инициализация конфигурации и компонентов
    config_path = ROOT / "config.json"
    config = load_config_json(config_path)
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

    def register_hotkeys():
        """Регистрирует все горячие клавиши согласно текущей конфигурации.
        
        Очищает ранее зарегистрированные горячие клавиши и регистрирует новые:
        - hotkey: основная горячая клавиша для захвата и перевода
        - hotkey_copy_text: горячая клавиша для быстрого копирования текста
        - hotkey_reload_config: горячая клавиша для перезагрузки конфигурации
        
        Примечание: Вызывается при старте приложения и после перезагрузки конфигурации.
        """
        hotkeys.clear()
        # Основная горячая клавиша для захвата и перевода
        hotkeys.register(config.hotkey, on_trigger)
        log.info("main", f"Hotkey '{config.hotkey}' registered. Press it to capture.")

        # Горячая клавиша для быстрого копирования текста в буфер обмена
        hk_copy = getattr(config, "hotkey_copy_text", "ctrl+alt+F7")
        hotkeys.register(hk_copy, on_trigger_copy)
        log.info("main", f"Hotkey '{hk_copy}' registered. Press it to copy text.")

        # Горячая клавиша для перезагрузки конфигурации из config.json
        hk_reload = getattr(config, "hotkey_reload_config", "ctrl+shift+F7")
        hotkeys.register(hk_reload, on_reload_config)
        log.info("main", f"Hotkey '{hk_reload}' registered. Press it to reload config.json.")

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
        """Обработчик горячей клавиши для быстрого копирования текста в буфер обмена.
        
        Выполняется при нажатии hotkey_copy_text. Запускает упрощённый процесс:
        захват -> OCR -> группировка -> копирование в буфер обмена (без перевода).
        
        Процесс работы:
        1. Проверяет, не выполняется ли уже обработка (защита от параллельных вызовов)
        2. В зависимости от capture_mode:
           - "region": показывает интерактивный селектор области
           - "window": захватывает указанное окно или активное окно
        3. Выполняет OCR и группировку текста
        4. Копирует распознанный текст в буфер обмена
        5. Показывает сообщение "copied" в overlay с автозакрытием
        """
        with processing_lock:
            if is_processing["flag"]:
                log.info("main", "Already processing, skip trigger.")
                return
            is_processing["flag"] = True

        def work():
            """Внутренняя функция для выполнения копирования в отдельном потоке.
            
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
                    # Обрабатываем скриншот (OCR + группировка + копирование в буфер)
                    controller.process_screenshot_copy(screenshot)
                    log.info("main", "Captured region and copied text.")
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

                    # Обрабатываем окно (захват + OCR + группировка + копирование в буфер)
                    controller.process_copy_text(hwnd)
                    log.info("main", "Captured window and copied text.")
            except Exception as exc:  # noqa: BLE001
                log.error("main", f"Failed to copy text: {exc}")
            finally:
                # Снимаем флаг обработки в любом случае (успех или ошибка)
                with processing_lock:
                    is_processing["flag"] = False

        # Запускаем обработку в отдельном потоке (daemon=True - завершится при выходе)
        threading.Thread(target=work, daemon=True).start()

    def on_reload_config():
        """Обработчик горячей клавиши для перезагрузки конфигурации из config.json.
        
        Выполняется при нажатии hotkey_reload_config. Перечитывает config.json и применяет
        новые настройки без перезапуска приложения.
        
        Процесс работы:
        1. Проверяет, не выполняется ли уже обработка (защита от параллельных вызовов)
        2. Загружает новую конфигурацию из config.json
        3. Обновляет уровень логирования
        4. Пытается закрыть открытый overlay (если есть)
        5. Пересобирает контроллер приложения с новой конфигурацией
        6. Перерегистрирует горячие клавиши (включая новую hotkey_reload_config)
        
        Примечания:
        - Если config.json не существует или содержит ошибки, используются значения по умолчанию
        - Все ошибки логируются, но не прерывают работу приложения
        - Горячие клавиши перерегистрируются автоматически, включая саму hotkey_reload_config
        """
        with processing_lock:
            if is_processing["flag"]:
                log.warn("main", "Already processing, skip config reload.")
                return
            is_processing["flag"] = True

        def work():
            """Внутренняя функция для выполнения перезагрузки конфигурации в отдельном потоке."""
            nonlocal config, controller
            try:
                # Загружаем новую конфигурацию из config.json
                new_cfg = load_config_json(config_path)
                # Обновляем уровень логирования согласно новой конфигурации
                set_level(getattr(new_cfg, "log_level", "info"))
                
                # Попытка закрыть старый overlay, если он открыт (best-effort)
                try:
                    out = getattr(controller, "output", None)
                    hwnd = getattr(out, "hwnd", None)
                    if hwnd:
                        import win32gui  # type: ignore
                        import win32con  # type: ignore

                        if win32gui.IsWindow(hwnd):
                            # Отправляем сообщение о закрытии окна
                            win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
                except Exception:
                    # Игнорируем ошибки при закрытии overlay
                    pass

                # Пересобираем контроллер с новой конфигурацией
                controller = build_app_controller(new_cfg)
                config = new_cfg
                log.info("main", "Config reloaded and controller rebuilt.")
                # Перерегистрируем горячие клавиши (включая новую hotkey_reload_config)
                register_hotkeys()
            except Exception as exc:  # noqa: BLE001
                log.error("main", f"Failed to reload config: {exc}")
            finally:
                # Снимаем флаг обработки в любом случае (успех или ошибка)
                with processing_lock:
                    is_processing["flag"] = False

        # Запускаем перезагрузку в отдельном потоке (daemon=True - завершится при выходе)
        threading.Thread(target=work, daemon=True).start()

    # Регистрируем горячие клавиши из конфигурации (включая reload)
    register_hotkeys()
    log.info("main", "Press Ctrl+C in this console to quit.")
    # Запускаем бесконечный цикл ожидания горячих клавиш
    hotkeys.run_forever()


if __name__ == "__main__":
    main()

