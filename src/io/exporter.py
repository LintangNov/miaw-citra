"""Ekspor foto dan render video resolusi penuh untuk modul media-io."""

from __future__ import annotations

import math
from pathlib import Path
import threading
from typing import Callable

import cv2
import numpy as np

from src.io.sources import (
    SUPPORTED_PHOTO_EXTENSIONS,
    MediaError,
    normalize_bgr_uint8,
)

_DEFAULT_EXPORT_FPS = 30.0


def _sanitize_export_fps(raw_fps: float) -> float:
    """Memastikan FPS ekspor video bernilai valid dan positif."""
    if raw_fps is None or not math.isfinite(raw_fps) or raw_fps <= 0.0:
        return _DEFAULT_EXPORT_FPS
    return float(raw_fps)


def export_image(path: str | Path, frame_bgr: np.ndarray) -> None:
    """Menyimpan frame BGR uint8 ke file gambar secara aman untuk path spasi/Unicode."""
    out_path = Path(path)
    ext = out_path.suffix.lower()
    if ext not in SUPPORTED_PHOTO_EXTENSIONS:
        supported = ", ".join(SUPPORTED_PHOTO_EXTENSIONS)
        raise MediaError(
            f"Format ekspor gambar '{ext or 'tanpa ekstensi'}' tidak didukung. Gunakan: {supported}."
        )

    normalized = normalize_bgr_uint8(frame_bgr)
    ok, encoded = cv2.imencode(ext, normalized)
    if not ok or encoded is None or encoded.size == 0:
        raise MediaError(f"Gagal mengkodekan gambar ke format '{ext}'.")

    try:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(encoded.tobytes())
    except OSError as exc:
        raise MediaError(f"Gagal menyimpan file gambar '{out_path}': {exc}") from exc


def _prepare_output_frame(
    raw_output: np.ndarray,
    target_width: int,
    target_height: int,
) -> np.ndarray:
    """Memastikan frame hasil proses berformat BGR uint8 dan berdimensi sama dengan sumber."""
    normalized = normalize_bgr_uint8(raw_output)
    out_h, out_w = normalized.shape[:2]
    if out_w != target_width or out_h != target_height:
        return cv2.resize(
            normalized,
            (target_width, target_height),
            interpolation=cv2.INTER_AREA,
        )
    return normalized


def export_video(
    input_path: str | Path,
    output_path: str | Path,
    process_fn: Callable[[np.ndarray], np.ndarray],
    on_progress: Callable[[int, int], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> bool:
    """Merender seluruh frame video sumber beresolusi asli dengan process_fn ke file .mp4."""
    in_path = Path(input_path)
    out_path = Path(output_path)

    if not in_path.is_file():
        raise MediaError(f"File video sumber tidak ditemukan: {in_path}")

    if not callable(process_fn):
        raise MediaError("Parameter process_fn harus berupa fungsi pemrosesan frame.")

    cap = cv2.VideoCapture(str(in_path))
    if cap is None or not cap.isOpened():
        if cap is not None:
            cap.release()
        raise MediaError(f"Gagal membuka video sumber untuk ekspor: {in_path}")

    writer: cv2.VideoWriter | None = None
    try:
        ret, first_frame = cap.read()
        if not ret or first_frame is None or first_frame.size == 0:
            raise MediaError(
                f"Video sumber tidak memiliki frame yang dapat diekspor: {in_path}"
            )

        normalized_first = normalize_bgr_uint8(first_frame)
        height, width = normalized_first.shape[:2]
        fps = _sanitize_export_fps(float(cap.get(cv2.CAP_PROP_FPS)))
        raw_total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        total_frames = max(1, raw_total)

        try:
            out_path.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise MediaError(f"Gagal membuat direktori tujuan '{out_path.parent}': {exc}") from exc

        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(str(out_path), fourcc, fps, (width, height))
        if writer is None or not writer.isOpened():
            raise MediaError(f"Gagal membuat file video output: {out_path}")

        processed_count = 0
        current_frame: np.ndarray | None = normalized_first

        while current_frame is not None:
            if cancel_event is not None and cancel_event.is_set():
                return False

            processed = process_fn(current_frame)
            prepared = _prepare_output_frame(processed, width, height)
            writer.write(prepared)

            processed_count += 1
            if on_progress is not None:
                on_progress(processed_count, max(total_frames, processed_count))

            if cancel_event is not None and cancel_event.is_set():
                return False

            ret, next_raw = cap.read()
            if not ret or next_raw is None or next_raw.size == 0:
                current_frame = None
            else:
                current_frame = normalize_bgr_uint8(next_raw)

        return True
    finally:
        if writer is not None:
            writer.release()
        cap.release()
