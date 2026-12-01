"""Uji data, warna, marker, dan waktu rendering histogram Before/After."""

from __future__ import annotations

from dataclasses import replace
from concurrent.futures import ThreadPoolExecutor
import time

import cv2
import numpy as np
import pytest

from src.analytics.histogram import (
    HISTOGRAM_PALETTE, compute_histogram, render_empty_histogram, render_histogram_image,
)


def rgb(hex_color):
    return tuple(int(hex_color[i:i + 2], 16) for i in (1, 3, 5))


def test_counts_channels_stats_and_input_immutability(gradient_bgr_frame):
    source = gradient_bgr_frame.copy()
    data = compute_histogram(source, otsu_threshold=123)
    gray = cv2.cvtColor(source, cv2.COLOR_BGR2GRAY)
    for bins, pixels in ((data.luma_bins, gray), (data.r_bins, source[:, :, 2]),
                         (data.g_bins, source[:, :, 1]), (data.b_bins, source[:, :, 0])):
        assert bins.shape == (256,) and bins.dtype == np.float32
        assert bins.sum() == source.shape[0] * source.shape[1]
        np.testing.assert_array_equal(bins, np.bincount(pixels.ravel(), minlength=256))
    assert data.stats.mean == pytest.approx(gray.mean())
    assert data.stats.std == pytest.approx(gray.std())
    assert data.stats.min_val == gray.min() and data.stats.max_val == gray.max()
    assert data.stats.pixel_count == gray.size
    assert data.stats.otsu_threshold == 123
    np.testing.assert_array_equal(source, gradient_bgr_frame)


def test_constant_histogram(constant_bgr_frame):
    data = compute_histogram(constant_bgr_frame)
    for bins in (data.luma_bins, data.r_bins, data.g_bins, data.b_bins):
        assert bins[128] == 64 * 64
        assert np.count_nonzero(bins) == 1
    assert data.stats.mean == 128 and data.stats.std == 0
    assert data.stats.min_val == data.stats.max_val == 128
    assert data.stats.otsu_threshold is None


def test_bgr_channel_mapping():
    frame = np.empty((5, 7, 3), dtype=np.uint8)
    frame[:] = (20, 90, 200)
    data = compute_histogram(frame)
    assert data.b_bins[20] == data.g_bins[90] == data.r_bins[200] == 35
    assert data.stats.mean == 115  # round(0.114*20 + 0.587*90 + 0.299*200)


def test_grayscale_float_normalization_and_noncontiguous_input():
    frame = np.array([[-1, 120.5, 300], [255, 0, 200]], dtype=np.float64)
    snapshot = frame.copy()
    data = compute_histogram(frame)
    expected = np.bincount(np.clip(frame, 0, 255).astype(np.uint8).ravel(), minlength=256)
    for bins in (data.luma_bins, data.r_bins, data.g_bins, data.b_bins):
        np.testing.assert_array_equal(bins, expected)
    np.testing.assert_array_equal(frame, snapshot)
    flipped = compute_histogram(frame[:, ::-1])
    np.testing.assert_array_equal(flipped.luma_bins, data.luma_bins)


@pytest.mark.parametrize("frame", [None, [], np.empty((0, 4, 3)), np.zeros((3, 4, 4)),
    np.zeros(5), np.full((2, 2), np.nan), np.full((2, 2), np.inf),
    np.full((2, 2), "x"), np.zeros((2, 2), dtype=complex)])
def test_invalid_frame_is_rejected(frame):
    with pytest.raises(ValueError):
        compute_histogram(frame)


