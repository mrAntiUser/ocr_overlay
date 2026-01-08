"""Модуль эвристической группировки текста (слова/строки -> блоки, похожие на предложения).

Цель:
- Взять элементы OCR (слова/строки) и сгруппировать соседние фрагменты горизонтально в большие блоки.
- Сохранить ограничивающие рамки, чтобы переведённый текст можно было нарисовать в правильной позиции.

Алгоритм:
1. Кластеризация элементов в строки на основе близости по Y-координате и вертикального перекрытия
2. Внутри каждой строки объединение соседей, если горизонтальный зазор мал
3. Опционально: объединение соседних строк вертикально в многострочные блоки ("абзацы")
"""

from __future__ import annotations

from dataclasses import dataclass, field
from statistics import median
from typing import List

from common.interfaces import TextGroupingModule
from common.models import OCRResult, Rect, Screenshot, TextElement


def _rect_right(r: Rect) -> int:
    return r.x + r.width


def _rect_bottom(r: Rect) -> int:
    return r.y + r.height


def _rect_union(rects: List[Rect]) -> Rect:
    x0 = min(r.x for r in rects)
    y0 = min(r.y for r in rects)
    x1 = max(_rect_right(r) for r in rects)
    y1 = max(_rect_bottom(r) for r in rects)
    return Rect(x=x0, y=y0, width=max(1, x1 - x0), height=max(1, y1 - y0))


def _vertical_overlap_ratio(a: Rect, b: Rect) -> float:
    top = max(a.y, b.y)
    bottom = min(_rect_bottom(a), _rect_bottom(b))
    inter = max(0, bottom - top)
    denom = max(1, min(a.height, b.height))
    return inter / denom


def _horizontal_overlap_ratio(a: Rect, b: Rect) -> float:
    left = max(a.x, b.x)
    right = min(_rect_right(a), _rect_right(b))
    inter = max(0, right - left)
    denom = max(1, min(a.width, b.width))
    return inter / denom


def _join_tokens(tokens: List[str]) -> str:
    """
    Join tokens into a readable sentence-like string.
    Basic punctuation handling: no space before ",.;:!?)" and no space after "(".
    """
    out: List[str] = []
    no_space_before = {",", ".", ";", ":", "!", "?", ")", "]", "}", "%"}
    no_space_after = {"(", "[", "{"}
    for tok in tokens:
        tok = tok.strip()
        if not tok:
            continue
        if not out:
            out.append(tok)
            continue
        prev = out[-1]
        if tok in no_space_before:
            out[-1] = prev + tok
        elif prev in no_space_after:
            out[-1] = prev + tok
        else:
            out.append(" " + tok)
    return "".join(out).strip()


@dataclass
class _LineCluster:
    elems: List[TextElement] = field(default_factory=list)

    @property
    def y_center(self) -> float:
        if not self.elems:
            return 0.0
        return sum(e.bbox.y + e.bbox.height / 2 for e in self.elems) / len(self.elems)

    @property
    def height_med(self) -> float:
        if not self.elems:
            return 0.0
        return float(median([max(1, e.bbox.height) for e in self.elems]))


