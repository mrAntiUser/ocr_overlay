"""Renderer that overlays text layouts onto the screenshot."""
import os
from typing import Optional

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from core.logger import get_logger
from common.interfaces import RenderModule
from common.models import Screenshot, TextLayout


class BasicRenderer(RenderModule):
    def __init__(self, font_path: Optional[str] = None):
        self.font_path = font_path
        self.ft2 = None
        self._warned_no_freetype = False
        if font_path and hasattr(cv2, "freetype"):
            try:
                self.ft2 = cv2.freetype.createFreeType2()
                self.ft2.loadFontData(fontFileName=font_path, id=0)
            except Exception as exc:  # noqa: BLE001
                get_logger().warn("render", f"Failed to init FreeType font '{font_path}': {exc}")
                self.ft2 = None
        elif font_path and not hasattr(cv2, "freetype"):
            # OpenCV built without freetype; we'll rely on PIL instead.
            self.ft2 = None

        # PIL font fallback for Cyrillic if FreeType is unavailable.
        try:
            if font_path and os.path.isfile(font_path):
                self.pil_font_path = font_path
            else:
                # Use bundled DejaVuSans if available.
                self.pil_font_path = "DejaVuSans.ttf"
            # Lazy load in render to allow dynamic sizing.
        except Exception:
            self.pil_font_path = None

    def render(self, screenshot: Screenshot, layouts: list[TextLayout]):
        if screenshot.image is None:
            return None

        img = screenshot.image.copy()

        for layout in layouts:
            x, y, w, h = (
                layout.bbox.x - screenshot.window_rect.x,
                layout.bbox.y - screenshot.window_rect.y,
                layout.bbox.width,
                layout.bbox.height,
            )
            # Clamp to image bounds
            x = max(0, x)
            y = max(0, y)
            w = max(1, min(w, screenshot.width - x))
            h = max(1, min(h, screenshot.height - y))

            # Blur the region behind the text to improve readability.
            roi = img[y : y + h, x : x + w]
            if roi.size > 0:
                blurred = cv2.GaussianBlur(roi, ksize=(0, 0), sigmaX=5)
                img[y : y + h, x : x + w] = blurred
                avg_color = blurred.mean(axis=(0, 1))  # BGR
            else:
                avg_color = np.array([255, 255, 255])

            # Choose text color with contrast to background (simple threshold).
            luminance = 0.299 * avg_color[2] + 0.587 * avg_color[1] + 0.114 * avg_color[0]
            text_color = (0, 0, 0) if luminance > 128 else (255, 255, 255)

            # Draw text in black
            if self.ft2:
                font_height = max(12, int(layout.font_size))
                try:
                    # Center vertically using text size.
                    (text_w, text_h), baseline = self.ft2.getTextSize(
                        layout.text, fontHeight=font_height, thickness=-1
                    )
                    ty = y + (h + text_h - baseline) // 2
                    self.ft2.putText(
                        img,
                        layout.text,
                        (x + 5, ty),
                        fontHeight=font_height,
                        color=text_color,
                        thickness=-1,
                        line_type=cv2.LINE_AA,
                        bottomLeftOrigin=False,
                    )
                    continue
                except Exception as exc:  # noqa: BLE001
                    get_logger().warn("render", f"FreeType draw failed, fallback to Hershey: {exc}")

            # Fallback to PIL draw to ensure Cyrillic glyphs.
            try:
                pil_img = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
                draw = ImageDraw.Draw(pil_img)
                font_height = max(12, int(layout.font_size))
                font = (
                    ImageFont.truetype(self.pil_font_path, font_height)
                    if self.pil_font_path
                    else ImageFont.load_default()
                )
                bbox = draw.textbbox((0, 0), layout.text, font=font)
                text_h = bbox[3] - bbox[1]
                ty = y + (h - text_h) // 2
                draw.text((x + 5, ty), layout.text, font=font, fill=text_color[::-1])  # PIL expects RGB
                img = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)
            except Exception as exc:  # noqa: BLE001
                # Final fallback: Hershey (may show '?' if glyphs absent).
                font = cv2.FONT_HERSHEY_SIMPLEX
                font_scale = max(0.3, layout.font_size / 30.0)
                thickness = max(1, int(layout.font_size / 15))
                (tw, th), baseline = cv2.getTextSize(layout.text, font, font_scale, thickness)
                ty = y + (h + th - baseline) // 2
                cv2.putText(
                    img,
                    layout.text,
                    (x + 5, ty),
                    font,
                    font_scale,
                    text_color,
                    thickness,
                    lineType=cv2.LINE_AA,
                )

        return img