@pytest.mark.parametrize("threshold", [-1, 256, 1.5, True, "128", np.nan])
def test_invalid_threshold_is_rejected(threshold, constant_bgr_frame):
    with pytest.raises(ValueError, match="Otsu"):
        compute_histogram(constant_bgr_frame, threshold)


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("mode", ["grayscale", "rgb"])
@pytest.mark.parametrize("size", [(420, 150), (160, 100), (1, 1), (80, 40)])
def test_render_dimensions_theme_and_immutability(theme, mode, size, gradient_bgr_frame):
    width, height = size
    data = compute_histogram(gradient_bgr_frame)
    snapshots = [bins.copy() for bins in (data.luma_bins, data.r_bins, data.g_bins, data.b_bins)]
    result = render_histogram_image(data, width, height, mode, theme)
    empty = render_empty_histogram(width, height, theme)
    assert result.shape == empty.shape == (height, width, 3)
    assert result.dtype == empty.dtype == np.uint8
    if width >= 160:
        np.testing.assert_array_equal(result[0, 0], rgb(HISTOGRAM_PALETTE[theme]["background"]))
        assert not np.array_equal(result, empty)
    for bins, snapshot in zip((data.luma_bins, data.r_bins, data.g_bins, data.b_bins), snapshots):
        np.testing.assert_array_equal(bins, snapshot)


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("threshold", [0, 128, 255])
def test_marker_position_endpoints_and_rgb_order(theme, threshold, constant_bgr_frame):
    data = compute_histogram(constant_bgr_frame, threshold)
    result = render_histogram_image(data, 420, 150, theme=theme)
    marker_x = round(18 + threshold / 255 * (401 - 18))
    signal = rgb(HISTOGRAM_PALETTE[theme]["signal"])
    np.testing.assert_array_equal(result[25, marker_x], signal)
    np.testing.assert_array_equal(result[33, marker_x], signal)
    assert not np.array_equal(result[31, marker_x], signal)  # Gap in dashed marker.
    label_distance = np.max(abs(result[:20].astype(int) - signal), axis=2)
    assert label_distance.min() < 30  # Antialiasing blends glyphs with the background.


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_rgb_curve_colors_are_not_swapped(theme):
    frame = np.empty((10, 10, 3), dtype=np.uint8)
    frame[:] = (40, 120, 220)
    image = render_histogram_image(compute_histogram(frame), 420, 150, "rgb", theme)
    for value, name in ((40, "blue"), (120, "green"), (220, "red")):
        x = round(18 + value / 255 * 383)
        # Antialiasing blends curve and background; inspect pixels near each peak.
        patch = image[25:45, x - 1:x + 2].astype(int)
        color = np.array(rgb(HISTOGRAM_PALETTE[theme][name]))
        assert np.min(np.max(abs(patch - color), axis=2)) < 25


@pytest.mark.parametrize("width,height", [(0, 150), (420, -1), (3.5, 100), (True, 100)])
def test_invalid_canvas_dimensions(width, height, constant_bgr_frame):
    with pytest.raises(ValueError):
        render_empty_histogram(width, height)
    with pytest.raises(ValueError):
        render_histogram_image(compute_histogram(constant_bgr_frame), width, height)


def test_invalid_render_arguments(constant_bgr_frame):
    data = compute_histogram(constant_bgr_frame)
    with pytest.raises(ValueError, match="Mode"):
        render_histogram_image(data, 420, 150, mode="invalid")
    for theme in ("invalid", None, []):
        with pytest.raises(ValueError, match="Tema"):
            render_histogram_image(data, 420, 150, theme=theme)
        with pytest.raises(ValueError, match="Tema"):
            render_empty_histogram(420, 150, theme=theme)
    with pytest.raises(ValueError, match="HistogramData"):
        render_histogram_image(None, 420, 150)
    for bins in (np.zeros(255), np.full(256, -1), np.full(256, np.inf)):
        with pytest.raises(ValueError, match="256 count"):
            render_histogram_image(replace(data, luma_bins=bins), 420, 150)


def test_otsu_metadata_can_be_passed_from_engine(grayscale_frame):
    # Integration belongs in tests; analytics itself never imports engine.
    from src.engine.restoration_seg import ThresholdingProcessor

    frame, metadata = ThresholdingProcessor().apply(grayscale_frame, {})
    data = compute_histogram(frame, metadata["otsu_threshold"])
    assert data.stats.otsu_threshold == metadata["otsu_threshold"]
    assert data.luma_bins[0] + data.luma_bins[255] == grayscale_frame.size


