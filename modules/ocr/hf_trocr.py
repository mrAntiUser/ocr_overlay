"""HuggingFace TrOCR-based OCR module."""
import warnings
from dataclasses import dataclass
from typing import Optional

import numpy as np
import torch
from PIL import Image
from transformers import TrOCRProcessor, VisionEncoderDecoderModel

from common.interfaces import OCRModule
from common.models import OCRResult, Rect, Screenshot, TextElement
from core.logger import get_logger


@dataclass
class HFTrocrConfig:
    model_id: str = "microsoft/trocr-base-printed"
    device: str = "cuda" if torch.cuda.is_available() else "cpu"
    max_length: int = 256  # Максимальная длина генерируемого текста
    num_beams: int = 5  # Количество лучей для beam search (улучшает качество)
    split_image: bool = True  # Разбивать ли большое изображение на части для лучшего распознавания
    max_image_size: int = 512  # Максимальный размер изображения (по большей стороне) перед разбиением
    overlap_pixels: int = 50  # Перекрытие между частями при разбиении (в пикселях)


class HFTrocrOCR(OCRModule):
    """OCR via TrOCR (sequence-to-sequence, без боксов — создаёт один блок).
    
    TrOCR — это модель трансформера, которая распознаёт текст целиком на изображении.
    В отличие от других OCR, она не выдаёт координаты отдельных слов, а возвращает
    весь текст как единый блок.
    """

    def __init__(self, config: Optional[HFTrocrConfig] = None):
        """Инициализирует TrOCR модель.
        
        Args:
            config: Конфигурация модели (опционально)
        """
        cfg = config or HFTrocrConfig()
        self.log = get_logger()
        self.config = cfg
        
        self.log.info("hf_trocr", f"Загрузка модели TrOCR: {cfg.model_id} на устройство {cfg.device}...")
        try:
            # Подавляем предупреждения transformers при загрузке модели
            with warnings.catch_warnings():
                warnings.filterwarnings("ignore", message=".*use_fast.*")
                warnings.filterwarnings("ignore", message=".*weights.*not initialized.*")
                warnings.filterwarnings("ignore", message=".*TRAIN this model.*")
                
                # Загружаем процессор с use_fast=True, чтобы избежать предупреждения
                try:
                    self.processor = TrOCRProcessor.from_pretrained(cfg.model_id, use_fast=True)
                except Exception:
                    # Если быстрый процессор недоступен, используем медленный
                    self.processor = TrOCRProcessor.from_pretrained(cfg.model_id, use_fast=False)
                
                # Загружаем модель (предупреждения о весах подавлены выше)
                self.model = VisionEncoderDecoderModel.from_pretrained(cfg.model_id).to(cfg.device)
                self.model.eval()  # Переводим модель в режим оценки
                self.device = cfg.device
                self.log.info("hf_trocr", f"Модель TrOCR загружена успешно на {cfg.device}")
        except Exception as exc:
            self.log.error("hf_trocr", f"Ошибка загрузки модели TrOCR: {exc}")
            raise

    def _preprocess_image(self, pil_img: Image.Image) -> Image.Image:
        """Предобрабатывает изображение для улучшения распознавания.
        
        Увеличивает контраст, улучшает читаемость текста.
        
        Args:
            pil_img: Исходное PIL изображение
        
        Returns:
            Предобработанное PIL изображение
        """
        from PIL import ImageEnhance, ImageFilter
        
        # Конвертируем в RGB, если нужно
        if pil_img.mode != "RGB":
            pil_img = pil_img.convert("RGB")
        
        # Увеличиваем контраст для лучшего распознавания
        enhancer = ImageEnhance.Contrast(pil_img)
        pil_img = enhancer.enhance(1.5)  # Увеличиваем контраст на 50%
        
        # Небольшое увеличение резкости
        pil_img = pil_img.filter(ImageFilter.SHARPEN)
        
        return pil_img

    def _split_image_into_regions(self, pil_img: Image.Image) -> list[tuple[Image.Image, tuple[int, int, int, int]]]:
        """Разбивает большое изображение на перекрывающиеся регионы.
        
        Использует более умное разбиение: сначала по вертикали (строки),
        затем по горизонтали, чтобы лучше обрабатывать многострочный текст.
        
        Args:
            pil_img: PIL изображение для разбиения
        
        Returns:
            Список кортежей (изображение_региона, (x, y, width, height))
        """
        img_w, img_h = pil_img.size
        max_size = self.config.max_image_size
        overlap = self.config.overlap_pixels
        
        # Если изображение меньше максимального размера, не разбиваем
        if img_w <= max_size and img_h <= max_size:
            return [(pil_img, (0, 0, img_w, img_h))]
        
        regions = []
        step = max_size - overlap
        
        # Приоритет: разбиваем сначала по вертикали (строки), затем по горизонтали
        # Это лучше для многострочного текста
        for y in range(0, img_h, step):
            # Не выходим за границы
            region_h = min(max_size, img_h - y)
            if region_h < max_size // 3:  # Пропускаем слишком маленькие регионы (уменьшили порог)
                continue
            
            # Разбиваем по горизонтали (колонки)
            for x in range(0, img_w, step):
                region_w = min(max_size, img_w - x)
                if region_w < max_size // 3:  # Пропускаем слишком маленькие регионы (уменьшили порог)
                    continue
                
                # Вырезаем регион
                region = pil_img.crop((x, y, x + region_w, y + region_h))
                # Предобрабатываем каждый регион
                region = self._preprocess_image(region)
                regions.append((region, (x, y, region_w, region_h)))
        
        self.log.debug("hf_trocr", f"Изображение {img_w}x{img_h} разбито на {len(regions)} регионов")
        return regions

    def _recognize_single_image(self, pil_img: Image.Image) -> str:
        """Распознаёт текст на одном изображении.
        
        Args:
            pil_img: PIL изображение для распознавания
        
        Returns:
            Распознанный текст
        """
        # Убеждаемся, что изображение в RGB
        if pil_img.mode != "RGB":
            pil_img = pil_img.convert("RGB")
        
        # Обрабатываем изображение через процессор TrOCR
        pixel_values = self.processor(images=pil_img, return_tensors="pt").pixel_values
        pixel_values = pixel_values.to(self.device)
        
        # Генерируем текст с параметрами для улучшения качества
        # Увеличиваем max_length для длинного текста и используем более агрессивный beam search
        with torch.inference_mode():
            generated_ids = self.model.generate(
                pixel_values,
                max_length=self.config.max_length,
                num_beams=self.config.num_beams,
                early_stopping=True,
                no_repeat_ngram_size=2,  # Избегаем повторения биграмм
                length_penalty=1.0,  # Штраф за длину (1.0 = без штрафа)
            )
        
        # Декодируем сгенерированные токены в текст
        text = self.processor.batch_decode(generated_ids, skip_special_tokens=True)[0]
        return text.strip()

    def recognize(self, screenshot: Screenshot) -> OCRResult:
        """Распознаёт текст на скриншоте с помощью TrOCR.
        
        Для больших изображений разбивает их на части и обрабатывает каждую отдельно,
        затем объединяет результаты.
        
        Args:
            screenshot: Скриншот для распознавания
        
        Returns:
            OCRResult с распознанным текстом
        """
        if screenshot.image is None:
            self.log.warn("hf_trocr", "Изображение пустое, возвращаю пустой результат")
            return OCRResult(elements=[], full_text="")

        try:
            # Проверяем формат изображения
            if screenshot.image.dtype != np.uint8:
                self.log.warn("hf_trocr", f"Неожиданный тип изображения: {screenshot.image.dtype}, конвертирую в uint8")
                screenshot.image = screenshot.image.astype(np.uint8)
            
            # Проверяем размер изображения
            h, w = screenshot.image.shape[:2]
            if h == 0 or w == 0:
                self.log.warn("hf_trocr", f"Изображение имеет нулевой размер: {w}x{h}")
                return OCRResult(elements=[], full_text="")
            
            self.log.debug("hf_trocr", f"Обработка изображения размером {w}x{h}")
            
            # BGR -> RGB -> PIL
            rgb_image = screenshot.image[..., ::-1]  # BGR -> RGB
            pil_img = Image.fromarray(rgb_image)
            
            # Конвертируем в RGB, если изображение в другом формате
            if pil_img.mode != "RGB":
                self.log.debug("hf_trocr", f"Конвертация изображения из {pil_img.mode} в RGB")
                pil_img = pil_img.convert("RGB")
            
            # Предобрабатываем изображение для улучшения распознавания
            pil_img = self._preprocess_image(pil_img)
            
            # Определяем, нужно ли разбивать изображение
            img_w, img_h = pil_img.size
            should_split = self.config.split_image and (img_w > self.config.max_image_size or img_h > self.config.max_image_size)
            
            if should_split:
                # Разбиваем изображение на регионы и обрабатываем каждый
                regions = self._split_image_into_regions(pil_img)
                all_texts = []
                all_elements = []
                
                for i, (region_img, (x, y, region_w, region_h)) in enumerate(regions):
                    self.log.debug("hf_trocr", f"Обработка региона {i+1}/{len(regions)}: {x},{y} размером {region_w}x{region_h}")
                    text = self._recognize_single_image(region_img)
                    
                    if text:  # Пропускаем пустые результаты
                        all_texts.append(text)
                        # Создаём элемент для этого региона
                        rect = Rect(
                            x=screenshot.window_rect.x + x,
                            y=screenshot.window_rect.y + y,
                            width=region_w,
                            height=region_h,
                        )
                        element = TextElement(
                            text=text,
                            bbox=rect,
                            confidence=1.0,
                            level="block",
                            language=None,
                        )
                        all_elements.append(element)
                        self.log.debug("hf_trocr", f"Регион {i+1}: распознано '{text[:50]}...' ({len(text)} символов)")
                
                # Объединяем все тексты
                full_text = "\n".join(all_texts)
                self.log.info("hf_trocr", f"Распознано {len(all_elements)} регионов, всего {len(full_text)} символов")
                
                if not all_elements:
                    self.log.warn("hf_trocr", "Не удалось распознать текст ни в одном регионе")
                    return OCRResult(elements=[], full_text="")
                
                return OCRResult(elements=all_elements, full_text=full_text)
            else:
                # Обрабатываем изображение целиком
                text = self._recognize_single_image(pil_img)
                
                self.log.debug("hf_trocr", f"Распознанный текст (длина {len(text)}): {text[:100]}...")
                
                if not text:
                    self.log.warn("hf_trocr", "TrOCR вернул пустой текст")
                    return OCRResult(elements=[], full_text="")

                # TrOCR не выдаёт боксы — помещаем как единый блок текста на весь кадр
                rect = Rect(
                    x=screenshot.window_rect.x,
                    y=screenshot.window_rect.y,
                    width=screenshot.width,
                    height=screenshot.height,
                )
                element = TextElement(
                    text=text,
                    bbox=rect,
                    confidence=1.0,
                    level="block",
                    language=None,
                )
                
                self.log.info("hf_trocr", f"Распознано {len(text)} символов текста")
                return OCRResult(elements=[element], full_text=text)
            
        except Exception as exc:
            import traceback
            self.log.error("hf_trocr", f"Ошибка при распознавании текста: {exc}")
            self.log.debug("hf_trocr", f"Трассировка ошибки:\n{traceback.format_exc()}")
            # Возвращаем пустой результат вместо падения
            return OCRResult(elements=[], full_text="")



