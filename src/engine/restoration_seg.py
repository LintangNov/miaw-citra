"""Metode restorasi, konvolusi, dan segmentasi sesuai kontrak image-engine."""

from __future__ import annotations

from numbers import Integral, Real
from typing import Any

import cv2
import numpy as np

from src.engine.base import BaseProcessor, ParamSpec, ensure_uint8_bgr


def _frame(frame: np.ndarray) -> np.ndarray:
    if isinstance(frame, np.ndarray):
        if frame.dtype.kind not in "buif":
            raise ValueError("Frame harus berisi angka real.")
        if frame.dtype.kind == "f" and not np.isfinite(frame).all():
            raise ValueError("Frame mengandung angka non-finite.")
    return ensure_uint8_bgr(frame)


def _params(schema: tuple[ParamSpec, ...], supplied: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(supplied, dict):
        raise ValueError("Parameter harus berupa dictionary.")
    if set(supplied) - {spec.key for spec in schema}:
        raise ValueError("Nama parameter tidak dikenal.")
    result: dict[str, Any] = {}
    for spec in schema:
        value = supplied.get(spec.key, spec.default)
        valid = True
        if spec.kind == "choice":
            valid = isinstance(value, str) and value in spec.choices
        elif spec.kind == "bool":
            valid = isinstance(value, (bool, np.bool_))
            if valid:
                value = bool(value)
        else:
            expected = Integral if spec.kind == "int" else Real
            valid = isinstance(value, expected) and not isinstance(value, (bool, np.bool_))
            if valid:
                valid = ((spec.min_val is None or value >= spec.min_val) and
                         (spec.max_val is None or value <= spec.max_val) and
                         np.isfinite(value))
            if valid and spec.kind == "int":
                value = int(value)
                if spec.step and spec.min_val is not None:
                    valid = (value - spec.min_val) % spec.step == 0
            elif valid:
                value = float(value)
        if not valid:
            raise ValueError(f"Nilai parameter '{spec.key}' tidak valid.")
        result[spec.key] = value
    return result


def _add_noise(frame: np.ndarray, mode: str, amount: float) -> np.ndarray:
    if mode == "none" or amount == 0:
        return frame
    rng = np.random.default_rng()
    if mode == "gaussian":
        noisy = frame.astype(np.float32) + rng.normal(0, 255 * amount, frame.shape)
        return np.clip(noisy, 0, 255).astype(np.uint8)
    noisy = frame.copy()
    count = round(amount * frame.shape[0] * frame.shape[1])
    indices = rng.choice(frame.shape[0] * frame.shape[1], count, replace=False)
    flat = noisy.reshape(-1, 3)
    flat[indices[:count // 2]] = 0
    flat[indices[count // 2:]] = 255
    return noisy


class NoiseFilterProcessor:
    """Tambahkan noise demo opsional, kemudian bersihkan dengan filter spasial."""

    method_id = "noise_filter"
    display_name = "Filter Derau"
    category = "Restoration"
    params_schema = (
        ParamSpec("add_noise", "Simulasi derau", "choice", "none",
                  choices=("none", "salt_pepper", "gaussian")),
        ParamSpec("noise_amount", "Jumlah derau", "float", 0.03, 0.0, 0.2, 0.01),
        ParamSpec("filter_type", "Jenis filter", "choice", "median",
                  choices=("median", "gaussian", "mean")),
        ParamSpec("kernel_size", "Ukuran kernel", "int", 5, 3, 15, 2),
    )

    def apply(self, frame_bgr: np.ndarray, params: dict[str, Any]) -> tuple[np.ndarray, dict[str, Any]]:
        """Filter frame tanpa memodifikasi array sumber atau parameter pemanggil."""
        frame = _frame(frame_bgr)
        p = _params(self.params_schema, params)
        source = _add_noise(frame, p["add_noise"], p["noise_amount"])
        size = p["kernel_size"]
        if p["filter_type"] == "median":
            output = cv2.medianBlur(source, size)
        elif p["filter_type"] == "gaussian":
            output = cv2.GaussianBlur(source, (size, size), 0)
        else:
            output = cv2.blur(source, (size, size))
        return output, {}


class SharpeningProcessor:
    """Penajaman dengan unsharp mask atau konvolusi kernel Laplacian."""

    method_id = "sharpening"
    display_name = "Penajaman Citra"
    category = "Convolution"
    params_schema = (
        ParamSpec("mode", "Mode penajaman", "choice", "unsharp_mask",
                  choices=("unsharp_mask", "laplacian")),
        ParamSpec("strength", "Kekuatan", "float", 1.0, 0.0, 3.0, 0.1),
        ParamSpec("radius", "Ukuran kernel", "int", 3, 3, 11, 2),
    )

    def apply(self, frame_bgr: np.ndarray, params: dict[str, Any]) -> tuple[np.ndarray, dict[str, Any]]:
        """Hitung penajaman dalam float agar selisih negatif tidak wrap-around."""
        frame = _frame(frame_bgr)
        p = _params(self.params_schema, params)
        if p["strength"] == 0:
            return frame.copy(), {}
        source = frame.astype(np.float32)
        if p["mode"] == "unsharp_mask":
            blurred = cv2.GaussianBlur(source, (p["radius"], p["radius"]), 0)
            detail = source - blurred
        else:
            kernel = np.array([[0, -1, 0], [-1, 5, -1], [0, -1, 0]], dtype=np.float32)
            detail = cv2.filter2D(source, cv2.CV_32F, kernel) - source
        return np.clip(source + p["strength"] * detail, 0, 255).astype(np.uint8), {}


class EdgeDetectionProcessor:
    """Deteksi tepi grayscale yang dikembalikan sebagai tiga channel BGR."""

    method_id = "edge_detection"
    display_name = "Deteksi Tepi"
    category = "Segmentation"
    params_schema = (
        ParamSpec("operator", "Operator", "choice", "canny", choices=("canny", "sobel", "prewitt")),
        ParamSpec("low_thresh", "Ambang bawah", "int", 50, 10, 200, 5),
        ParamSpec("high_thresh", "Ambang atas", "int", 150, 50, 300, 5),
        ParamSpec("ksize", "Ukuran kernel Sobel", "int", 3, 3, 7, 2),
    )

    def apply(self, frame_bgr: np.ndarray, params: dict[str, Any]) -> tuple[np.ndarray, dict[str, Any]]:
        """Deteksi batas citra dengan Canny atau magnitudo gradien ternormalisasi."""
        frame = _frame(frame_bgr)
        p = _params(self.params_schema, params)
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        if p["operator"] == "canny":
            if p["low_thresh"] > p["high_thresh"]:
                raise ValueError("Ambang bawah Canny harus <= ambang atas.")
            edges = cv2.Canny(gray, p["low_thresh"], p["high_thresh"])
        else:
            if p["operator"] == "sobel":
                dx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=p["ksize"])
                dy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=p["ksize"])
            else:
                kernel = np.array([[-1, 0, 1]] * 3, dtype=np.float32)
                dx = cv2.filter2D(gray, cv2.CV_32F, kernel)
                dy = cv2.filter2D(gray, cv2.CV_32F, kernel.T)
            magnitude = cv2.magnitude(dx, dy)
            edges = cv2.normalize(magnitude, None, 0, 255, cv2.NORM_MINMAX, cv2.CV_8U)
        return cv2.cvtColor(edges, cv2.COLOR_GRAY2BGR), {}


class ThresholdingProcessor:
    """Segmentasi biner dengan ambang manual, Otsu, atau Adaptive Gaussian."""

    method_id = "thresholding"
    display_name = "Pengambangan"
    category = "Segmentation"
    params_schema = (
        ParamSpec("mode", "Mode ambang", "choice", "otsu",
                  choices=("otsu", "manual", "adaptive_gaussian")),
        ParamSpec("threshold", "Ambang", "int", 127, 0, 255, 1),
        ParamSpec("invert", "Balik hasil", "bool", False),
    )

    def apply(self, frame_bgr: np.ndarray, params: dict[str, Any]) -> tuple[np.ndarray, dict[str, Any]]:
        """Kembalikan citra biner BGR dan ambang Otsu hanya untuk mode Otsu."""
        frame = _frame(frame_bgr)
        p = _params(self.params_schema, params)
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        flag = cv2.THRESH_BINARY_INV if p["invert"] else cv2.THRESH_BINARY
        metadata: dict[str, Any] = {}
        if p["mode"] == "adaptive_gaussian":
            shortest = min(gray.shape)
            block_size = max(3, min(11, shortest if shortest % 2 else shortest - 1))
            binary = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                           flag, block_size, 2)
        else:
            if p["mode"] == "otsu":
                threshold, binary = cv2.threshold(gray, 0, 255, flag | cv2.THRESH_OTSU)
                metadata["otsu_threshold"] = int(threshold)
            else:
                _, binary = cv2.threshold(gray, p["threshold"], 255, flag)
        return cv2.cvtColor(binary, cv2.COLOR_GRAY2BGR), metadata


def get_processors() -> tuple[BaseProcessor, ...]:
    """Sediakan empat processor untuk discovery METHOD_REGISTRY."""
    return (NoiseFilterProcessor(), SharpeningProcessor(), EdgeDetectionProcessor(), ThresholdingProcessor())
