"""Модуль перевода на основе Yandex Cloud Translate API (v2).

Этот модуль использует официальный API Yandex Cloud Translate для перевода текста через HTTP.
Требует настройки учётной записи Yandex Cloud и получения API ключа или IAM токена.

Преимущества:
- Официальный API (стабильный, надёжный)
- Хорошее качество перевода (Yandex Translate)
- Пакетный перевод в одном запросе (эффективно)
- Поддерживает множество языков

Недостатки:
- Требует интернет-соединение
- Требует настройки Yandex Cloud (создание каталога, получение ключей)
- Может иметь лимиты по количеству запросов (зависит от тарифа)

Документация API:
- https://translate.api.cloud.yandex.net/translate/v2/translate
- https://cloud.yandex.ru/docs/translate/

Аутентификация:
- API Key: Authorization: Api-Key <key>
- IAM Token: Authorization: Bearer <token>
(достаточно одного из вариантов)

Обязательные параметры:
- folder_id: ID каталога в Yandex Cloud
- api_key или iam_token: один из способов аутентификации
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

import requests

from common.interfaces import TranslationModule
from core.logger import get_logger


@dataclass
class YandexTranslateConfig:
    """Конфигурация для Yandex Cloud Translate API.
    
    Attributes:
        endpoint: URL endpoint API Yandex Translate v2.
                  По умолчанию: "https://translate.api.cloud.yandex.net/translate/v2/translate"
        folder_id: ID каталога в Yandex Cloud (обязательно).
                   Можно получить в консоли Yandex Cloud после создания каталога.
        api_key: API ключ для аутентификации (опционально, если указан iam_token).
                 Получается в консоли Yandex Cloud в разделе "Сервисные аккаунты" или "API ключи".
        iam_token: IAM токен для аутентификации (опционально, если указан api_key).
                   Получается через Yandex CLI или API IAM.
                   Примечание: токены имеют ограниченный срок действия.
        timeout_s: Таймаут HTTP запроса в секундах (по умолчанию 20.0).
                  Используется для предотвращения зависания при проблемах с сетью.
    
    Примечание:
        Должен быть указан хотя бы один способ аутентификации: api_key или iam_token.
        Если указаны оба, приоритет отдаётся api_key.
    """
    endpoint: str = "https://translate.api.cloud.yandex.net/translate/v2/translate"
    folder_id: str | None = None
    api_key: str | None = None
    iam_token: str | None = None
    timeout_s: float = 20.0


class YandexTranslator(TranslationModule):
    """Реализация переводчика на основе Yandex Cloud Translate API.
    
    Использует официальный API Yandex Cloud для пакетного перевода текста.
    Все тексты переводятся в одном HTTP запросе, что эффективнее, чем перевод по одному.
    
    Особенности:
    - Пакетный перевод: все блоки текста переводятся в одном запросе
    - Автоматическая обработка ошибок: при ошибке API выбрасывается RuntimeError
    - Защита от неполных ответов: если API вернул меньше переводов, дополняется оригиналами
    
    Пример использования:
        config = YandexTranslateConfig(
            folder_id="b1g...",
            api_key="AQVN..."
        )
        translator = YandexTranslator(config=config)
        translations = translator.translate_batch(
            texts=["Hello", "World"],
            source_lang="en",
            target_lang="ru"
        )
    """

    def __init__(self, *, config: YandexTranslateConfig):
        """Инициализирует переводчик Yandex Cloud Translate.
        
        Args:
            config: Конфигурация с параметрами API (endpoint, folder_id, api_key/iam_token)
        
        Raises:
            RuntimeError: Если не указан ни api_key, ни iam_token, или не указан folder_id
        
        Примечание:
            Создаёт HTTP сессию для переиспользования соединений (улучшает производительность).
        """
        self.config = config
        # Проверяем наличие хотя бы одного способа аутентификации
        if not (config.api_key or config.iam_token):
            raise RuntimeError(
                "Yandex Translate выбран, но не задано ни api_key, ни iam_token. "
                "Укажите AppConfig.yandex_translate_api_key или AppConfig.yandex_translate_iam_token."
            )
        # Проверяем наличие folder_id (обязательный параметр)
        if not config.folder_id:
            raise RuntimeError(
                "Yandex Translate выбран, но не задан folder_id. "
                "Укажите AppConfig.yandex_translate_folder_id."
            )
        # Создаём HTTP сессию для переиспользования соединений
        self._session = requests.Session()

    def _headers(self) -> dict[str, str]:
        """Формирует заголовки HTTP запроса для аутентификации.
        
        Использует API ключ, если он указан, иначе использует IAM токен.
        API ключ имеет приоритет, так как он не имеет срока действия.
        
        Returns:
            Словарь с заголовком Authorization для HTTP запроса.
            Формат: {"Authorization": "Api-Key <key>"} или {"Authorization": "Bearer <token>"}
        
        Примечание:
            Метод вызывается перед каждым запросом, чтобы использовать актуальный токен
            (IAM токены могут обновляться).
        """
        # Предпочитаем api_key, если он указан; используем iam_token только если api_key нет
        if self.config.api_key:
            return {"Authorization": f"Api-Key {self.config.api_key}"}
        return {"Authorization": f"Bearer {self.config.iam_token}"}

    def translate_batch(
        self,
        texts: List[str],
        source_lang: Optional[str],
        target_lang: str,
    ) -> List[str]:
        """Переводит список текстов пакетно с помощью Yandex Cloud Translate API.
        
        Все тексты переводятся в одном HTTP запросе, что эффективнее, чем перевод по одному.
        API возвращает массив переводов в том же порядке, что и входные тексты.
        
        Args:
            texts: Список текстов для перевода. Пустой список возвращает пустой список.
            source_lang: Исходный язык в формате ISO 639-1 (например, "en", "ru").
                        Если None, язык определяется автоматически API.
                        Рекомендуется указывать явно для лучшей точности.
            target_lang: Целевой язык в формате ISO 639-1 (например, "ru", "en").
                        Обязательный параметр.
        
        Returns:
            Список переведённых текстов в том же порядке, что и входные.
            Если API вернул меньше переводов, чем запрошено, недостающие элементы
            дополняются оригинальными текстами.
        
        Raises:
            RuntimeError: При ошибках сети, HTTP ошибках (4xx, 5xx), невалидном JSON ответе
                         или неожиданном формате ответа API.
        
        Примечание:
            - При ошибке перевода выбрасывается исключение (в отличие от googletrans,
              который возвращает оригиналы при ошибках)
            - API может иметь лимиты по количеству символов или запросов в зависимости от тарифа
            - Таймаут запроса настраивается через config.timeout_s
        """
        # Пустой список - возвращаем пустой список
        if not texts:
            return []

        # Формируем payload для API запроса
        payload: dict = {
            "folderId": self.config.folder_id,
            "texts": texts,
            "targetLanguageCode": target_lang,
        }
        # Добавляем исходный язык, если указан (опциональный параметр API)
        if source_lang:
            payload["sourceLanguageCode"] = source_lang

        log = get_logger()
        # Выполняем HTTP POST запрос к API
        try:
            resp = self._session.post(
                self.config.endpoint,
                headers=self._headers(),
                json=payload,
                timeout=self.config.timeout_s,
            )
        except Exception as exc:  # noqa: BLE001
            # Ошибки сети (таймаут, соединение и т.д.)
            raise RuntimeError(f"Yandex Translate request failed: {exc}") from exc

        # Проверяем HTTP статус код (4xx, 5xx - ошибки)
        if resp.status_code >= 400:
            # Пытаемся извлечь тело ошибки для более информативного сообщения
            body = ""
            try:
                body = resp.text.strip()
            except Exception:  # noqa: BLE001
                body = ""
            raise RuntimeError(
                f"Yandex Translate HTTP {resp.status_code}: {body}"
            )

        # Парсим JSON ответ
        try:
            data = resp.json()
        except Exception as exc:  # noqa: BLE001
            # API вернул не-JSON ответ (неожиданный формат)
            raise RuntimeError(f"Yandex Translate returned non-JSON response: {resp.text[:400]!r}") from exc

        # Извлекаем массив переводов из ответа
        translations = data.get("translations")
        if not isinstance(translations, list):
            # Неожиданный формат ответа (нет поля "translations" или это не список)
            raise RuntimeError(f"Yandex Translate unexpected response: {data!r}")

        # Извлекаем тексты переводов из массива
        out: list[str] = []
        for i, item in enumerate(translations):
            # Каждый элемент должен быть словарём с полем "text"
            if isinstance(item, dict) and "text" in item:
                out.append(str(item["text"]))
            else:
                # Неожиданный формат элемента - используем оригинальный текст
                out.append(texts[i] if i < len(texts) else "")

        # Если API вернул меньше переводов, чем запрошено, дополняем оригиналами
        # (не должно происходить в нормальной работе, но защита от багов API)
        if len(out) < len(texts):
            log.warn("yandex", f"Yandex returned {len(out)}/{len(texts)} translations, padding with originals.")
            out.extend(texts[len(out) :])
        return out


