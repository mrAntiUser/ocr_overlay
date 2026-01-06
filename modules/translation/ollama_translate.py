"""Модуль перевода через Ollama (локальный/удалённый LLM сервер).

Этот модуль использует Ollama - локальный или удалённый сервер для запуска больших языковых моделей (LLM).
Перевод выполняется через HTTP API Ollama, используя модель для генерации перевода.

Преимущества:
- Использование локальных или удалённых LLM моделей
- Гибкость в выборе модели (специализированные модели перевода или универсальные LLM)
- Работа с локальным сервером (приватность данных)
- Поддержка кастомных промптов для настройки качества перевода

Недостатки:
- Требует запущенный Ollama сервер
- Может быть медленнее специализированных API перевода
- Требует достаточно ресурсов (память, CPU/GPU) для работы моделей
- Качество перевода зависит от выбранной модели и промпта

Документация Ollama API:
- https://github.com/ollama/ollama/blob/main/docs/api.md

Требования:
- Запущенный Ollama сервер (локально или удалённо)
- Установленная модель в Ollama (через `ollama pull <model>`)
- Доступ к HTTP API сервера (обычно порт 11434)

Параметры конфигурации (из AppConfig):
- ollama_url: адрес сервера Ollama ("host:port" или "http(s)://host:port")
- ollama_model: имя модели в Ollama (например "llama3:latest" или специализированная модель перевода)
- ollama_prompt: системный промпт с инструкциями для модели-переводчика
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List

import requests

from common.interfaces import TranslationModule
from core.logger import get_logger


@dataclass
class OllamaTranslateConfig:
    """Конфигурация для Ollama переводчика.
    
    Attributes:
        url: Адрес Ollama сервера в формате "host:port" или "http(s)://host:port".
             Примеры: "127.0.0.1:11434", "http://192.168.1.10:11434"
        model: Имя модели в Ollama для использования при переводе.
               Должна быть установлена в Ollama (через `ollama pull <model>`).
               Примеры: "llama3:latest", "huihui_ai/hunyuan-mt-abliterated:latest"
        prompt: Системный промпт с инструкциями для модели-переводчика.
                Рекомендуется указывать, чтобы модель возвращала только перевод без пояснений.
                Пример: "Ты профессиональный переводчик. Переведи с английского на русский. Верни только перевод"
        timeout_s: Таймаут HTTP запроса к Ollama API в секундах (по умолчанию 60.0).
                  LLM модели могут генерировать ответ долго, поэтому таймаут должен быть достаточно большим.
    """
    url: str
    model: str
    prompt: str
    timeout_s: float = 60.0


class OllamaTranslator(TranslationModule):
    """Реализация переводчика на основе Ollama LLM сервера.
    
    Использует HTTP API Ollama (/api/chat) для отправки запросов перевода в языковую модель.
    Поддерживает пакетный перевод с маркерами для разделения блоков текста.
    
    Особенности:
    - Пытается перевести все блоки в одном запросе (быстрее)
    - Использует маркеры для разделения блоков в комбинированном запросе
    - При ошибке или отсутствии маркеров переходит на перевод по одному блоку
    - Поддерживает системный промпт для настройки поведения модели
    
    Пример использования:
        config = OllamaTranslateConfig(
            url="127.0.0.1:11434",
            model="llama3:latest",
            prompt="Ты профессиональный переводчик. Переведи текст. Верни только перевод."
        )
        translator = OllamaTranslator(config=config)
        translations = translator.translate_batch(
            texts=["Hello", "World"],
            source_lang="en",
            target_lang="ru"
        )
    """
    
    # Регулярное выражение для поиска маркеров блоков в переведённом тексте
    # Формат маркера: "\n1_. ", "\n2_. ", и т.д.
    _MARKER_RE = re.compile(r"\n\s*(\d+)\s*_\s*\.\s*")

    def __init__(self, *, config: OllamaTranslateConfig):
        """Инициализирует переводчик Ollama.
        
        Args:
            config: Конфигурация с параметрами Ollama (url, model, prompt, timeout)
        
        Raises:
            RuntimeError: Если url пустой или model не указан
        
        Примечание:
            Создаёт HTTP сессию для переиспользования соединений (улучшает производительность).
            URL автоматически нормализуется (добавляется http:// если отсутствует).
        """
        self.config = config
        self._base_url = self._normalize_base_url(config.url)
        # Создаём HTTP сессию для переиспользования соединений
        self._session = requests.Session()

        if not self.config.model:
            raise RuntimeError("Ollama translator: model is empty (AppConfig.ollama_model).")

    @staticmethod
    def _normalize_base_url(url: str) -> str:
        """Нормализует URL Ollama сервера, добавляя схему http:// если отсутствует.
        
        Args:
            url: URL сервера в формате "host:port" или "http(s)://host:port"
        
        Returns:
            Нормализованный URL с http:// или https:// и без завершающего слеша
        
        Raises:
            RuntimeError: Если url пустой или None
        
        Примеры:
            "127.0.0.1:11434" -> "http://127.0.0.1:11434"
            "http://192.168.1.10:11434" -> "http://192.168.1.10:11434"
            "https://ollama.example.com:11434/" -> "https://ollama.example.com:11434"
        """
        u = (url or "").strip()
        if not u:
            raise RuntimeError("Ollama translator: url is empty (AppConfig.ollama_url).")
        # Добавляем http:// если схема не указана
        if not (u.startswith("http://") or u.startswith("https://")):
            u = "http://" + u
        # Убираем завершающий слеш
        return u.rstrip("/")

    @classmethod
    def _join_with_markers(cls, texts: List[str]) -> str:
        """Объединяет блоки текста в одну строку с использованием маркеров.
        
        Для пакетного перевода все блоки объединяются в одну строку с уникальными
        маркерами, которые позволяют потом разделить переведённый текст обратно на блоки.
        
        Формат маркеров: "\n1_. ", "\n2_. ", "\n3_. ", и т.д.
        
        Args:
            texts: Список текстовых блоков для объединения
        
        Returns:
            Объединённая строка с маркерами между блоками
        
        Пример:
            Вход: ["Hello", "World"]
            Выход: "\n1_. Hello\n2_. World"
        """
        return "".join(f"\n{i}_. {t}" for i, t in enumerate(texts, start=1))

    @classmethod
    def _split_by_markers(cls, translated_text: str, *, count: int) -> dict[int, str]:
        """Разделяет переведённую строку обратно на блоки с использованием маркеров.
        
        Ищет маркеры в переведённом тексте и извлекает соответствующие блоки.
        Используется для восстановления отдельных переводов из комбинированного запроса.
        
        Args:
            translated_text: Переведённый текст с маркерами
            count: Ожидаемое количество блоков
        
        Returns:
            Словарь {индекс_блока (1-based) -> переведённый_текст_блока}
            Если маркеры не найдены, возвращает пустой словарь
        
        Пример:
            Вход: "\n1_. Привет\n2_. Мир", count=2
            Выход: {1: "Привет", 2: "Мир"}
        """
        matches = list(cls._MARKER_RE.finditer(translated_text or ""))
        if not matches:
            return {}

        out: dict[int, str] = {}
        for i, m in enumerate(matches):
            try:
                idx = int(m.group(1))
            except Exception:  # noqa: BLE001
                continue
            # Проверяем, что индекс в допустимом диапазоне
            if idx < 1 or idx > count:
                continue

            # Извлекаем текст между маркерами
            start = m.end()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(translated_text)
            out[idx] = translated_text[start:end].strip()
        return out

    def _chat(self, *, system_prompt: str, user_text: str) -> str:
        """Выполняет запрос к Ollama API /api/chat для получения ответа от модели.
        
        Отправляет системный промпт и пользовательский текст в модель через HTTP API.
        Поддерживает два формата ответа: новый формат /api/chat и старый формат /api/generate.
        
        Args:
            system_prompt: Системный промпт с инструкциями для модели (роль "system")
            user_text: Пользовательский текст для обработки моделью (роль "user")
        
        Returns:
            Текст ответа от модели (переведённый текст)
        
        Raises:
            RuntimeError: При ошибках сети, HTTP ошибках (4xx, 5xx), невалидном JSON ответе
                         или неожиданном формате ответа API
        
        Примечание:
            Использует endpoint /api/chat, который поддерживает роли сообщений (system/user).
            Это предпочтительнее, чем /api/generate, так как позволяет задать системный промпт.
        """
        url = f"{self._base_url}/api/chat"
        payload = {
            "model": self.config.model,
            "stream": False,  # Не используем streaming для упрощения обработки
            "messages": [
                {"role": "system", "content": system_prompt or ""},
                {"role": "user", "content": user_text or ""},
            ],
        }

        # Выполняем HTTP POST запрос к API
        try:
            resp = self._session.post(url, json=payload, timeout=self.config.timeout_s)
        except Exception as exc:  # noqa: BLE001
            # Ошибки сети (таймаут, соединение и т.д.)
            raise RuntimeError(f"Ollama request failed: {exc}") from exc

        # Проверяем HTTP статус код (4xx, 5xx - ошибки)
        if resp.status_code >= 400:
            # Пытаемся извлечь тело ошибки для более информативного сообщения
            body = ""
            try:
                body = resp.text.strip()
            except Exception:  # noqa: BLE001
                body = ""
            raise RuntimeError(f"Ollama HTTP {resp.status_code}: {body}")

        # Парсим JSON ответ
        try:
            data = resp.json()
        except Exception as exc:  # noqa: BLE001
            # API вернул не-JSON ответ (неожиданный формат)
            raise RuntimeError(f"Ollama returned non-JSON response: {resp.text[:400]!r}") from exc

        # Новый формат /api/chat: { message: { content: "..." }, ... }
        msg = data.get("message")
        if isinstance(msg, dict):
            content = msg.get("content")
            if isinstance(content, str):
                return content

        # Fallback для старого формата /api/generate: { response: "..." }
        content = data.get("response")
        if isinstance(content, str):
            return content

        # Неожиданный формат ответа
        raise RuntimeError(f"Ollama unexpected response: {data!r}")

    def translate_batch(self, texts: List[str], source_lang: str | None, target_lang: str) -> List[str]:
        """Переводит список текстов пакетно с помощью Ollama LLM.
        
        Стратегия перевода:
        1. Пытается перевести все блоки в одном запросе (быстрее, меньше запросов)
        2. Использует маркеры для разделения блоков в комбинированном запросе
        3. При ошибке или отсутствии маркеров переходит на перевод по одному блоку
        
        Args:
            texts: Список текстов для перевода. Пустой список возвращает пустой список.
            source_lang: Исходный язык (None или "auto" = автоопределение)
            target_lang: Целевой язык (например, "ru", "en")
        
        Returns:
            Список переведённых текстов в том же порядке, что и входные.
            При ошибке перевода возвращается оригинальный текст.
        
        Примечание:
            - При ошибке перевода оригинальный текст сохраняется, чтобы не прерывать процесс
            - Пакетный перевод быстрее, но требует, чтобы модель сохраняла маркеры
            - Поэлементный перевод надёжнее, но медленнее (больше запросов к API)
        """
        if not texts:
            return []

        log = get_logger()

        # Стратегия 1: Быстрая попытка - переводим все блоки в одном запросе со стабильными маркерами
        # Если модель/промпт не сохраняют маркеры, переходим на поэлементный перевод
        if len(texts) > 1:
            combined = self._join_with_markers(texts)
            # Формируем пользовательский запрос с инструкциями по сохранению маркеров
            user_text = (
                f"Язык исходного текста: {source_lang or 'auto'}.\n"
                f"Целевой язык: {target_lang}.\n\n"
                f"{combined}\n\n"
                "Формат ответа:\n"
                "- Сохрани маркеры вида '1_.', '2_.' ... в начале соответствующих строк.\n"
                "- Верни результат в том же формате, без пояснений.\n"
            )
            try:
                combined_tr = (self._chat(system_prompt=self.config.prompt, user_text=user_text) or "").strip()
                # Разделяем переведённый текст обратно на блоки по маркерам
                parts = self._split_by_markers(combined_tr, count=len(texts))
                if parts:
                    # Возвращаем переводы в правильном порядке
                    return [parts.get(i, texts[i - 1]) for i in range(1, len(texts) + 1)]
                # Если маркеры не найдены, переходим на перевод по одному
                log.warn("ollama", "Combined translation did not contain expected markers; falling back to per-item.")
            except Exception as exc:  # noqa: BLE001
                # При ошибке комбинированного перевода переходим на перевод по одному
                log.err("ollama", f"Combined translation failed; falling back to per-item: {exc}")

        # Стратегия 2: Fallback - переводим по одному блоку (надёжнее, но медленнее)
        out: list[str] = []
        failed = 0
        first_error: str | None = None
        for t in texts:
            try:
                # Формируем запрос для одного блока текста
                user_text = (
                    f"Язык исходного текста: {source_lang or 'auto'}.\n"
                    f"Целевой язык: {target_lang}.\n\n"
                    f"{t}"
                )
                tr = (self._chat(system_prompt=self.config.prompt, user_text=user_text) or "").strip()
                # Используем оригинальный текст, если перевод пустой
                out.append(tr or t)
            except Exception as exc:  # noqa: BLE001
                # При ошибке сохраняем оригинальный текст
                failed += 1
                if first_error is None:
                    first_error = str(exc)
                out.append(t)

        # Логируем количество ошибок, если они были
        if failed:
            details = f": {first_error}" if first_error else ""
            log.err("ollama", f"Translate failures: {failed}/{len(texts)}{details}")
        return out