class SpatialTextGrouping(TextGroupingModule):
    """Модуль пространственной группировки текста.
    
    Простая пространственная группировка:
    1. Кластеризация элементов в строки на основе близости центров по Y и вертикального перекрытия
    2. Внутри каждой строки объединение соседей, если горизонтальный зазор мал
    3. Опционально: объединение соседних строк вертикально в многострочные блоки ("абзацы")
    
    Особенности:
    - Сохраняет структуру многострочного текста (использует '\n' между строками)
    - Учитывает размер шрифта для определения разных абзацев
    - Сохраняет line_bboxes для точного размещения перевода построчно
    """

    def __init__(
        self,
        min_vertical_overlap: float = 0.3,
        max_line_y_gap_ratio: float = 0.6,
        max_word_gap_ratio: float = 1.2,
        # Paragraph merging tuning:
        enable_paragraph_merge: bool = True,
        max_paragraph_y_gap_ratio: float = 1.2,
        min_paragraph_x_overlap: float = 0.35,
        font_size_tolerance: float = 0.2,
    ):
        """Инициализирует модуль пространственной группировки текста.
        
        Args:
            min_vertical_overlap: Минимальное вертикальное перекрытие для объединения в строку (0.0-1.0)
            max_line_y_gap_ratio: Максимальный зазор по Y относительно высоты строки для объединения
            max_word_gap_ratio: Максимальный горизонтальный зазор между словами относительно высоты
            enable_paragraph_merge: Включить ли объединение строк в абзацы (многострочные блоки)
            max_paragraph_y_gap_ratio: Максимальный вертикальный зазор для объединения в абзац
            min_paragraph_x_overlap: Минимальное горизонтальное перекрытие для объединения в абзац
            font_size_tolerance: Погрешность размера шрифта для определения разных абзацев (0.0-1.0)
        """
        self.min_vertical_overlap = min_vertical_overlap
        self.max_line_y_gap_ratio = max_line_y_gap_ratio
        self.max_word_gap_ratio = max_word_gap_ratio
        self.enable_paragraph_merge = enable_paragraph_merge
        self.max_paragraph_y_gap_ratio = max_paragraph_y_gap_ratio
        self.min_paragraph_x_overlap = min_paragraph_x_overlap
        self.font_size_tolerance = font_size_tolerance

    def _assign_to_line(self, lines: List[_LineCluster], elem: TextElement) -> None:
        best_idx = None
        best_score = 1e9
        for i, line in enumerate(lines):
            if not line.elems:
                continue
            # y proximity check
            y_gap = abs((elem.bbox.y + elem.bbox.height / 2) - line.y_center)
            max_gap = max(2.0, line.height_med * self.max_line_y_gap_ratio)
            if y_gap > max_gap:
                continue
            # overlap check with any existing element (cheap: compare with last)
            if _vertical_overlap_ratio(elem.bbox, line.elems[-1].bbox) < self.min_vertical_overlap:
                continue
            if y_gap < best_score:
                best_score = y_gap
                best_idx = i
        if best_idx is None:
            lines.append(_LineCluster(elems=[elem]))
        else:
            lines[best_idx].elems.append(elem)

    def _group_line(self, elems: List[TextElement]) -> List[List[TextElement]]:
        elems = sorted(elems, key=lambda e: (e.bbox.x, e.bbox.y))
        groups: List[List[TextElement]] = []
        cur: List[TextElement] = []
        for e in elems:
            if not cur:
                cur = [e]
                continue
            prev = cur[-1]
            gap = e.bbox.x - _rect_right(prev.bbox)
            height_ref = max(1, int(max(prev.bbox.height, e.bbox.height)))
            max_gap = self.max_word_gap_ratio * height_ref
            if gap <= max_gap:
                cur.append(e)
            else:
                groups.append(cur)
                cur = [e]
        if cur:
            groups.append(cur)
        return groups

    def _chunks_to_multiline_blocks(
        self, chunks: List[TextElement], chunk_heights: dict[int, float]
    ) -> List[TextElement]:
        """
        Merge line chunks vertically into paragraph-like blocks while preserving line breaks.
        Output TextElement.text uses '\n' between original lines.
        
        Rules for merging:
        1. Lines with different font sizes (with small tolerance) are different paragraphs
        2. If gap between lines > half of upper line height, they are different paragraphs
        3. If a line is short (less than 2/3 of line above), it's the last line of paragraph,
           next line starts a new paragraph
        """
        if not chunks:
            return []
        if not self.enable_paragraph_merge:
            # No vertical merge: return as-is
            return chunks

        # Sort by vertical position then x, but keep original indices
        chunks_with_idx = [(elem, idx) for idx, elem in enumerate(chunks)]
        chunks_sorted = sorted(chunks_with_idx, key=lambda item: (item[0].bbox.y + item[0].bbox.height / 2, item[0].bbox.x))

        blocks: List[List[tuple[TextElement, int]]] = []  # Store (element, index) tuples
        cur: List[tuple[TextElement, int]] = []

        def _should_merge(prev_elem: TextElement, prev_idx: int, nxt_elem: TextElement, nxt_idx: int, cur_block: List[tuple[TextElement, int]]) -> bool:
            """
            Determine if two consecutive lines should be merged into the same paragraph.
            Returns False if they should be in different paragraphs.
            
            Args:
                prev_elem: Previous line element
                prev_idx: Index of previous element in original chunks list
                nxt_elem: Next line element to check
                nxt_idx: Index of next element in original chunks list
                cur_block: Current block being built (to check against max width in block)
            """
            # Get representative heights (median of source element heights) for more stable comparison
            height_prev = chunk_heights.get(prev_idx, prev_elem.bbox.height)
            height_next = chunk_heights.get(nxt_idx, nxt_elem.bbox.height)
            
            # Rule 1: Different font sizes (with tolerance from config) = different paragraphs
            if height_prev > 0 and height_next > 0:
                size_ratio = min(height_prev, height_next) / max(height_prev, height_next)
                if size_ratio < (1.0 - self.font_size_tolerance):
                    # Font sizes differ significantly - different paragraphs
                    return False
            
            # Rule 2: Gap > two thirds of upper line height = different paragraphs
            gap = nxt_elem.bbox.y - _rect_bottom(prev_elem.bbox)
            two_thirds_prev_height = height_prev * (2.0 / 3.0)
            if gap > two_thirds_prev_height:
                return False
            
            # Rule 3: Short line (< 2/3 of max width in block) = last line of paragraph
            # Check if previous line (prev) is short compared to max width in current block
            # If prev is short, it's the last line, so don't merge nxt with it
            if cur_block:
                max_width_in_block = max(e.bbox.width for e, _ in cur_block)
                width_prev = prev_elem.bbox.width
                if max_width_in_block > 0 and width_prev > 0:
                    width_ratio = width_prev / max_width_in_block
                    if width_ratio < (2.0 / 3.0):  # Less than 2/3
                        # Previous line is short - it's the last line, don't merge next
                        return False
            
            # Must overlap in X to avoid merging separate columns
            if _horizontal_overlap_ratio(prev_elem.bbox, nxt_elem.bbox) < self.min_paragraph_x_overlap:
                return False
            
            return True

        for elem, idx in chunks_sorted:
            if not cur:
                cur = [(elem, idx)]
                continue
            prev_elem, prev_idx = cur[-1]
            if _should_merge(prev_elem, prev_idx, elem, idx, cur):
                cur.append((elem, idx))
            else:
                blocks.append(cur)
                cur = [(elem, idx)]
        if cur:
            blocks.append(cur)

        merged: List[TextElement] = []
        for block in blocks:
            # Extract elements from (element, index) tuples
            block_elems = [elem for elem, _ in block]
            # Within block, rebuild visual lines (y-buckets), then join same-line chunks by space.
            block_sorted = sorted(block_elems, key=lambda e: (e.bbox.y + e.bbox.height / 2, e.bbox.x))
            line_buckets: List[List[TextElement]] = []

            for e in block_sorted:
                placed = False
                for bucket in line_buckets:
                    # Same line if y-centers are close and overlap vertically
                    ref = bucket[-1]
                    y_gap = abs((e.bbox.y + e.bbox.height / 2) - (ref.bbox.y + ref.bbox.height / 2))
                    h_ref = max(1, int(max(ref.bbox.height, e.bbox.height)))
                    if y_gap <= 0.5 * h_ref and _vertical_overlap_ratio(ref.bbox, e.bbox) >= self.min_vertical_overlap:
                        bucket.append(e)
                        placed = True
                        break
                if not placed:
                    line_buckets.append([e])

            # Normalize each line: left-to-right join.
            lines_text: List[str] = []
            lines_rects: List[Rect] = []
            rects: List[Rect] = []
            confs: List[float] = []
            for bucket in line_buckets:
                bucket = sorted(bucket, key=lambda e: e.bbox.x)
                line_text = _join_tokens([e.text for e in bucket])
                line_rect = _rect_union([e.bbox for e in bucket])
                lines_text.append(line_text)
                lines_rects.append(line_rect)
                rects.extend([e.bbox for e in bucket])
                confs.extend([float(e.confidence) for e in bucket])

            # Keep only non-empty lines, keep bbox alignment with text lines.
            filtered_lines: List[str] = []
            filtered_rects: List[Rect] = []
            for t, r in zip(lines_text, lines_rects):
                if t and t.strip():
                    filtered_lines.append(t.strip())
                    filtered_rects.append(r)

            text = "\n".join(filtered_lines).strip()
            if not text:
                continue
            rect = _rect_union(rects)
            conf = sum(confs) / max(1, len(confs))
            merged.append(
                TextElement(
                    text=text,
                    bbox=rect,
                    confidence=float(conf),
                    level="group",
                    language=None,
                    line_bboxes=filtered_rects or None,
                )
            )

        return merged

    def group(self, screenshot: Screenshot, ocr_result: OCRResult) -> OCRResult:
        # Normalize: keep only meaningful tokens
        elems = [
            e
            for e in ocr_result.elements
            if e.text and e.text.strip() and e.bbox.width > 0 and e.bbox.height > 0
        ]
        if not elems:
            return OCRResult(elements=[], full_text="")

        # Sort by y then x to build lines
        elems_sorted = sorted(elems, key=lambda e: (e.bbox.y + e.bbox.height / 2, e.bbox.x))
        lines: List[_LineCluster] = []
        for e in elems_sorted:
            self._assign_to_line(lines, e)

        # Sort lines top-to-bottom
        lines = sorted(lines, key=lambda ln: ln.y_center)

        # Step A: build line chunks (single-line blocks)
        chunks: List[TextElement] = []
        # Store representative heights (median of source element heights) for each chunk
        # Key: index in chunks list, Value: representative height
        chunk_heights: dict[int, float] = {}

        for ln in lines:
            # Within each line cluster, group into sentence-like blocks by x-gap
            for chunk in self._group_line(ln.elems):
                rect = _rect_union([e.bbox for e in chunk])
                text = _join_tokens([e.text for e in chunk])
                if not text:
                    continue
                conf = sum(e.confidence for e in chunk) / max(1, len(chunk))
                # Calculate representative height: median of source element heights
                # This is more stable than bbox.height which can be affected by capital letters
                source_heights = [e.bbox.height for e in chunk if e.bbox.height > 0]
                if source_heights:
                    representative_height = float(median(source_heights))
                else:
                    representative_height = float(rect.height)
                
                chunk_elem = TextElement(
                    text=text,
                    bbox=rect,
                    confidence=float(conf),
                    level="line",
                    language=None,
                    line_bboxes=[rect],
                )
                chunk_idx = len(chunks)
                chunks.append(chunk_elem)
                # Store representative height using chunk index
                chunk_heights[chunk_idx] = representative_height

        # Step B: optionally merge vertically into multi-line blocks and preserve '\n'
        grouped = self._chunks_to_multiline_blocks(chunks, chunk_heights)
        full_text = "\n\n".join([e.text for e in grouped if e.text]).strip()
        return OCRResult(elements=grouped, full_text=full_text)


