"""HuggingFace TrOCR-based OCR module."""
from dataclasses import dataclass
from typing import Optional

import torch
from PIL import Image
from transformers import TrOCRProcessor, VisionEncoderDecoderModel

from common.interfaces import OCRModule
from common.models import OCRResult, Rect, Screenshot, TextElement


@dataclass
class HFTrocrConfig:
    model_id: str = "microsoft/trocr-base-printed"
    device: str = "cuda" if torch.cuda.is_available() else "cpu"


class HFTrocrOCR(OCRModule):
    """OCR via TrOCR (sequence-to-sequence, без боксов — создаёт один блок)."""

    def __init__(self, config: Optional[HFTrocrConfig] = None):
        cfg = config or HFTrocrConfig()
        self.processor = TrOCRProcessor.from_pretrained(cfg.model_id)
        self.model = VisionEncoderDecoderModel.from_pretrained(cfg.model_id).to(
            cfg.device
        )
        self.device = cfg.device

    def recognize(self, screenshot: Screenshot) -> OCRResult:
        if screenshot.image is None:
            return OCRResult(elements=[], full_text="")

        # BGR -> RGB -> PIL
        pil_img = Image.fromarray(screenshot.image[..., ::-1])
        pixel_values = self.processor(images=pil_img, return_tensors="pt").pixel_values
        pixel_values = pixel_values.to(self.device)

        with torch.inference_mode():
            generated_ids = self.model.generate(pixel_values)
        text = self.processor.batch_decode(generated_ids, skip_special_tokens=True)[0]

        # TrOCR не выдаёт боксы — помещаем как единый блок текста на весь кадр.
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
        return OCRResult(elements=[element], full_text=text)