@pytest.mark.parametrize("layout", ["contiguous", "flipped", "transposed"])
def test_large_frames_match_reference_and_preserve_thread_settings(layout):
    """Jalur paralel harus menghitung seluruh piksel dan urutan channel dengan tepat."""
    frame = np.random.default_rng(87).integers(0, 256, (270, 360, 3), dtype=np.uint8)
    if layout == "flipped":
        frame = frame[:, ::-1]
    elif layout == "transposed":
        frame = frame.transpose(1, 0, 2)
    original = frame.copy()
    frame.flags.writeable = False
    thread_count = cv2.getNumThreads()
    data = compute_histogram(frame, 0)
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    for bins, pixels in ((data.luma_bins, gray), (data.b_bins, frame[:, :, 0]),
                         (data.g_bins, frame[:, :, 1]), (data.r_bins, frame[:, :, 2])):
        np.testing.assert_array_equal(bins, np.bincount(pixels.ravel(), minlength=256))
    assert data.stats.mean == pytest.approx(gray.mean())
    assert data.stats.std == pytest.approx(gray.std())
    assert data.stats.pixel_count == gray.size
    assert data.stats.otsu_threshold == 0
    assert cv2.getNumThreads() == thread_count
    np.testing.assert_array_equal(frame, original)


def test_concurrent_callers_and_reused_frame_do_not_share_results():
    """Pemanggil bersamaan dan buffer video yang dipakai ulang tidak menerima cache data lama."""
    frames = [np.full((256, 320, 3), value, dtype=np.uint8) for value in (11, 73, 162, 254)]
    with ThreadPoolExecutor(max_workers=2) as callers:
        results = list(callers.map(compute_histogram, frames))
    for frame, data in zip(frames, results):
        value = int(frame[0, 0, 0])
        assert data.stats.mean == value
        assert data.luma_bins[value] == 256 * 320
        assert np.count_nonzero(data.luma_bins) == 1
    frames[0][:] = 37
    fresh = compute_histogram(frames[0])
    assert fresh.stats.mean == 37 and results[0].stats.mean == 11
    fresh.luma_bins[:] = 0
    assert results[0].luma_bins[11] == 256 * 320


def test_cached_canvas_is_independent_of_mutated_output(constant_bgr_frame):
    data = compute_histogram(constant_bgr_frame, 128)
    expected = render_histogram_image(data, 420, 150)
    output = render_histogram_image(data, 420, 150)
    output[:] = 0
    np.testing.assert_array_equal(render_histogram_image(data, 420, 150), expected)


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("mode", ["grayscale", "rgb"])
@pytest.mark.parametrize("size", [(640, 480), (720, 405), (960, 540)])
def test_histogram_pair_benchmark(size, mode, theme, record_property):
    width, height = size
    rng = np.random.default_rng(12)
    pairs = [(frame, 255 - frame) for frame in (
        rng.integers(0, 256, (height, width, 3), dtype=np.uint8) for _ in range(8)
    )]

    def render_pair(index):
        before, after = pairs[index % len(pairs)]
        render_histogram_image(compute_histogram(before), 420, 150, mode, theme)
        render_histogram_image(compute_histogram(after, 128), 420, 150, mode, theme)

    for index in range(50):
        render_pair(index)
    timings = []
    for index in range(200):
        start = time.perf_counter()
        render_pair(index)
        timings.append((time.perf_counter() - start) * 1000)
    mean_ms = float(np.mean(timings))
    p95_ms = float(np.percentile(timings, 95))
    record_property("mean_ms", mean_ms)
    record_property("p95_ms", p95_ms)
    print(f"{width}x{height} {mode} {theme}, OpenCV {cv2.getNumThreads()} threads: "
          f"mean={mean_ms:.3f} ms, p95={p95_ms:.3f} ms")
    assert mean_ms < 5, f"Before/After {size} {mode} {theme}: {mean_ms:.3f} ms >= 5 ms"
