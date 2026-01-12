"""Менеджер модулей.

Отвечает за создание и подключение конкретных реализаций модулей к интерфейсам.
На основе конфигурации выбирает нужные реализации и создаёт контроллер приложения.
"""
from core.app_controller import AppController
from core.config import AppConfig
from modules.layout.dummy import DummyLayout
from modules.layout.linefit import LineFitLayout
from modules.ocr.dummy import DummyOCR
from modules.ocr.easyocr_ocr import EasyOCREngine
from modules.ocr.hf_trocr import HFTrocrOCR, HFTrocrConfig
from modules.ocr.paddleocr_ocr import PaddleOCREngine
from modules.ocr.tesseract_ocr import TesseractOCR
from modules.output.file_output import FileOutput
from modules.render.basic import BasicRenderer
from modules.screenshot.composite import CompositeScreenshot
from modules.text_grouping.dummy import DummyTextGrouping
from modules.text_grouping.spatial import SpatialTextGrouping
from modules.translation.dummy import DummyTranslator
from modules.translation.hf_translator import HFTranslator


def build_app_controller(config: AppConfig) -> AppController:
    """Создаёт контроллер приложения с реализациями модулей на основе конфигурации.
    
    Функция-фабрика, которая:
    1. Читает параметры из конфигурации
    2. Создаёт соответствующие реализации модулей (OCR, перевод, группировка и т.д.)
    3. Собирает их в контроллер приложения
    
    Args:
        config: Конфигурация приложения с параметрами выбора модулей
    
    Returns:
        AppController с настроенными модулями
    
    Raises:
        RuntimeError: Если выбранный модуль не может быть создан (например, отсутствуют зависимости)
    """
    # Создаём модуль захвата скриншотов (использует несколько методов с fallback)
    screenshot = CompositeScreenshot()
    # Определяем режим отладки из уровня логирования
    debug = getattr(config, "log_level", "info").lower() == "debug"
    
    # Получаем настройку использования GPU для OCR
    use_gpu_ocr = bool(getattr(config, "use_gpu_ocr", False))
    
    # Создаём модуль OCR в зависимости от выбранного бэкенда
    if config.ocr_backend.lower() == "easyocr":
        ocr = EasyOCREngine(languages=["en", "ru"], gpu=use_gpu_ocr)
    elif config.ocr_backend.lower() == "hf_trocr":
        # HuggingFace TrOCR (нейросетевая модель)
        # Определяем устройство: "cuda" если GPU включен и доступен, иначе "cpu"
        import torch
        device = "cuda" if (use_gpu_ocr and torch.cuda.is_available()) else "cpu"
        # Получаем параметры разбиения изображения из конфига (если есть)
        split_image = bool(getattr(config, "hf_trocr_split_image", True))
        max_image_size = int(getattr(config, "hf_trocr_max_image_size", 512))
        overlap_pixels = int(getattr(config, "hf_trocr_overlap_pixels", 50))
        ocr = HFTrocrOCR(
            config=HFTrocrConfig(
                model_id=config.hf_ocr_model,
                device=device,
                split_image=split_image,
                max_image_size=max_image_size,
                overlap_pixels=overlap_pixels,
            )
        )
    elif config.ocr_backend.lower() == "paddleocr":
        # PaddleOCR (рекомендуется, хорошая поддержка кириллицы)
        # Примечание: PaddleOCR имеет разные API в разных версиях. Обёртка адаптируется автоматически.
        ocr = PaddleOCREngine(
            lang=getattr(config, "paddleocr_lang", "ru"),
            use_angle_cls=True,  # Использовать классификацию угла наклона текста
            use_gpu=use_gpu_ocr,  # Использовать GPU, если включено в конфигурации
            show_log=False,  # Не показывать логи PaddleOCR
            debug=debug,  # Режим отладки для сохранения промежуточных результатов
        )
    elif config.ocr_backend.lower() == "doctr":
        # docTR (детекция + распознавание, structured output)
        try:
            from modules.ocr.doctr_ocr import DoctrConfig, DoctrOCREngine
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                "docTR выбран как ocr_backend='doctr', но пакет 'python-doctr' не установлен. "
                "Установите: pip install \"python-doctr[torch]\""
            ) from exc

        det_arch = getattr(config, "doctr_det_arch", "db_resnet50")
        reco_arch = getattr(config, "doctr_reco_arch", "crnn_vgg16_bn")
        assume_straight = bool(getattr(config, "doctr_assume_straight_pages", True))

        ocr = DoctrOCREngine(
            config=DoctrConfig(
                det_arch=det_arch,
                reco_arch=reco_arch,
                pretrained=True,
                assume_straight_pages=assume_straight,
            ),
            use_gpu=use_gpu_ocr,
            debug=debug,
        )
    else:
        # Tesseract OCR (классический вариант, требует установки Tesseract)
        # Tesseract не поддерживает GPU напрямую через этот интерфейс
        ocr = TesseractOCR(lang="eng")

    # Параметры для группировки и размещения текста
    merge_lines = bool(getattr(config, "merge_lines", True))
    font_path = getattr(config, "font_path", r"C:/Windows/Fonts/arial.ttf")
    autowrap_scale = float(getattr(config, "autowrap_multiline_font_scale", 0.5))
    layout_backend = str(getattr(config, "layout_backend", "dummy")).lower().strip()
    linefit_coeff = float(getattr(config, "linefit_shrink_coeff", 0.95))

    # Создаём модуль группировки текста
    if getattr(config, "text_grouping_backend", "spatial").lower() == "dummy":
        # Без группировки - каждый элемент обрабатывается отдельно
        text_grouping = DummyTextGrouping()
    else:
        # Пространственная группировка - объединяет близкие элементы
        font_size_tolerance = float(getattr(config, "font_size_tolerance", 0.2))
        text_grouping = SpatialTextGrouping(
            enable_paragraph_merge=merge_lines,
            font_size_tolerance=font_size_tolerance,
        )

    # Создаём модуль перевода в зависимости от выбранного бэкенда
    if config.translation_backend.lower() == "argos":
        try:
            from modules.translation.argos import ArgosTranslator
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                "Argos translation selected, но пакет argostranslate не установлен. "
                "Установите его (Python <=3.11) или смените translation_backend на 'hf'."
            ) from exc
        # Argos Translate (локальный перевод, работает офлайн)
        translator = ArgosTranslator(
            auto_install=True,  # Автоматически устанавливать модели при отсутствии
            local_model_path=getattr(config, "argos_model_path", None),  # Путь к локальной модели
        )
    elif config.translation_backend.lower() == "hf":
        # HuggingFace Transformers (нейросетевые модели перевода)
        # Получаем настройку использования GPU для перевода
        use_gpu_translation = bool(getattr(config, "use_gpu_translation", False))
        translator = HFTranslator(
            model_id=config.hf_translation_model,
            source_lang=config.source_lang,
            target_lang=config.target_lang,
            # Если мы объединяем несколько строк в один блок (содержит '\n'), сохраняем переносы строк
            preserve_linebreaks=merge_lines,
            use_gpu=use_gpu_translation,  # Использовать GPU, если включено в конфигурации
        )
    elif config.translation_backend.lower() == "googletrans":
        # googletrans (неофициальный онлайн API Google Translate)
        try:
            from modules.translation.googletrans import GoogleTransTranslator
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                "Googletrans translation selected, но пакет googletrans не установлен. "
                "Установите его (pip install googletrans==4.0.0-rc1) или смените translation_backend."
            ) from exc
        service_urls = getattr(config, "googletrans_service_urls", ["translate.googleapis.com"])
        translator = GoogleTransTranslator(service_urls=service_urls)
    elif config.translation_backend.lower() == "yandex":
        # Yandex Cloud Translate API (онлайн)
        try:
            from modules.translation.yandex_translate import YandexTranslator, YandexTranslateConfig
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                "Yandex translation selected, но пакет 'requests' или модуль yandex_translate не найден. "
                "Установите зависимости из requirements.txt."
            ) from exc

        translator = YandexTranslator(
            config=YandexTranslateConfig(
                endpoint=getattr(
                    config,
                    "yandex_translate_endpoint",
                    "https://translate.api.cloud.yandex.net/translate/v2/translate",
                ),
                api_key=getattr(config, "yandex_translate_api_key", None),
                iam_token=getattr(config, "yandex_translate_iam_token", None),
                folder_id=getattr(config, "yandex_translate_folder_id", None),
                timeout_s=float(getattr(config, "yandex_translate_timeout_s", 20.0)),
            )
        )
    elif config.translation_backend.lower() == "ollama":
        # Ollama (локальный/удалённый LLM сервер)
        try:
            from modules.translation.ollama_translate import OllamaTranslator, OllamaTranslateConfig
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                "Ollama translation selected, но пакет 'requests' или модуль ollama_translate не найден. "
                "Установите зависимости из requirements.txt."
            ) from exc

        translator = OllamaTranslator(
            config=OllamaTranslateConfig(
                url=getattr(config, "ollama_url", "127.0.0.1:11434"),
                model=getattr(config, "ollama_model", ""),
                prompt=getattr(config, "ollama_prompt", ""),
                timeout_s=float(getattr(config, "ollama_timeout_s", 60.0)),
            )
        )
    else:
        # Заглушка - возвращает оригинальный текст без перевода
        translator = DummyTranslator()

    # Создаём модуль расчёта размещения текста
    if layout_backend == "linefit":
        layout = LineFitLayout(font_path=font_path, shrink_coeff=linefit_coeff)
    else:
        layout = DummyLayout(font_path=font_path, autowrap_multiline_font_scale=autowrap_scale)
    # Создаём модуль отрисовки результата
    renderer = BasicRenderer(
        font_path=font_path,
        colorize_text=bool(getattr(config, "renderer_colorize_text", True)),
        contrast_threshold=float(getattr(config, "renderer_contrast_threshold", 15.0)),
        background_mode=str(getattr(config, "renderer_background_mode", "blur")),
    )

    # Создаём модуль вывода результата
    if getattr(config, "output_backend", "file") == "overlay":
        # Отложенный импорт, чтобы не создавать ресурсы overlay, если они не нужны
        from modules.output.overlay_window import OverlayWindow
        # Оверлей поверх окна (прозрачное наложение)
        output = OverlayWindow()
    else:
        # Сохранение в файлы изображений
        output = FileOutput(directory="outputs")

    overlay_close_delay_s = float(getattr(config, "overlay_close_delay_s", 2.0))

    return AppController(
        screenshot=screenshot,
        ocr=ocr,
        text_grouping=text_grouping,
        translator=translator,
        layout=layout,
        renderer=renderer,
        output=output,
        debug=debug,
        overlay_close_delay_s=overlay_close_delay_s,
        source_lang=config.source_lang,
        target_lang=config.target_lang,
    )
