"""Модуль OCR на основе docTR (PyTorch backend).

docTR (python-doctr) предоставляет end-to-end OCR с детекцией и распознаванием текста,
возвращая структурированные результаты (блоки/строки/слова) с нормализованной геометрией.
Мы конвертируем их в формат проекта `OCRResult` с абсолютными координатами для наложения.

docTR состоит из двух этапов:
1. Детекция (detection) - находит области с текстом на изображении
2. Распознавание (recognition) - распознаёт текст внутри найденных областей

Преимущества docTR:
- Структурированный вывод с иерархией блоков/строк/слов
- Точные координаты для каждого элемента
- Хорошая работа с документами и скриншотами
- Поддержка GPU для ускорения
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import json
from pathlib import Path
from typing import Any, Iterable

import numpy as np

from common.interfaces import OCRModule
from common.models import OCRResult, Rect, Screenshot, TextElement
from core.logger import get_logger


@dataclass
class DoctrConfig:
    """Конфигурация для docTR OCR движка.
    
    Attributes:
        det_arch: Архитектура детектора текста (например, "db_resnet50", "linknet_resnet18")
        reco_arch: Архитектура распознавания текста (например, "crnn_vgg16_bn")
        pretrained: Использовать ли предобученные веса моделей
        assume_straight_pages: Считать ли страницы прямыми (без наклона/перспективы)
        resolve_lines: Группировать ли слова в строки
        resolve_blocks: Группировать ли строки в блоки (обычно False для скриншотов)
    """
    det_arch: str = "db_resnet50"
    reco_arch: str = "crnn_vgg16_bn"
    pretrained: bool = True
    assume_straight_pages: bool = True
    resolve_lines: bool = True
    resolve_blocks: bool = False


class DoctrOCREngine(OCRModule):
    """OCR движок на основе docTR.
    
    docTR выполняет двухэтапное распознавание:
    1. Детекция текстовых областей на изображении
    2. Распознавание текста внутри каждой области
    
    Особенности:
    - Входные изображения должны быть в формате numpy uint8 RGB
    - Скриншоты OpenCV в формате BGR автоматически конвертируются в RGB
    - docTR возвращает нормализованную геометрию [0..1], которая конвертируется
      в пиксельные координаты, а затем в абсолютные координаты окна
    - Поддерживает GPU для ускорения обработки
    """

    def __init__(self, *, config: DoctrConfig | None = None, use_gpu: bool = False, debug: bool = False):
        """Инициализирует docTR OCR движок.
        
        Args:
            config: Конфигурация docTR (архитектуры детектора и распознавателя)
            use_gpu: Использовать ли GPU для ускорения (если доступен CUDA)
            debug: Включить режим отладки (сохранение промежуточных результатов в .tmp/)
        
        Raises:
            RuntimeError: Если пакет python-doctr не установлен
        """
        cfg = config or DoctrConfig()
        self.config = cfg
        self.log = get_logger()
        self.debug = bool(debug)
        self._debug_dir = Path(__file__).resolve().parents[2] / ".tmp"

        try:
            from doctr.models import ocr_predictor  # type: ignore
        except ModuleNotFoundError as exc:  # pragma: no cover
            raise RuntimeError(
                "docTR выбран как ocr_backend='doctr', но пакет 'python-doctr' не установлен. "
                "Установите: pip install \"python-doctr[torch]\""
            ) from exc

        self._model = ocr_predictor(
            cfg.det_arch,
            cfg.reco_arch,
            pretrained=cfg.pretrained,
            assume_straight_pages=cfg.assume_straight_pages,
            resolve_lines=cfg.resolve_lines,
            resolve_blocks=cfg.resolve_blocks,
        )

        self.device = "cpu"
        if use_gpu:
            try:
                import torch

                self.device = "cuda" if torch.cuda.is_available() else "cpu"
            except Exception:  # noqa: BLE001
                self.device = "cpu"

        self._move_to_device(self.device)

    def _maybe_save_debug_artifacts(self, *, rgb: np.ndarray, payload: Any) -> None:
        """Сохраняет промежуточные результаты docTR в .tmp при включённом режиме отладки.
        
        Сохраняет:
        - Входное изображение (doctr_input_*.png)
        - Экспортированный JSON с результатами (doctr_export_*.json)
          Содержит блоки, строки, слова с геометрией и уверенностью распознавания
        
        Args:
            rgb: RGB изображение, которое было обработано
            payload: Результат экспорта docTR (структурированные данные)
        
        Примечание: Функция никогда не должна вызывать исключения, чтобы не прервать
        основной процесс обработки.
        """
        if not self.debug:
            return

        try:
            self._debug_dir.mkdir(parents=True, exist_ok=True)
        except Exception:  # noqa: BLE001
            return

        ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
        img_path = self._debug_dir / f"doctr_input_{ts}.png"
        json_path = self._debug_dir / f"doctr_export_{ts}.json"

        # Save image (rgb -> bgr for cv2)
        try:
            import cv2

            bgr = rgb[..., ::-1].copy()
            cv2.imwrite(str(img_path), bgr)
        except Exception:  # noqa: BLE001
            pass

        # Save payload as JSON (best-effort)
        try:
            data = {
                "meta": {
                    "det_arch": self.config.det_arch,
                    "reco_arch": self.config.reco_arch,
                    "pretrained": self.config.pretrained,
                    "assume_straight_pages": self.config.assume_straight_pages,
                    "resolve_lines": self.config.resolve_lines,
                    "resolve_blocks": self.config.resolve_blocks,
                    "device": getattr(self, "device", "cpu"),
                },
                "export": payload,
            }
            with json_path.open("w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception:  # noqa: BLE001
            pass

    def _move_to_device(self, device: str) -> None:
        """Перемещает docTR предиктор на указанное устройство (CPU/GPU).
        
        Пытается переместить модель на указанное устройство для ускорения обработки.
        Использует best-effort подход: если не удаётся переместить через стандартный
        метод .to(), пытается переместить внутренние компоненты (det_predictor, reco_predictor).
        
        Args:
            device: Устройство для перемещения ("cpu" или "cuda")
        
        Примечание: Функция не выбрасывает исключения, если перемещение не удалось.
        """
        try:
            if hasattr(self._model, "to"):
                self._model = self._model.to(device)
                return
        except Exception:  # noqa: BLE001
            pass

        # Fallback: try known internal fields
        for attr in ("det_predictor", "reco_predictor"):
            try:
                pred = getattr(self._model, attr, None)
                if pred is None:
                    continue
                if hasattr(pred, "model") and hasattr(pred.model, "to"):
                    pred.model = pred.model.to(device)
            except Exception:  # noqa: BLE001
                continue

    @staticmethod
    def _as_xyxy(geometry: Any) -> tuple[float, float, float, float] | None:
        """Нормализует геометрию docTR в формат (xmin, ymin, xmax, ymax) в относительных координатах [0..1].
        
        docTR может возвращать геометрию в разных форматах. Эта функция нормализует
        все варианты в единый формат (xmin, ymin, xmax, ymax) с координатами от 0.0 до 1.0.
        
        Поддерживаемые форматы:
        - [xmin, ymin, xmax, ymax] - список из 4 чисел
        - [[xmin, ymin], [xmax, ymax]] - список из двух точек
        - ((xmin, ymin), (xmax, ymax)) - кортеж из двух точек
        
        Args:
            geometry: Геометрия от docTR в любом поддерживаемом формате
        
        Returns:
            Кортеж (xmin, ymin, xmax, ymax) с координатами [0..1] или None, если не удалось распарсить
        """
        if geometry is None:
            return None
        try:
            if isinstance(geometry, (list, tuple)) and len(geometry) == 4:
                xmin, ymin, xmax, ymax = geometry
                return float(xmin), float(ymin), float(xmax), float(ymax)
            if isinstance(geometry, (list, tuple)) and len(geometry) == 2:
                p1, p2 = geometry
                if isinstance(p1, (list, tuple)) and isinstance(p2, (list, tuple)) and len(p1) == 2 and len(p2) == 2:
                    xmin, ymin = p1
                    xmax, ymax = p2
                    return float(xmin), float(ymin), float(xmax), float(ymax)
        except Exception:  # noqa: BLE001
            return None
        return None

    @staticmethod
    def _to_rect(
        *,
        geometry: Any,
        page_w: int,
        page_h: int,
        base_x: int,
        base_y: int,
    ) -> Rect | None:
        """Конвертирует нормализованную геометрию docTR в абсолютный Rect.
        
        Преобразует относительные координаты [0..1] в абсолютные пиксельные координаты
        с учётом базовых координат окна.
        
        Args:
            geometry: Геометрия от docTR (будет нормализована через _as_xyxy)
            page_w: Ширина страницы/изображения в пикселях
            page_h: Высота страницы/изображения в пикселях
            base_x: Базовая X координата окна (для абсолютных координат)
            base_y: Базовая Y координата окна (для абсолютных координат)
        
        Returns:
            Rect с абсолютными координатами или None, если геометрия невалидна
        """
        xyxy = DoctrOCREngine._as_xyxy(geometry)
        if xyxy is None:
            return None
        xmin, ymin, xmax, ymax = xyxy
        # clamp
        xmin = max(0.0, min(1.0, xmin))
        ymin = max(0.0, min(1.0, ymin))
        xmax = max(0.0, min(1.0, xmax))
        ymax = max(0.0, min(1.0, ymax))
        if xmax <= xmin or ymax <= ymin:
            return None
        x = int(xmin * page_w)
        y = int(ymin * page_h)
        w = max(1, int((xmax - xmin) * page_w))
        h = max(1, int((ymax - ymin) * page_h))
        return Rect(x=base_x + x, y=base_y + y, width=w, height=h)

    @staticmethod
    def _iter_lines_from_export(page: dict) -> Iterable[dict]:
        """Итерирует по строкам из экспортированного payload docTR.
        
        Извлекает строки из структуры docTR: page -> blocks -> lines.
        Каждая строка содержит слова с текстом, геометрией и уверенностью.
        
        Args:
            page: Словарь страницы из экспорта docTR
        
        Yields:
            Словари строк, каждый содержит:
            - "words": список слов с "value", "geometry", "confidence"
            - "geometry": геометрия строки
        """
        blocks = page.get("blocks") or []
        for block in blocks:
            for line in block.get("lines") or []:
                if isinstance(line, dict):
                    yield line

    def recognize(self, screenshot: Screenshot) -> OCRResult:
        """Распознаёт текст на скриншоте с помощью docTR.
        
        Процесс:
        1. Конвертирует BGR изображение в RGB (docTR ожидает RGB)
        2. Выполняет детекцию и распознавание через docTR
        3. Извлекает структурированные результаты (блоки/строки/слова)
        4. Конвертирует нормализованные координаты в абсолютные
        5. Создаёт TextElement для каждой строки с текстом и координатами
        
        Args:
            screenshot: Скриншот для распознавания
        
        Returns:
            OCRResult с распознанными текстовыми элементами (по одному на строку)
            и полным текстом, объединённым из всех строк
        """
        if screenshot.image is None:
            return OCRResult(elements=[], full_text="")

        # Подготовка изображения
        img = screenshot.image
        if not isinstance(img, np.ndarray):
            img = np.array(img)

        # Убеждаемся, что тип данных uint8
        if img.dtype != np.uint8:
            img = img.astype(np.uint8)

        # Конвертируем BGR -> RGB (OpenCV скриншоты в BGR, docTR ожидает RGB)
        if img.ndim == 3 and img.shape[2] >= 3:
            rgb = img[..., :3][..., ::-1].copy()  # BGR -> RGB
        else:
            # Если изображение в градациях серого, конвертируем в 3 канала
            rgb = np.stack([img] * 3, axis=-1) if img.ndim == 2 else img

        # Выполняем распознавание через docTR
        try:
            # docTR ожидает список изображений
            out = self._model([rgb])
        except Exception as exc:  # noqa: BLE001
            self.log.error("doctr", f"docTR inference failed: {exc}")
            return OCRResult(elements=[], full_text="")

        # Извлекаем payload из результата (docTR может возвращать разные форматы)
        payload: Any = None
        try:
            if hasattr(out, "export"):
                payload = out.export()  # Стандартный метод экспорта
            else:
                payload = out  # Уже в нужном формате
        except Exception:  # noqa: BLE001
            payload = out

        # Сохраняем отладочные артефакты, если включен режим отладки
        self._maybe_save_debug_artifacts(rgb=rgb, payload=payload)

        # Извлекаем первую страницу из возможных форматов payload
        # docTR может возвращать payload в разных форматах в зависимости от версии
        page: dict | None = None
        try:
            if isinstance(payload, dict) and "pages" in payload:
                # Формат: {"pages": [page1, page2, ...]}
                pages = payload.get("pages") or []
                page = pages[0] if pages else None
            elif isinstance(payload, (list, tuple)) and payload and isinstance(payload[0], dict):
                # Формат: [{"pages": [...]}] или [{"items": [...]}] или [page_dict]
                item0 = payload[0]
                if "pages" in item0:
                    pages = item0.get("pages") or []
                    page = pages[0] if pages else None
                elif "items" in item0:
                    items = item0.get("items") or []
                    page = items[0] if items else None
                else:
                    page = item0  # Прямой формат страницы
            elif isinstance(payload, dict) and "items" in payload:
                # Формат: {"items": [page1, page2, ...]}
                items = payload.get("items") or []
                page = items[0] if items else None
        except Exception:  # noqa: BLE001
            page = None

        if not isinstance(page, dict):
            self.log.warn("doctr", "Не удалось извлечь страницу из результата docTR")
            return OCRResult(elements=[], full_text="")

        # Определяем размеры страницы (docTR обычно предоставляет [h, w])
        page_h = int(screenshot.height)
        page_w = int(screenshot.width)
        try:
            dims = page.get("dimensions")
            if isinstance(dims, (list, tuple)) and len(dims) == 2:
                page_h = int(dims[0])
                page_w = int(dims[1])
        except Exception:  # noqa: BLE001
            pass

        # Базовые координаты окна для абсолютных координат
        base_x = screenshot.window_rect.x
        base_y = screenshot.window_rect.y

        # Извлекаем строки и создаём TextElement для каждой
        elements: list[TextElement] = []
        full_lines: list[str] = []

        for line in self._iter_lines_from_export(page):
            # Собираем слова из строки
            words = line.get("words") or []
            parts: list[str] = []
            confidences: list[float] = []
            
            for w in words:
                if not isinstance(w, dict):
                    continue
                val = str(w.get("value") or "").strip()
                if not val:
                    continue
                parts.append(val)
                # Извлекаем уверенность распознавания слова
                try:
                    confidences.append(float(w.get("confidence", 0.0)))
                except Exception:  # noqa: BLE001
                    pass

            # Объединяем слова в строку
            text = " ".join(parts).strip()
            if not text:
                continue

            # Получаем прямоугольник для строки
            rect = self._to_rect(
                geometry=line.get("geometry"),
                page_w=page_w,
                page_h=page_h,
                base_x=base_x,
                base_y=base_y,
            )
            
            # Если геометрия строки недоступна, используем объединение прямоугольников слов
            if rect is None:
                xs: list[int] = []
                ys: list[int] = []
                xe: list[int] = []
                ye: list[int] = []
                for w in words:
                    if not isinstance(w, dict):
                        continue
                    r = self._to_rect(
                        geometry=w.get("geometry"),
                        page_w=page_w,
                        page_h=page_h,
                        base_x=base_x,
                        base_y=base_y,
                    )
                    if r is None:
                        continue
                    xs.append(r.x)
                    ys.append(r.y)
                    xe.append(r.x + r.width)
                    ye.append(r.y + r.height)
                # Создаём прямоугольник как объединение всех слов
                if xs and ys and xe and ye:
                    x0, y0 = min(xs), min(ys)
                    x1, y1 = max(xe), max(ye)
                    rect = Rect(x=x0, y=y0, width=max(1, x1 - x0), height=max(1, y1 - y0))

            if rect is None:
                continue

            # Вычисляем среднюю уверенность для строки
            conf = float(sum(confidences) / len(confidences)) if confidences else 1.0
            
            # Создаём элемент текста для строки
            elements.append(
                TextElement(
                    text=text,
                    bbox=rect,
                    confidence=conf,
                    level="line",
                    language=None,
                )
            )
            full_lines.append(text)

        # Объединяем все строки в полный текст
        full_text = "\n".join(full_lines)
        return OCRResult(elements=elements, full_text=full_text)


