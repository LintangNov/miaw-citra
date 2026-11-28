"""Kontrak dasar dan helper validasi untuk modul image-engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol, runtime_checkable

import cv2
import numpy as np

ParamKind = Literal["int", "float", "choice", "bool"]


@dataclass(frozen=True)
class ParamSpec:
    """Definisi metadata satu parameter metode pengolahan citra."""

    key: str
    label: str
    kind: ParamKind
    default: int | float | str | bool
    min_val: float | None = None
    max_val: float | None = None
    step: float | None = None
    choices: tuple[str, ...] = ()


@dataclass
class PipelineStep:
    """Satu langkah metode dalam pipeline pemrosesan berantai."""

    step_uid: str
    method_id: str
    params: dict[str, Any] = field(default_factory=dict)
    enabled: bool = True


@dataclass(frozen=True)
class ProcessResult:
    """Hasil eksekusi pemrosesan citra beserta metadata diagnostik."""

    frame: np.ndarray
    metadata: dict[str, float | int | str] = field(default_factory=dict)


@runtime_checkable
class BaseProcessor(Protocol):
    """Protokol antarmuka untuk seluruh processor metode pengolahan citra."""

    method_id: str
    display_name: str
    category: str
    params_schema: tuple[ParamSpec, ...]

    def apply(self, frame_bgr: np.ndarray, params: dict[str, Any]) -> tuple[np.ndarray, dict[str, Any]]:
        """Memproses frame BGR dan mengembalikan pasangan (frame_hasil, metadata)."""
        ...


def _to_uint8(array: np.ndarray) -> np.ndarray:
    """Mengonversi array numerik ke uint8 secara aman dengan clipping [0, 255]."""
    if array.dtype == np.uint8:
        return array
    return np.clip(array, 0, 255).astype(np.uint8)


def ensure_uint8_bgr(frame: np.ndarray) -> np.ndarray:
    """Memvalidasi dan menormalkan frame input menjadi array BGR uint8 3-channel."""
    if frame is None or not isinstance(frame, np.ndarray) or frame.size == 0:
        raise ValueError("Frame input kosong atau bukan numpy.ndarray yang valid.")

    if frame.ndim == 2:
        gray_u8 = _to_uint8(frame)
        return cv2.cvtColor(gray_u8, cv2.COLOR_GRAY2BGR)

    if frame.ndim == 3 and frame.shape[2] == 3:
        return _to_uint8(frame)

    raise ValueError(
        f"Bentuk frame tidak didukung: {frame.shape}. Diperlukan (H, W) atau (H, W, 3)."
    )
