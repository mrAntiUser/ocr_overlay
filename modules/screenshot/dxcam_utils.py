"""Вспомогательные функции для приведения кадров dxcam к BGR-контракту проекта."""

from __future__ import annotations

from typing import Any

import numpy as np


DXCAM_OUTPUT_COLOR = "BGR"


def create_dxcam_bgr(
    dxcam_module: Any, *, region: tuple[int, int, int, int], output_idx: int
):
    """Создать dxcam-камеру, возвращающую BGR-кадры, если API это поддерживает."""
    try:
        return dxcam_module.create(
            region=region,
            output_idx=output_idx,
            output_color=DXCAM_OUTPUT_COLOR,
        ), DXCAM_OUTPUT_COLOR
    except TypeError:
        # По умолчанию dxcam возвращает RGB; старые обёртки могут не знать output_color.
        return dxcam_module.create(region=region, output_idx=output_idx), "RGB"


def dxcam_frame_to_bgr(frame: Any, output_color: str) -> np.ndarray:
    """Вернуть независимый BGR ndarray из кадра dxcam."""
    image = np.asarray(frame)[..., :3]
    if output_color.upper() == "BGR":
        return image.copy()
    if output_color.upper() == "RGB":
        return image[..., ::-1].copy()
    raise ValueError(f"Неподдерживаемый цветовой формат dxcam: {output_color}")


