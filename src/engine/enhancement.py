"""Implementasi 4 metode Image Enhancement untuk modul image-engine."""

from __future__ import annotations

from functools import lru_cache
from typing import Any

import cv2
import numpy as np

from src.engine.base import BaseProcessor, ParamSpec, ensure_uint8_bgr


@lru_cache(maxsize=64)
def _build_gamma_lut(gamma_key: float) -> np.ndarray:
    """Membangun Look-Up Table 256 elemen untuk transformasi gamma."""
    indices = np.arange(256, dtype=np.float32) / 255.0
    table = np.clip(np.round((indices**gamma_key) * 255.0), 0, 255).astype(np.uint8)
    return table


class BrightnessContrastProcessor:
    """Mengatur kecerahan dan kontras secara linear atau min-max contrast stretching."""

    method_id = "brightness_contrast"
    display_name = "Brightness & Contrast"
    category = "Enhancement"
    params_schema: tuple[ParamSpec, ...] = (
        ParamSpec(
            key="mode",
            label="Mode",
            kind="choice",
            default="linear",
            choices=("linear", "contrast_stretch"),
        ),
        ParamSpec(
            key="brightness",
            label="Brightness",
            kind="int",
            default=0,
            min_val=-100,
            max_val=100,
            step=1,
        ),
        ParamSpec(
            key="contrast",
            label="Contrast",
            kind="float",
            default=1.0,
            min_val=0.2,
            max_val=3.0,
            step=0.05,
        ),
    )

    def apply(
        self, frame_bgr: np.ndarray, params: dict[str, Any]
    ) -> tuple[np.ndarray, dict[str, Any]]:
        """Menerapkan pengaturan brightness/contrast tanpa memutasi frame input."""
        src = ensure_uint8_bgr(frame_bgr)
        mode = str(params.get("mode", "linear"))

        if mode == "linear":
            brightness = int(params.get("brightness", 0))
            contrast = float(params.get("contrast", 1.0))
            adjusted = np.clip(
                src.astype(np.float32) * contrast + float(brightness), 0.0, 255.0
            ).astype(np.uint8)
            return adjusted, {
                "mode": "linear",
                "brightness": brightness,
                "contrast": contrast,
            }

        if mode == "contrast_stretch":
            ycrcb = cv2.cvtColor(src, cv2.COLOR_BGR2YCrCb)
            y_chan, cr_chan, cb_chan = cv2.split(ycrcb)
            r_min = int(y_chan.min())
            r_max = int(y_chan.max())

            if r_max <= r_min:
                return src.copy(), {
                    "mode": "contrast_stretch",
                    "r_min": r_min,
                    "r_max": r_max,
                }

            scale = 255.0 / float(r_max - r_min)
            y_stretched = np.clip(
                (y_chan.astype(np.float32) - float(r_min)) * scale, 0.0, 255.0
            ).astype(np.uint8)
            merged = cv2.merge((y_stretched, cr_chan, cb_chan))
            result = cv2.cvtColor(merged, cv2.COLOR_YCrCb2BGR)
            return result, {
                "mode": "contrast_stretch",
                "r_min": r_min,
                "r_max": r_max,
            }

        raise ValueError(f"Mode brightness_contrast tidak didukung: '{mode}'.")


class NegativeProcessor:
    """Membalik intensitas citra (s = 255 - r) dengan opsi blend dan grayscale."""

    method_id = "negative"
    display_name = "Citra Negatif"
    category = "Enhancement"
    params_schema: tuple[ParamSpec, ...] = (
        ParamSpec(
            key="blend",
            label="Blend",
            kind="float",
            default=1.0,
            min_val=0.0,
            max_val=1.0,
            step=0.05,
        ),
        ParamSpec(
            key="grayscale_first",
            label="Grayscale Dahulu",
            kind="bool",
            default=False,
        ),
    )

    def apply(
        self, frame_bgr: np.ndarray, params: dict[str, Any]
    ) -> tuple[np.ndarray, dict[str, Any]]:
        """Menerapkan inversi citra dengan interpolasi blend [0.0, 1.0]."""
        src = ensure_uint8_bgr(frame_bgr)
        blend = float(np.clip(float(params.get("blend", 1.0)), 0.0, 1.0))
        grayscale_first = bool(params.get("grayscale_first", False))

        if grayscale_first:
            gray = cv2.cvtColor(src, cv2.COLOR_BGR2GRAY)
            base = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
        else:
            base = src

        inverted = (255 - base).astype(np.uint8)
        if blend >= 1.0:
            result = inverted
        elif blend <= 0.0:
            result = base.copy()
        else:
            result = cv2.addWeighted(inverted, blend, base, 1.0 - blend, 0.0)

        return result, {"blend": blend, "grayscale_first": grayscale_first}


