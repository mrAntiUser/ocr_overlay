"""Модуль перевода на основе googletrans (онлайн).

googletrans использует неофициальный API Google Translate и может быть нестабильным
или иметь ограничения по частоте запросов. Требует интернет-соединения.

Преимущества:
- Не требует установки моделей
- Лёгкий в использовании
- Хорошее качество перевода (Google Translate)
- Поддерживает множество языков

Недостатки:
- Требует интернет-соединение
- Может быть заблокирован или ограничен по частоте запросов
- Неофициальный API, может перестать работать при изменении Google API
"""

from __future__ import annotations

import re
from typing import List

from googletrans import Translator

from common.interfaces import TranslationModule
from core.logger import get_logger


class GoogleTransTranslator(TranslationModule):
    """Реализация переводчика на основе googletrans.
    
    Использует неофициальный API Google Translate для перевода текста.
    Предназначен для лёгкого использования: не требует локальных моделей,
    но требует интернет-соединение.
    
    Особенности:
    - Пакетный перевод: пытается перевести все блоки в одном запросе
    - Fallback: при ошибке пакетного перевода переводит по одному блоку
    - Использует маркеры для разделения блоков в комбинированном запросе
    """

    # Регулярное выражение для поиска маркеров блоков в переведённом тексте
    # Формат маркера: "\n1_. ", "\n2_. ", и т.д.
    _MARKER_RE = re.compile(r"\n\s*(\d+)\s*_\s*\.\s*")

    def __init__(self, service_urls: list[str] | None = None):
        """Инициализирует переводчик Google Translate.
        
        Args:
            service_urls: Список URL доменов Google Translate для использования.
                         Если None, используется ["translate.googleapis.com"].
                         
                         Рекомендуемые варианты:
                         - ["translate.googleapis.com"] - обычно самый стабильный
                         - ["translate.google.com", "translate.google.co.kr"] - альтернативы
        
        Примечание: googletrans использует неофициальный API, который может быть
        заблокирован или ограничен. Разные домены могут помочь обойти ограничения.
        """
        # `translate.googleapis.com` endpoint обычно более стабилен для проблем с токенами
        self.service_urls = service_urls or ["translate.googleapis.com"]
        self._translator = Translator(service_urls=self.service_urls)
        
        # Совместимость: внутренний код googletrans может ссылаться на `raise_Exception`,
        # но в некоторых сборках атрибут называется `raise_exception`
        if not hasattr(self._translator, "raise_Exception") and hasattr(self._translator, "raise_exception"):
            setattr(self._translator, "raise_Exception", getattr(self._translator, "raise_exception"))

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

    def translate_batch(
        self,
        texts: List[str],
        source_lang: str | None,
        target_lang: str,
    ) -> List[str]:
        """Переводит список текстов пакетно с помощью Google Translate.
        
        Стратегия перевода:
        1. Пытается перевести все блоки в одном запросе (быстрее, меньше запросов)
        2. Использует маркеры для разделения блоков в комбинированном запросе
        3. При ошибке или отсутствии маркеров переходит на перевод по одному блоку
        
        Args:
            texts: Список текстов для перевода
            source_lang: Исходный язык (None или "auto" = автоопределение)
            target_lang: Целевой язык (например, "ru", "en")
        
        Returns:
            Список переведённых текстов в том же порядке, что и входные.
            При ошибке перевода возвращается оригинальный текст.
        
        Примечание: При ошибках перевода оригинальный текст сохраняется,
        чтобы не прерывать процесс обработки.
        """
        if not texts:
            return []

        # Google Translate использует "auto" для автоопределения языка
        src = source_lang or "auto"
        dest = target_lang

        log = get_logger()

        # Предпочтительно: переводим все блоки в одном запросе
        # Встраиваем стабильные маркеры и затем восстанавливаем переводы блоков из ответа
        if len(texts) > 1:
            combined = self._join_with_markers(texts)
            log.debug("googletrans", f"Combined request: blocks={len(texts)}, chars={len(combined)}")
            
            try:
                # Выполняем комбинированный запрос перевода
                r = self._translator.translate(combined, src=src, dest=dest)
                combined_tr = getattr(r, "text", None) or ""

                # Разделяем переведённый текст обратно на блоки по маркерам
                parts = self._split_by_markers(combined_tr, count=len(texts))
                if parts:
                    # Возвращаем переводы в правильном порядке
                    return [parts.get(i, texts[i - 1]) for i in range(1, len(texts) + 1)]

                # Если маркеры не найдены, переходим на перевод по одному
                log.warn(
                    "googletrans",
                    "Combined translation response did not contain expected markers; falling back to per-item translation.",
                )
            except Exception as exc:  # noqa: BLE001
                # При ошибке комбинированного перевода переходим на перевод по одному
                log.warn("googletrans", f"Combined translation failed; falling back to per-item translation: {exc}")

        # Fallback: переводим по одному блоку
        # Используется если комбинированный перевод не удался или если блок только один
        translated: list[str] = []
        failed = 0
        first_error: str | None = None
        
        for t in texts:
            try:
                r = self._translator.translate(t, src=src, dest=dest)
                # Извлекаем переведённый текст из ответа
                translated.append(getattr(r, "text", None) or t)
            except Exception as exc:  # noqa: BLE001
                # При ошибке сохраняем оригинальный текст
                failed += 1
                if first_error is None:
                    first_error = str(exc)
                translated.append(t)
        
        # Логируем количество ошибок, если они были
        if failed:
            details = f": {first_error}" if first_error else ""
            log.warn("googletrans", f"Translate failures: {failed}/{len(texts)}{details}")
        
        return translated


