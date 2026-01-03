
"""Layout engine: fit translated text into OCR boxes (wrap + font size)."""

from __future__ import annotations

from typing import List, Tuple

from PIL import Image, ImageDraw, ImageFont

from common.interfaces import LayoutModule
from common.models import TextLayout


class DummyLayout(LayoutModule):
    """
    Fit layout:
    - Wraps text to bbox width by inserting '\\n'
    - Picks the largest font size that fits into bbox (width+height)
    """

    def __init__(
        self,
        font_path: str | None = None,
        padding_x: int = 10,
        padding_y: int = 6,
        autowrap_multiline_font_scale: float = 0.5,
    ):
        self.font_path = font_path
        self.padding_x = padding_x
        self.padding_y = padding_y
        self.autowrap_multiline_font_scale = float(autowrap_multiline_font_scale)
        # 1x1 canvas for text measurement (PIL)
        self._measure_img = Image.new("RGB", (1, 1))
        self._measure_draw = ImageDraw.Draw(self._measure_img)

    def _load_font(self, size: int):
        try:
            if self.font_path:
                return ImageFont.truetype(self.font_path, size)
        except Exception:
            pass
        return ImageFont.load_default()

    def _measure_multiline(self, text: str, font, spacing: int) -> Tuple[int, int]:
        bbox = self._measure_draw.multiline_textbbox((0, 0), text, font=font, spacing=spacing)
        return bbox[2] - bbox[0], bbox[3] - bbox[1]

    def _split_long_token(self, token: str, font, max_width: int) -> List[str]:
        # Worst case: break a long token by characters.
        out: List[str] = []
        cur = ""
        for ch in token:
            candidate = cur + ch
            w, _ = self._measure_multiline(candidate, font, spacing=0)
            if w <= max_width or not cur:
                cur = candidate
            else:
                out.append(cur)
                cur = ch
        if cur:
            out.append(cur)
        return out

    def _wrap_paragraph(self, text: str, font, max_width: int) -> List[str]:
        text = (text or "").strip()
        if not text:
            return [""]
        words = text.split()
        lines: List[str] = []
        cur = ""
        for w in words:
            if not cur:
                cur = w
            else:
                candidate = f"{cur} {w}"
                width, _ = self._measure_multiline(candidate, font, spacing=0)
                if width <= max_width:
                    cur = candidate
                else:
                    lines.append(cur)
                    cur = w

            # Handle ultra-long tokens that still don't fit.
            width, _ = self._measure_multiline(cur, font, spacing=0)
            if width > max_width:
                parts = self._split_long_token(cur, font, max_width=max_width)
                lines.extend(parts[:-1])
                cur = parts[-1] if parts else ""
        if cur:
            lines.append(cur)
        return lines or [""]

    def _wrap_preserving_newlines(self, text: str, font, max_width: int) -> str:
        # Keep existing '\\n' as hard breaks, but wrap each paragraph to width.
        parts = (text or "").split("\n")
        out_lines: List[str] = []
        for p in parts:
            if not p.strip():
                out_lines.append("")
                continue
            out_lines.extend(self._wrap_paragraph(p, font, max_width=max_width))
        return "\n".join(out_lines)

    def _fit_text(self, text: str, box_w: int, box_h: int, line_spacing: float) -> Tuple[str, float]:
        max_w = max(1, box_w - self.padding_x)
        max_h = max(1, box_h - self.padding_y)

        # Search font size. Upper bound: bbox height, but clamp for sanity.
        lo = 10
        hi = max(lo, min(96, int(box_h)))
        best_size = lo
        best_text = text or ""
        had_hard_breaks = "\n" in (text or "")

        while lo <= hi:
            mid = (lo + hi) // 2
            font = self._load_font(mid)
            spacing_px = max(0, int(mid * (line_spacing - 1.0)))
            wrapped = self._wrap_preserving_newlines(text or "", font, max_width=max_w)
            w, h = self._measure_multiline(wrapped, font, spacing=spacing_px)
            if w <= max_w and h <= max_h:
                best_size = mid
                best_text = wrapped
                lo = mid + 1
            else:
                hi = mid - 1

        # Safety: if we had a single-line input but wrapping introduced multiple lines,
        # shrink font size a bit to account for measurement/rendering differences.
        if (not had_hard_breaks) and ("\n" in (best_text or "")):
            best_size = max(8, int(best_size * self.autowrap_multiline_font_scale))

        return best_text, float(best_size)

    def calculate(self, screenshot, ocr_result, translations):
        layouts = []
        for elem, text in zip(ocr_result.elements, translations):
            raw = text if isinstance(text, str) else str(text)
            fitted_text, font_size = self._fit_text(
                raw,
                box_w=elem.bbox.width,
                box_h=elem.bbox.height,
                line_spacing=1.0,
            )
            layouts.append(
                TextLayout(
                    text=fitted_text,
                    bbox=elem.bbox,
                    font_size=font_size,
                    line_spacing=1.0,
                )
            )
        return layouts
