"""Heuristic text grouping module (words/lines -> sentence-like blocks).

Goal:
- Take OCR word/line boxes and group neighboring fragments horizontally into a larger block.
- Preserve bounding boxes so translated text can be drawn in the correct position later.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from statistics import median
from typing import List, Tuple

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
    """
    Simple spatial grouping:
    1) cluster elements into lines using y-center proximity + vertical overlap
    2) within each line, join neighbors if horizontal gap is small
    """

    def __init__(
        self,
        min_vertical_overlap: float = 0.3,
        max_line_y_gap_ratio: float = 0.6,
        max_word_gap_ratio: float = 1.2,
    ):
        self.min_vertical_overlap = min_vertical_overlap
        self.max_line_y_gap_ratio = max_line_y_gap_ratio
        self.max_word_gap_ratio = max_word_gap_ratio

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

        grouped: List[TextElement] = []
        full_lines: List[str] = []

        for ln in lines:
            # Within each line cluster, group into sentence-like blocks by x-gap
            for chunk in self._group_line(ln.elems):
                rect = _rect_union([e.bbox for e in chunk])
                text = _join_tokens([e.text for e in chunk])
                if not text:
                    continue
                conf = sum(e.confidence for e in chunk) / max(1, len(chunk))
                grouped.append(
                    TextElement(
                        text=text,
                        bbox=rect,
                        confidence=float(conf),
                        level="group",
                        language=None,
                    )
                )
                full_lines.append(text)

        return OCRResult(elements=grouped, full_text="\n".join(full_lines))