class GammaProcessor:
    """Menerapkan transformasi Power-Law (Gamma) berbasis LUT 256 elemen."""

    method_id = "gamma"
    display_name = "Transformasi Gamma"
    category = "Enhancement"
    params_schema: tuple[ParamSpec, ...] = (
        ParamSpec(
            key="gamma",
            label="Gamma",
            kind="float",
            default=1.0,
            min_val=0.1,
            max_val=3.5,
            step=0.05,
        ),
    )

    def apply(
        self, frame_bgr: np.ndarray, params: dict[str, Any]
    ) -> tuple[np.ndarray, dict[str, Any]]:
        """Menerapkan transformasi gamma menggunakan cv2.LUT agar cepat di video."""
        src = ensure_uint8_bgr(frame_bgr)
        gamma_val = max(0.01, float(params.get("gamma", 1.0)))
        lut = _build_gamma_lut(round(gamma_val, 4))
        result = cv2.LUT(src, lut)
        return result, {"gamma": gamma_val}


class HistEqualizationProcessor:
    """Meningkatkan kontras dengan Histogram Equalization standar atau CLAHE pada channel Y."""

    method_id = "hist_equalization"
    display_name = "Histogram Equalization"
    category = "Enhancement"
    params_schema: tuple[ParamSpec, ...] = (
        ParamSpec(
            key="mode",
            label="Mode",
            kind="choice",
            default="standard",
            choices=("standard", "clahe"),
        ),
        ParamSpec(
            key="clip_limit",
            label="Clip Limit",
            kind="float",
            default=2.0,
            min_val=1.0,
            max_val=8.0,
            step=0.5,
        ),
        ParamSpec(
            key="tile_size",
            label="Tile Size",
            kind="int",
            default=8,
            min_val=4,
            max_val=16,
            step=2,
        ),
    )

    def apply(
        self, frame_bgr: np.ndarray, params: dict[str, Any]
    ) -> tuple[np.ndarray, dict[str, Any]]:
        """Menyetarakan histogram pada luminansi YCrCb agar hue warna tetap terjaga."""
        src = ensure_uint8_bgr(frame_bgr)
        mode = str(params.get("mode", "standard"))

        ycrcb = cv2.cvtColor(src, cv2.COLOR_BGR2YCrCb)
        y_chan, cr_chan, cb_chan = cv2.split(ycrcb)

        if mode == "standard":
            y_eq = cv2.equalizeHist(y_chan)
            metadata: dict[str, Any] = {"mode": "standard"}
        elif mode == "clahe":
            clip_limit = max(0.1, float(params.get("clip_limit", 2.0)))
            tile_size = max(2, int(params.get("tile_size", 8)))
            clahe = cv2.createCLAHE(
                clipLimit=clip_limit, tileGridSize=(tile_size, tile_size)
            )
            y_eq = clahe.apply(y_chan)
            metadata = {
                "mode": "clahe",
                "clip_limit": clip_limit,
                "tile_size": tile_size,
            }
        else:
            raise ValueError(f"Mode hist_equalization tidak didukung: '{mode}'.")

        merged = cv2.merge((y_eq, cr_chan, cb_chan))
        result = cv2.cvtColor(merged, cv2.COLOR_YCrCb2BGR)
        return result, metadata


PROCESSORS: tuple[BaseProcessor, ...] = (
    BrightnessContrastProcessor(),
    NegativeProcessor(),
    GammaProcessor(),
    HistEqualizationProcessor(),
)
