"""Модуль перевода на основе Argos Translate.

Argos Translate - это офлайн-переводчик, который работает без интернет-соединения
после установки языковых моделей. Модели устанавливаются локально и используются
для перевода на устройстве пользователя.

Преимущества:
- Работает офлайн (не требует интернет после установки моделей)
- Быстрый и лёгкий
- Не требует GPU

Недостатки:
- Требует Python ≤3.11 (ограничение библиотеки argostranslate)
- Требует установки языковых моделей (один раз, может занять время)
- Модели занимают место на диске

Примечание: Установка моделей выполняется в отдельном процессе с таймаутом,
чтобы избежать зависания основного приложения при проблемах с сетью.
"""
import subprocess
import sys
from pathlib import Path

from argostranslate import package, translate

from core.logger import get_logger
from common.interfaces import TranslationModule


class ArgosTranslator(TranslationModule):
    """Реализация переводчика на основе Argos Translate.
    
    Использует локальные модели Argos Translate для офлайн-перевода текста.
    Модели могут быть установлены автоматически из интернета или из локального файла.
    
    Особенности:
    - Автоматическая установка моделей при первом использовании (если включено)
    - Поддержка локальных моделей для офлайн-установки
    - Защита от повторных попыток установки при ошибках
    - Установка моделей в отдельном процессе с таймаутом
    """
    
    def __init__(
        self,
        auto_install: bool = True,
        auto_install_timeout_s: float = 180.0,
        local_model_path: str | None = None,
    ):
        """Инициализирует переводчик Argos Translate.
        
        Args:
            auto_install: Если True, автоматически загружает и устанавливает языковую пару
                         при первом использовании, если она не установлена.
                         Если False, вызовет ошибку при отсутствии модели.
            auto_install_timeout_s: Таймаут установки модели в секундах (по умолчанию 180.0).
                                   Используется для предотвращения зависания при проблемах с сетью.
            local_model_path: Путь к локальному файлу модели .argosmodel для офлайн-установки.
                            Если указан, модель будет установлена из этого файла вместо загрузки
                            из интернета. Полезно для офлайн-работы.
        
        Примечание:
            Установка моделей выполняется в отдельном процессе, чтобы не блокировать
            основное приложение при проблемах с сетью или долгой установке.
        """
        self.auto_install = auto_install
        self.auto_install_timeout_s = auto_install_timeout_s
        self.local_model_path = local_model_path
        self._install_failed_pairs: set[tuple[str, str]] = set()

    def _install_local_model_via_subprocess(self, model_path: str) -> None:
        """Устанавливает модель Argos из локального файла .argosmodel в отдельном процессе.
        
        Выполняет установку модели в отдельном Python процессе с таймаутом,
        чтобы избежать зависания основного приложения при проблемах с установкой.
        
        Args:
            model_path: Путь к файлу модели .argosmodel
        
        Raises:
            RuntimeError: При таймауте установки или ошибке установки модели
        
        Примечание:
            Метод используется для офлайн-установки предварительно скачанных моделей.
        """
        code = (
            "import argostranslate.package as package\n"
            f"package.install_from_path({model_path!r})\n"
        )
        try:
            get_logger().info(
                "argos",
                f"Installing local argos model from {model_path!r} (timeout {self.auto_install_timeout_s:.0f}s) ...",
            )
            subprocess.run(
                [sys.executable, "-c", code],
                check=True,
                capture_output=True,
                text=True,
                timeout=self.auto_install_timeout_s,
            )
            get_logger().info("argos", f"Local argos model installed from {model_path!r}.")
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(
                f"Argos local install timed out after {self.auto_install_timeout_s:.0f}s "
                f"for model file {model_path!r}. "
                "Рекомендуется установить argos-модель заранее (один раз) или увеличить таймаут."
            ) from exc
        except subprocess.CalledProcessError as exc:
            details = (exc.stderr or exc.stdout or "").strip()
            raise RuntimeError(
                f"Argos local install failed for model file {model_path!r}. {details}"
            ) from exc

    def _install_via_subprocess(self, source_lang: str, target_lang: str) -> None:
        """Устанавливает языковую пару Argos из интернета в отдельном процессе с таймаутом.
        
        Выполняет установку модели в отдельном Python процессе, чтобы избежать зависания
        основного приложения при проблемах с сетью или долгой загрузке.
        
        Процесс установки:
        1. Обновляет индекс доступных пакетов
        2. Находит пакет для указанной языковой пары
        3. Скачивает пакет
        4. Устанавливает пакет
        
        Args:
            source_lang: Исходный язык (код ISO 639-1, например "en")
            target_lang: Целевой язык (код ISO 639-1, например "ru")
        
        Raises:
            RuntimeError: При таймауте установки или ошибке установки модели
        
        Примечание:
            Внутренняя загрузка Argos может зависнуть при проблемах с сетью.
            Выполнение в отдельном процессе позволяет принудительно прервать процесс
            по таймауту и сохранить отзывчивость основного приложения.
        """
        code = (
            "import argostranslate.package as package\n"
            f"from_code={source_lang!r}\n"
            f"to_code={target_lang!r}\n"
            "package.update_package_index()\n"
            "available=package.get_available_packages()\n"
            "pkg=next(p for p in available if p.from_code==from_code and p.to_code==to_code)\n"
            "path=pkg.download()\n"
            "package.install_from_path(path)\n"
        )
        try:
            get_logger().info(
                "argos",
                f"Installing package {source_lang}->{target_lang} (timeout {self.auto_install_timeout_s:.0f}s) ...",
            )
            subprocess.run(
                [sys.executable, "-c", code],
                check=True,
                capture_output=True,
                text=True,
                timeout=self.auto_install_timeout_s,
            )
            get_logger().info("argos", f"Package {source_lang}->{target_lang} installed.")
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(
                f"Argos auto-install timed out after {self.auto_install_timeout_s:.0f}s "
                f"for {source_lang}->{target_lang}. "
                "Рекомендуется установить argos-модель заранее (один раз) или отключить auto_install."
            ) from exc
        except subprocess.CalledProcessError as exc:
            details = (exc.stderr or exc.stdout or "").strip()
            raise RuntimeError(
                f"Argos auto-install failed for {source_lang}->{target_lang}. {details}"
            ) from exc

    def _ensure_package(self, source_lang: str, target_lang: str):
        """Проверяет и при необходимости устанавливает языковую пару для перевода.
        
        Проверяет, установлена ли модель для указанной языковой пары. Если нет:
        - Если указан local_model_path, устанавливает из локального файла
        - Иначе, если auto_install=True, загружает и устанавливает из интернета
        - Иначе выбрасывает ошибку
        
        Защищает от повторных попыток установки при ошибках: если установка уже
        не удалась для этой пары языков, выбрасывает ошибку сразу.
        
        Args:
            source_lang: Исходный язык (код ISO 639-1)
            target_lang: Целевой язык (код ISO 639-1)
        
        Returns:
            Объект установленного пакета Argos
        
        Raises:
            RuntimeError: Если модель не установлена и не может быть установлена
                        (auto_install=False, файл не найден, ошибка установки)
        """
        for pkg in package.get_installed_packages():
            if pkg.from_code == source_lang and pkg.to_code == target_lang:
                return pkg

        if (source_lang, target_lang) in self._install_failed_pairs:
            raise RuntimeError(
                f"Argos auto-install previously failed for {source_lang}->{target_lang}. "
                "Не повторяю попытку в рамках текущего запуска."
            )

        # If local model path is configured, install from it (offline) instead of downloading.
        if self.local_model_path:
            model_path = Path(self.local_model_path).expanduser()
            if not model_path.is_file():
                raise RuntimeError(
                    f"Argos model file not found: {str(model_path)!r}. "
                    "Проверьте настройку AppConfig.argos_model_path."
                )
            try:
                self._install_local_model_via_subprocess(str(model_path))
            except Exception:
                self._install_failed_pairs.add((source_lang, target_lang))
                raise
        else:
            if not self.auto_install:
                raise RuntimeError(
                    f"Argos package for {source_lang}->{target_lang} not installed."
                )

            # Avoid hanging the main app on network downloads: do installation in subprocess with timeout.
            try:
                self._install_via_subprocess(source_lang, target_lang)
            except Exception:
                self._install_failed_pairs.add((source_lang, target_lang))
                raise

        # Re-check installed packages after install.
        for pkg in package.get_installed_packages():
            if pkg.from_code == source_lang and pkg.to_code == target_lang:
                return pkg

        if self.local_model_path:
            raise RuntimeError(
                f"Argos package for {source_lang}->{target_lang} is still not installed after local install "
                f"from {str(Path(self.local_model_path).expanduser())!r}. "
                "Возможно, файл модели предназначен для другой пары языков."
            )
        raise RuntimeError(
            f"Argos package for {source_lang}->{target_lang} still not installed after auto-install."
        )

    def translate_batch(self, texts, source_lang, target_lang):
        """Переводит список текстов пакетно с помощью Argos Translate.
        
        Переводит каждый текст отдельно, используя локальную модель Argos.
        При ошибке перевода возвращает оригинальный текст, чтобы не прерывать процесс.
        
        Args:
            texts: Список текстов для перевода. Пустой список возвращает пустой список.
            source_lang: Исходный язык (None = используется "en" по умолчанию)
            target_lang: Целевой язык (обязательный параметр)
        
        Returns:
            Список переведённых текстов в том же порядке, что и входные.
            При ошибке перевода для конкретного текста возвращается оригинальный текст.
        
        Примечание:
            - Перед переводом проверяется и при необходимости устанавливается языковая пара
            - Каждый текст переводится отдельно (Argos не поддерживает пакетный перевод)
            - При ошибке перевода оригинальный текст сохраняется, чтобы не прерывать процесс
        """
        if not texts:
            return []

        # Используем "en" по умолчанию, если исходный язык не указан
        src = source_lang or "en"
        tgt = target_lang

        # Убеждаемся, что языковая пара установлена
        self._ensure_package(src, tgt)
        
        # Переводим каждый текст отдельно
        translated = []
        for text in texts:
            try:
                translated.append(translate.translate(text, src, tgt))
            except Exception:  # noqa: BLE001
                # При ошибке перевода сохраняем оригинальный текст
                translated.append(text)
        return translated



