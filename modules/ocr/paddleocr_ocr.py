"""PaddleOCR-based OCR module."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from common.interfaces import OCRModule
from common.models import OCRResult, Rect, Screenshot, TextElement


class PaddleOCREngine(OCRModule):
    """
    PaddleOCR wrapper.

    Notes:
    - PaddleOCR returns boxes as 4 points: [top-left, top-right, bottom-right, bottom-left].
    - We convert the polygon to an axis-aligned Rect for downstream layout/overlay.
    """

    def __init__(
        self,
        lang: str = "en",
        use_angle_cls: bool = True,
        use_gpu: bool = False,
        show_log: bool = False,
        debug: bool = False,
    ):
        try:
            from paddleocr import PaddleOCR  # type: ignore
        except ModuleNotFoundError as exc:  # pragma: no cover
            raise RuntimeError(
                "PaddleOCR выбран как ocr_backend, но пакет 'paddleocr' не установлен. "
                "Установите зависимости из requirements.txt."
            ) from exc

        # PaddleOCR has (at least) two different public APIs:
        # - v2.x classic API: PaddleOCR(use_angle_cls=..., use_gpu=..., show_log=...) and call ocr.ocr(img, cls=...)
        # - v3.x pipelines API: PaddleOCR(use_textline_orientation=..., device="cpu"/"gpu") and call ocr.predict(img)
        #
        # We'll detect which one is available by looking at __init__ signature.
        import inspect

        sig = inspect.signature(PaddleOCR.__init__)
        params = set(sig.parameters.keys())

        is_pipelines_api = "use_textline_orientation" in params
        is_classic_api = "use_angle_cls" in params or "use_gpu" in params

        if is_pipelines_api and not is_classic_api:
            # v3.x pipelines API
            device = "gpu" if use_gpu else "cpu"
            # show_log is not supported here (and will crash with Unknown argument)
            self.ocr = PaddleOCR(
                lang=lang,
                # IMPORTANT: disable document preprocessor transforms for stable coordinates
                # relative to the original screenshot. Otherwise PaddleOCR may rotate/unwarp/crop
                # and boxes won't match overlay coordinates.
                use_doc_orientation_classify=False,
                use_doc_unwarping=False,
                use_textline_orientation=use_angle_cls,
                device=device,
            )
            self._call_mode = "predict"
        else:
            # v2.x classic API (fallback)
            self.ocr = PaddleOCR(
                use_angle_cls=use_angle_cls,
                lang=lang,
                use_gpu=use_gpu,
                show_log=show_log,
            )
            self._call_mode = "ocr"

        self.use_angle_cls = use_angle_cls
        self.debug = debug
        # Root/.tmp (hidden-ish) for debug artifacts.
        self._debug_dir = Path(__file__).resolve().parents[2] / ".tmp"

    @staticmethod
    def _iter_lines(result: Any) -> Iterable[Any]:
        """
        Normalize PaddleOCR output to an iterable of "line" items:
        - Typical: result == [ [ [box, (text, score)], ... ] ]
        - Sometimes: result == [ [box, (text, score)], ... ]
        """
        if result is None:
            return []
        # Most common: list with one page/image
        if isinstance(result, list) and result and isinstance(result[0], list):
            # result[0] may be lines, or may itself be a line item.
            # Heuristic: a line item usually has len==2 and first item is a list of 4 points.
            first = result[0]
            if (
                isinstance(first, list)
                and len(first) == 2
                and isinstance(first[0], list)
                and len(first[0]) == 4
            ):
                return result  # already lines
            return result[0]  # unwrap page
        return []

    def recognize(self, screenshot: Screenshot) -> OCRResult:
        if screenshot.image is None:
            return OCRResult(elements=[], full_text="")

        # Run OCR using the detected API flavor.
        if getattr(self, "_call_mode", "ocr") == "predict" and hasattr(self.ocr, "predict"):
            # Pipelines API. Expected to return objects/dicts that can be exported to json.
            result = self.ocr.predict(screenshot.image)
            self._maybe_save_debug_artifacts(result)
            lines = self._extract_lines_from_pipelines(result)
        else:
            # Classic API
            result = self.ocr.ocr(screenshot.image, cls=self.use_angle_cls)
            lines = self._iter_lines(result)

        elements: list[TextElement] = []
        texts_for_full: list[str] = []
        base_x = screenshot.window_rect.x
        base_y = screenshot.window_rect.y

        for line in lines:
            # Expected: [box, (text, score)]
            try:
                box = line[0]
                text = line[1][0]
                conf = float(line[1][1])
            except Exception:  # noqa: BLE001
                continue

            try:
                xs = [pt[0] for pt in box]
                ys = [pt[1] for pt in box]
                x_min, y_min = int(min(xs)), int(min(ys))
                x_max, y_max = int(max(xs)), int(max(ys))
            except Exception:  # noqa: BLE001
                continue

            rect = Rect(
                x=base_x + x_min,
                y=base_y + y_min,
                width=max(1, x_max - x_min),
                height=max(1, y_max - y_min),
            )
            elements.append(
                TextElement(
                    text=str(text),
                    bbox=rect,
                    confidence=conf,
                    level="line",
                    language=None,
                )
            )
            texts_for_full.append(str(text))

        full_text = "\n".join(texts_for_full)
        return OCRResult(elements=elements, full_text=full_text)

    def _maybe_save_debug_artifacts(self, result: Any) -> None:
        """Save PaddleOCR intermediate outputs (image + json) into .tmp when log_level=debug."""
        if not getattr(self, "debug", False):
            return

        try:
            self._debug_dir.mkdir(parents=True, exist_ok=True)
        except Exception:  # noqa: BLE001
            return

        ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
        img_path = self._debug_dir / f"paddleocr_{ts}.png"
        json_path = self._debug_dir / f"paddleocr_{ts}.json"

        def _save_one(obj: Any) -> None:
            try:
                if hasattr(obj, "save_to_img"):
                    obj.save_to_img(str(img_path))
                if hasattr(obj, "save_to_json"):
                    obj.save_to_json(str(json_path))
            except Exception:  # noqa: BLE001
                # Debug artifacts must never crash the pipeline.
                pass

        # Some versions return a list of per-image results; others may return a single object.
        if hasattr(result, "save_to_img") or hasattr(result, "save_to_json"):
            _save_one(result)
            return
        if isinstance(result, list) and result:
            # Save only first item to avoid spamming many files.
            _save_one(result[0])

    @staticmethod
    def _extract_pipelines_payload(item: Any) -> dict | None:
        """
        Try to obtain a dict payload from PaddleOCR v3 pipelines result item.
        Supported forms:
        - dict with keys like { "res": { ... } } or directly { ... }
        - object with attribute .res or .json
        - object with method to_json()/to_dict()
        """
        if item is None:
            return None
        if isinstance(item, dict):
            return item.get("res", item)

        if hasattr(item, "res"):
            try:
                res = getattr(item, "res")
                if isinstance(res, dict):
                    return res.get("res", res)
            except Exception:  # noqa: BLE001
                pass

        if hasattr(item, "json"):
            try:
                js = getattr(item, "json")
                if isinstance(js, dict):
                    return js.get("res", js)
            except Exception:  # noqa: BLE001
                pass

        if hasattr(item, "to_dict"):
            try:
                d = item.to_dict()
                if isinstance(d, dict):
                    return d.get("res", d)
            except Exception:  # noqa: BLE001
                pass

        if hasattr(item, "to_json"):
            try:
                import json

                s = item.to_json()
                if isinstance(s, str):
                    d = json.loads(s)
                    if isinstance(d, dict):
                        return d.get("res", d)
            except Exception:  # noqa: BLE001
                pass

        return None

    def _extract_lines_from_pipelines(self, result: Any) -> Iterable[Any]:
        """
        Convert PaddleOCR v3 pipelines output into "classic-like" line items:
        [ [box, (text, score)], ... ]

        We use rec_polys + rec_texts + rec_scores (matches tmp/result_0.json).
        """
        if not result:
            return []
        # Usually: list of per-image results
        item0 = result[0] if isinstance(result, list) else result
        payload = self._extract_pipelines_payload(item0)
        if not payload:
            return []

        polys = payload.get("rec_polys") or payload.get("dt_polys") or []
        texts = payload.get("rec_texts") or []
        scores = payload.get("rec_scores") or []

        n = min(len(polys), len(texts), len(scores))
        lines = []
        for i in range(n):
            box = polys[i]
            text = texts[i]
            score = scores[i]
            lines.append([box, (text, score)])
        return lines


