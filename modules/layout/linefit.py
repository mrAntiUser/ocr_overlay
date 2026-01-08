"""Layout engine: fit translated text into OCR line boxes with per-line font sizing.

This module calculates font size based on the height of each recognized line box,
remembers line positions, and outputs translated text line-by-line in those positions.
If the translated text takes more lines than recognized, the font size is iteratively
reduced until it fits.
"""

from __future__ import annotations

from typing import List, Tuple

from PIL import Image, ImageDraw, ImageFont

from common.interfaces import LayoutModule
from common.models import OCRResult, Screenshot, TextLayout


class LineFitLayout(LayoutModule):
    """
    Line-fit layout:
    - Calculates font size based on each line box height using canvas text measurement
    - Remembers position of each line
    - Outputs translated text line-by-line in saved coordinates
    - Calculates how many lines the translated text will take (by actually measuring it)
    - If text takes fewer lines: uses calculated font size for that number of lines
    - If text takes more lines: reduces font size by coefficient and repeats until it fits
    """

    def __init__(
        self,
        font_path: str | None = None,
        padding_x: int = 10,
        padding_y: int = 6,
        shrink_coeff: float = 0.95,
    ):
        self.font_path = font_path
        self.padding_x = padding_x
        self.padding_y = padding_y
        self.shrink_coeff = float(shrink_coeff)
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

    def _measure_text(self, text: str, font) -> Tuple[int, int]:
        """Measure text dimensions (width, height)."""
        bbox = self._measure_draw.textbbox((0, 0), text, font=font)
        return bbox[2] - bbox[0], bbox[3] - bbox[1]

    def _measure_multiline(self, text: str, font, spacing: int) -> Tuple[int, int]:
        """Measure multiline text dimensions (width, height)."""
        bbox = self._measure_draw.multiline_textbbox((0, 0), text, font=font, spacing=spacing)
        return bbox[2] - bbox[0], bbox[3] - bbox[1]

    def _wrap_text_to_width(self, text: str, font, max_width: int) -> List[str]:
        """Wrap text to fit within max_width, returning list of lines."""
        text = (text or "").strip()
        if not text:
            return [""]
        
        words = text.split()
        lines: List[str] = []
        current_line = ""
        
        for word in words:
            if not current_line:
                candidate = word
            else:
                candidate = f"{current_line} {word}"
            
            width, _ = self._measure_text(candidate, font)
            if width <= max_width:
                current_line = candidate
            else:
                if current_line:
                    lines.append(current_line)
                # Handle ultra-long words
                if not current_line:
                    # Word itself is too long, break it by characters
                    current_line = word
                    while current_line:
                        width, _ = self._measure_text(current_line, font)
                        if width <= max_width:
                            break
                        # Remove last character
                        current_line = current_line[:-1]
                    if current_line:
                        lines.append(current_line)
                        current_line = word[len(current_line):]
                    else:
                        current_line = word
                else:
                    current_line = word
        
        if current_line:
            lines.append(current_line)
        
        return lines or [""]

    def _calculate_font_size_for_height(self, line_height: int, min_size: int = 8, max_size: int = 96) -> int:
        """
        Calculate font size that fits within line_height using binary search.
        Returns the largest font size where text height <= line_height.
        """
        lo = min_size
        hi = min(max_size, max(min_size, line_height))
        best_size = lo
        
        while lo <= hi:
            mid = (lo + hi) // 2
            font = self._load_font(mid)
            # Measure height of a typical character
            _, h = self._measure_text("Ag", font)
            if h <= line_height:
                best_size = mid
                lo = mid + 1
            else:
                hi = mid - 1
        
        return best_size

    def _count_lines_for_text(
        self, text: str, font_size: int, max_width: int, line_height: int
    ) -> Tuple[int, List[str]]:
        """
        Calculate how many lines the text will take when wrapped to max_width
        with given font_size, where each line has height line_height.
        Returns (number_of_lines, wrapped_lines_list).
        """
        font = self._load_font(font_size)
        wrapped_lines = self._wrap_text_to_width(text, font, max_width)
        # Measure actual height of wrapped text
        if wrapped_lines:
            wrapped_text = "\n".join(wrapped_lines)
            _, actual_height = self._measure_multiline(wrapped_text, font, spacing=0)
            # Calculate how many lines this height represents
            num_lines = max(1, int((actual_height + line_height - 1) // line_height))
        else:
            num_lines = 1
        return num_lines, wrapped_lines

    def _fit_text_to_lines(
        self,
        text: str,
        line_boxes: List[Tuple[int, int, int, int]],  # List of (x, y, width, height)
        shrink_coeff: float,
    ) -> Tuple[str, float, List[Tuple[int, int, int, int]]]:
        """
        Fit text into the given line boxes.
        
        Returns:
            (wrapped_text, font_size, line_boxes_for_output)
        """
        if not line_boxes:
            return text or "", 12.0, []
        
        num_lines = len(line_boxes)
        
        # Calculate base font size for each line based on its height
        base_font_sizes = []
        for _, _, _, line_h in line_boxes:
            base_font_size = self._calculate_font_size_for_height(line_h - self.padding_y)
            base_font_sizes.append(base_font_size)
        
        # Use minimum base font size to ensure all lines can fit
        base_font_size = min(base_font_sizes) if base_font_sizes else 12
        
        # Get max width from line boxes
        max_width = max(w - self.padding_x for _, _, w, _ in line_boxes) if line_boxes else 100
        line_height = min(h for _, _, _, h in line_boxes) if line_boxes else 20
        
        # Start with base font size
        font_size = float(base_font_size)
        max_iterations = 50  # Prevent infinite loop
        iteration = 0
        
        wrapped_lines = []
        while iteration < max_iterations:
            # Count how many lines the text will take
            num_lines_needed, wrapped_lines = self._count_lines_for_text(
                text, int(font_size), max_width, line_height
            )
            
            if num_lines_needed <= num_lines:
                # Text fits! Use this font size
                break
            else:
                # Text doesn't fit, reduce font size
                font_size = font_size * shrink_coeff
                iteration += 1
        
        # Final wrap with determined font size (if not already wrapped)
        if not wrapped_lines:
            font = self._load_font(int(font_size))
            wrapped_lines = self._wrap_text_to_width(text, font, max_width)
        
        # If we have fewer lines than boxes, recalculate font size for the actual number of lines
        actual_num_lines = len(wrapped_lines)
        if actual_num_lines < num_lines and actual_num_lines > 0:
            # Use font size calculated for the first N line boxes (where N = actual_num_lines)
            # Calculate average font size for the lines we actually need
            avg_font_size = sum(base_font_sizes[:actual_num_lines]) / actual_num_lines
            # Try this font size and see if it still fits
            test_font_size = float(avg_font_size)
            test_num_lines, test_wrapped_lines = self._count_lines_for_text(
                text, int(test_font_size), max_width, line_height
            )
            if test_num_lines <= num_lines:
                font_size = test_font_size
                wrapped_lines = test_wrapped_lines
        
        # Prepare output line boxes (use original line boxes, but only for lines we have)
        output_line_boxes = []
        for i, line_box in enumerate(line_boxes):
            if i < len(wrapped_lines):
                output_line_boxes.append(line_box)
        
        wrapped_text = "\n".join(wrapped_lines)
        
        return wrapped_text, float(font_size), output_line_boxes

    def calculate(
        self,
        screenshot: Screenshot,
        ocr_result: OCRResult,
        translations: List[str],
    ) -> List[TextLayout]:
        """
        Calculate layout for translated text, placing it line-by-line in original line positions.
        """
        layouts = []
        
        for elem, translation in zip(ocr_result.elements, translations):
            raw_text = translation if isinstance(translation, str) else str(translation)
            
            # Get line boxes from element
            if elem.line_bboxes:
                # Use provided line boxes
                line_boxes = [
                    (bbox.x, bbox.y, bbox.width, bbox.height) for bbox in elem.line_bboxes
                ]
            else:
                # Use main bbox as single line
                line_boxes = [
                    (elem.bbox.x, elem.bbox.y, elem.bbox.width, elem.bbox.height)
                ]
            
            # Fit text to lines
            wrapped_text, font_size, output_line_boxes = self._fit_text_to_lines(
                raw_text, line_boxes, self.shrink_coeff
            )
            
            # Convert output_line_boxes back to Rect objects
            from common.models import Rect
            line_bboxes_rects = [
                Rect(x=x, y=y, width=w, height=h)
                for x, y, w, h in output_line_boxes
            ]
            
            layouts.append(
                TextLayout(
                    text=wrapped_text,
                    bbox=elem.bbox,  # Full bbox for blurring
                    font_size=font_size,
                    line_spacing=1.0,
                    line_bboxes=line_bboxes_rects if line_bboxes_rects else None,
                )
            )
        
        return layouts

