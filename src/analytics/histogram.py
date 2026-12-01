"""Histogram intensitas dan renderer RGB untuk preview Before/After."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import lru_cache
from numbers import Integral
from typing import Literal

import cv2
import numpy as np

HistogramMode = Literal["grayscale", "rgb"]
ThemeName = Literal["light", "dark"]

HISTOGRAM_PALETTE: dict[ThemeName, dict[str, str]] = {
    "light": {
        "background": "#f1f9fe", "axis": "#11557b", "text": "#134767",
        "luma": "#081c2a", "red": "#b91c1c", "green": "#15803d",
        "blue": "#1d4ed8", "signal": "#b45309",
    },
    "dark": {
        "background": "#081c2a", "axis": "#87cef2", "text": "#bfe4f8",
        "luma": "#f1f9fe", "red": "#f87171", "green": "#4ade80",
        "blue": "#60a5fa", "signal": "#f59e0b",
    },
}

_INTENSITIES = np.arange(256, dtype=np.float64)
# Konstruktor belum menjalankan thread; worker dibuat saat submit pertama dan
# ditutup oleh shutdown interpreter. Pool yang sama melayani semua pemanggil.
_HISTOGRAM_WORKERS = ThreadPoolExecutor(max_workers=3, thread_name_prefix="histogram")
_PARALLEL_MIN_PIXELS = 65_536


@dataclass(frozen=True)
class HistogramStats:
    """Statistik intensitas grayscale dari seluruh piksel input."""

    mean: float
    std: float
    min_val: int
    max_val: int
    pixel_count: int
    otsu_threshold: int | None = None


@dataclass(frozen=True)
class HistogramData:
    """Empat histogram 256 bin berupa count mentah float32."""

    luma_bins: np.ndarray
    r_bins: np.ndarray
    g_bins: np.ndarray
    b_bins: np.ndarray
    stats: HistogramStats


def _validate_threshold(value: int | None) -> None:
    if value is not None and (
        isinstance(value, (bool, np.bool_))
        or not isinstance(value, Integral)
        or not 0 <= value <= 255
    ):
        raise ValueError("Ambang Otsu harus integer 0..255 atau None.")


def _normalize_frame(frame: np.ndarray) -> np.ndarray:
    # Validasi lokal menjaga analytics independen dari engine dan UI.
    if not isinstance(frame, np.ndarray) or frame.size == 0:
        raise ValueError("Frame input kosong atau bukan numpy.ndarray.")
    if not (frame.ndim == 2 or (frame.ndim == 3 and frame.shape[2] == 3)):
        raise ValueError("Frame harus berbentuk (H, W) atau (H, W, 3).")
    if frame.dtype.kind not in "buif":
        raise ValueError("Frame harus berisi angka real.")
    if frame.dtype.kind == "f" and not np.isfinite(frame).all():
        raise ValueError("Frame mengandung angka non-finite.")
    if frame.dtype != np.uint8:
        return np.clip(frame, 0, 255).astype(np.uint8)
    return frame


def compute_histogram(
    frame_bgr: np.ndarray, otsu_threshold: int | None = None,
) -> HistogramData:
    """Hitung histogram dan statistik tanpa mengubah atau mengecilkan input."""
    _validate_threshold(otsu_threshold)
    frame = _normalize_frame(frame_bgr)
    # Histogram tidak bergantung pada posisi piksel. Satu baris menghindari
    # overhead pembagian baris antar worker OpenCV pada preview kecil.
    # reshape memakai view jika contiguous; seluruh piksel tetap dihitung.
    frame = frame.reshape(1, -1) if frame.ndim == 2 else frame.reshape(1, -1, 3)
    pixel_count = frame.shape[1]
    if frame.ndim == 2:
        luma = _channel_histogram(frame, 0)
        blue, green, red = luma.copy(), luma.copy(), luma.copy()
    elif pixel_count >= _PARALLEL_MIN_PIXELS:
        # Channel warna berjalan di worker, sementara pemanggil menghitung luma.
        color_jobs = [_HISTOGRAM_WORKERS.submit(_channel_histogram, frame, channel)
                      for channel in range(3)]
        luma = _luma_histogram(frame)
        blue, green, red = (job.result() for job in color_jobs)
    else:
        luma = _luma_histogram(frame)
        blue, green, red = (_channel_histogram(frame, channel) for channel in range(3))
    # Statistik dari count menghindari pemindaian citra tambahan.
    mean = float(np.dot(luma, _INTENSITIES) / pixel_count)
    variance = float(np.dot(luma, (_INTENSITIES - mean) ** 2) / pixel_count)
    occupied = np.flatnonzero(luma)
    stats = HistogramStats(
        mean=mean, std=float(np.sqrt(variance)),
        min_val=int(occupied[0]), max_val=int(occupied[-1]), pixel_count=pixel_count,
        otsu_threshold=None if otsu_threshold is None else int(otsu_threshold),
    )
    return HistogramData(luma, red, green, blue, stats)


def _channel_histogram(frame: np.ndarray, channel: int) -> np.ndarray:
    return cv2.calcHist([frame], [channel], None, [256], [0, 256]).ravel()


def _luma_histogram(frame: np.ndarray) -> np.ndarray:
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    return _channel_histogram(gray, 0)


def _rgb(hex_color: str) -> tuple[int, int, int]:
    # OpenCV drawing menulis tuple apa adanya pada array tujuan RGB ini.
    return tuple(int(hex_color[i:i + 2], 16) for i in (1, 3, 5))


def _canvas(
    width: int, height: int, theme: ThemeName,
) -> tuple[np.ndarray, dict[str, tuple[int, int, int]], tuple[int, int, int, int]]:
    for name, value in (("Lebar", width), ("Tinggi", height)):
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, Integral) or value <= 0:
            raise ValueError(f"{name} kanvas harus integer positif.")
    if not isinstance(theme, str) or theme not in HISTOGRAM_PALETTE:
        raise ValueError("Tema histogram harus light atau dark.")
    palette = tuple(HISTOGRAM_PALETTE[theme].items())
    canvas, colors, bounds = _base_canvas(max(160, int(width)), max(100, int(height)), palette)
    return canvas.copy(), colors, bounds


@lru_cache(maxsize=8)
def _base_canvas(
    width: int, height: int, palette: tuple[tuple[str, str], ...],
) -> tuple[np.ndarray, dict[str, tuple[int, int, int]], tuple[int, int, int, int]]:
    # Cache terbatas untuk sumbu statis; setiap pemanggil menggambar pada salinan.
    colors = {key: _rgb(value) for key, value in palette}
    canvas = np.empty((height, width, 3), dtype=np.uint8)
    canvas[:] = colors["background"]
    left, top, right, bottom = 18, 25, canvas.shape[1] - 19, canvas.shape[0] - 24
    grid = tuple(round(bg * 0.8 + axis * 0.2) for bg, axis in
                 zip(colors["background"], colors["axis"]))
    for fraction in (0.25, 0.5, 0.75):
        y = round(bottom - fraction * (bottom - top))
        cv2.line(canvas, (left, y), (right, y), grid, 1)
    cv2.line(canvas, (left, top), (left, bottom), colors["axis"], 1)
    cv2.line(canvas, (left, bottom), (right, bottom), colors["axis"], 1)
    for value in (0, 128, 255):
        x = round(left + value / 255 * (right - left))
        label = str(value)
        (text_width, _), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.35, 1)
        cv2.putText(canvas, label, (x - text_width // 2, bottom + 16),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.35, colors["text"], 1, cv2.LINE_AA)
    return canvas, colors, (left, top, right, bottom)


def _fit(canvas: np.ndarray, width: int, height: int) -> np.ndarray:
    if canvas.shape[:2] == (height, width):
        return canvas
    return cv2.resize(canvas, (int(width), int(height)), interpolation=cv2.INTER_AREA)


@lru_cache(maxsize=16)
def _plot_x(left: int, right: int) -> np.ndarray:
    """Koordinat 256 bin hanya bergantung pada lebar bidang plot."""
    positions = np.rint(np.linspace(left, right, 256)).astype(np.int32)
    positions.flags.writeable = False
    return positions


@lru_cache(maxsize=32)
def _marker_geometry(
    bounds: tuple[int, int, int, int], threshold: int,
) -> tuple[list[np.ndarray], str, tuple[int, int]]:
    """Siapkan garis putus-putus dan posisi label tanpa menyimpan data citra."""
    left, top, right, bottom = bounds
    marker_x = round(left + threshold / 255 * (right - left))
    segments = [np.array([(marker_x, y), (marker_x, min(y + 4, bottom))], dtype=np.int32)
                for y in range(top, bottom + 1, 8)]
    for segment in segments:
        segment.flags.writeable = False
    label = f"T={threshold}"
    (text_width, _), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.4, 1)
    label_x = min(max(left, marker_x - text_width // 2), right - text_width)
    return segments, label, (label_x, 16)


def render_histogram_image(
    data: HistogramData, width: int, height: int,
    mode: HistogramMode = "grayscale", theme: ThemeName = "dark",
) -> np.ndarray:
    """Render histogram menjadi RGB uint8 dengan skala tinggi bersama antar channel."""
    if mode not in ("grayscale", "rgb"):
        raise ValueError("Mode histogram harus grayscale atau rgb.")
    if not isinstance(data, HistogramData):
        raise ValueError("Data histogram harus berupa HistogramData.")
    _validate_threshold(data.stats.otsu_threshold)
    canvas, colors, (left, top, right, bottom) = _canvas(width, height, theme)
    channels = ((data.luma_bins, "luma"),) if mode == "grayscale" else (
        (data.r_bins, "red"), (data.g_bins, "green"), (data.b_bins, "blue"),
    )
    for bins, _ in channels:
        if (not isinstance(bins, np.ndarray) or bins.shape != (256,)
                or bins.dtype.kind not in "uif" or not np.isfinite(bins).all()
                or np.any(bins < 0)):
            raise ValueError("Histogram harus berisi 256 count finite nonnegatif.")
    peak = max(1.0, *(float(bins.max()) for bins, _ in channels))
    x = _plot_x(left, right)
    points = np.empty((256, 1, 2), dtype=np.int32)
    points[:, 0, 0] = x
    for bins, color in channels:
        points[:, 0, 1] = np.rint(bottom - bins / peak * (bottom - top))
        cv2.polylines(canvas, [points], False, colors[color], 1, cv2.LINE_AA)
    threshold = data.stats.otsu_threshold
    if threshold is not None:
        segments, label, label_position = _marker_geometry((left, top, right, bottom), threshold)
        cv2.polylines(canvas, segments, False, colors["signal"], 1)
        cv2.putText(canvas, label, label_position, cv2.FONT_HERSHEY_SIMPLEX,
                    0.4, colors["signal"], 1, cv2.LINE_AA)
    return _fit(canvas, width, height)


def render_empty_histogram(
    width: int, height: int, theme: ThemeName = "dark",
) -> np.ndarray:
    """Render sumbu kosong dengan petunjuk untuk memilih input citra."""
    canvas, colors, (left, top, right, bottom) = _canvas(width, height, theme)
    label = "Menunggu input citra"
    (text_width, _), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.4, 1)
    scale = min(0.4, 0.4 * (right - left) / text_width)
    (text_width, text_height), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, scale, 1)
    position = ((canvas.shape[1] - text_width) // 2, (top + bottom + text_height) // 2)
    cv2.putText(canvas, label, position, cv2.FONT_HERSHEY_SIMPLEX,
                scale, colors["text"], 1, cv2.LINE_AA)
    return _fit(canvas, width, height)
