
"""Shared data models."""
from dataclasses import dataclass
from typing import List

@dataclass
class Rect:
    x: int
    y: int
    width: int
    height: int

@dataclass
class Screenshot:
    image: object
    width: int
    height: int
    scale: float
    window_rect: Rect

@dataclass
class TextElement:
    text: str
    bbox: Rect
    confidence: float
    level: str
    language: str | None = None

@dataclass
class OCRResult:
    elements: List[TextElement]
    full_text: str


@dataclass
class TextLayout:
    text: str
    bbox: Rect
    font_size: float
    line_spacing: float = 1.0
