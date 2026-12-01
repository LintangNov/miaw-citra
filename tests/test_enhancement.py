"""Unit test untuk 4 metode Image Enhancement (T-1.1) pada src.engine.enhancement."""

from __future__ import annotations

import time

import numpy as np
import pytest

from src.engine import (
    METHOD_REGISTRY,
    BaseProcessor,
    BrightnessContrastProcessor,
    GammaProcessor,
    HistEqualizationProcessor,
    NegativeProcessor,
    PipelineEngine,
)
from src.engine.enhancement import PROCESSORS


@pytest.mark.parametrize("processor", PROCESSORS, ids=lambda p: p.method_id)
def test_enhancement_processors_contract_and_immutability(
    processor: BaseProcessor,
    gradient_bgr_frame: np.ndarray,
) -> None:
    """Setiap processor enhancement memenuhi kontrak BaseProcessor dan tidak memutasi input."""
    assert isinstance(processor, BaseProcessor)
    assert processor.category == "Enhancement"

    snapshot = gradient_bgr_frame.copy()
    default_params = {spec.key: spec.default for spec in processor.params_schema}
    output, metadata = processor.apply(gradient_bgr_frame, default_params)

    assert output.shape == gradient_bgr_frame.shape
    assert output.dtype == np.uint8
    assert output is not gradient_bgr_frame
    assert np.array_equal(gradient_bgr_frame, snapshot)
    assert isinstance(metadata, dict)


def test_brightness_contrast_linear_and_stretch(constant_bgr_frame: np.ndarray) -> None:
    """Mode linear dan contrast_stretch bekerja akurat dan aman pada citra konstan."""
    proc = BrightnessContrastProcessor()

    # Linear: 128 * 1.5 + 20 = 212
    out_bright, _ = proc.apply(
        constant_bgr_frame, {"mode": "linear", "brightness": 20, "contrast": 1.5}
    )
    assert np.all(out_bright == 212)

    # Linear clipping batas bawah & atas
    out_clip_low, _ = proc.apply(
        constant_bgr_frame, {"mode": "linear", "brightness": -200, "contrast": 1.0}
    )
    assert np.all(out_clip_low == 0)

    # Contrast stretch pada citra sempit [80..120] harus melebar mendekati 0..255
    narrow = np.linspace(80, 120, 100, dtype=np.uint8).reshape(10, 10)
    narrow_bgr = np.stack([narrow, narrow, narrow], axis=-1)
    out_stretch, meta_stretch = proc.apply(narrow_bgr, {"mode": "contrast_stretch"})
    assert int(out_stretch.min()) <= 5
    assert int(out_stretch.max()) >= 250
    assert meta_stretch["r_min"] < meta_stretch["r_max"]

    # Contrast stretch pada citra konstan tidak boleh memicu pembagian nol
    out_const, _ = proc.apply(constant_bgr_frame, {"mode": "contrast_stretch"})
    assert np.array_equal(out_const, constant_bgr_frame)

    with pytest.raises(ValueError):
        proc.apply(constant_bgr_frame, {"mode": "tidak_dikenal"})


def test_negative_blend_and_grayscale_first(gradient_bgr_frame: np.ndarray) -> None:
    """Negative mendukung inversi penuh, blend 0.0/0.5, dan opsi grayscale_first."""
    proc = NegativeProcessor()

    out_full, _ = proc.apply(gradient_bgr_frame, {"blend": 1.0, "grayscale_first": False})
    assert np.array_equal(out_full, 255 - gradient_bgr_frame)

    out_none, _ = proc.apply(gradient_bgr_frame, {"blend": 0.0, "grayscale_first": False})
    assert np.array_equal(out_none, gradient_bgr_frame)

    out_gray_neg, _ = proc.apply(
        gradient_bgr_frame, {"blend": 1.0, "grayscale_first": True}
    )
    assert np.array_equal(out_gray_neg[:, :, 0], out_gray_neg[:, :, 1])
    assert np.array_equal(out_gray_neg[:, :, 1], out_gray_neg[:, :, 2])


def test_gamma_lut_brightens_and_darkens(gradient_bgr_frame: np.ndarray) -> None:
    """Gamma < 1 mencerahkan, gamma > 1 menggelapkan, dan gamma = 1 mempertahankan citra."""
    proc = GammaProcessor()
    base_mean = float(gradient_bgr_frame.mean())

    out_id, _ = proc.apply(gradient_bgr_frame, {"gamma": 1.0})
    assert np.array_equal(out_id, gradient_bgr_frame)

    out_bright, _ = proc.apply(gradient_bgr_frame, {"gamma": 0.5})
    assert float(out_bright.mean()) > base_mean

    out_dark, _ = proc.apply(gradient_bgr_frame, {"gamma": 2.0})
    assert float(out_dark.mean()) < base_mean


def test_hist_equalization_standard_and_clahe() -> None:
    """Mode standard dan clahe meningkatkan sebaran intensitas pada citra kontras rendah."""
    proc = HistEqualizationProcessor()
    low_contrast = np.linspace(90, 140, 64 * 64, dtype=np.uint8).reshape(64, 64)
    frame = np.stack([low_contrast, low_contrast, low_contrast], axis=-1)

    out_std, meta_std = proc.apply(frame, {"mode": "standard"})
    out_clahe, meta_clahe = proc.apply(
        frame, {"mode": "clahe", "clip_limit": 2.5, "tile_size": 8}
    )

    assert meta_std["mode"] == "standard"
    assert meta_clahe["mode"] == "clahe"
    assert float(out_std.std()) > float(frame.std())
    assert float(out_clahe.std()) > float(frame.std())

    with pytest.raises(ValueError):
        proc.apply(frame, {"mode": "invalid"})


def test_enhancement_registered_in_method_registry_and_pipeline_speed() -> None:
    """Keempat metode terdaftar di METHOD_REGISTRY dan 3 metode pada 640x480 selesai < 25 ms."""
    expected_ids = {"brightness_contrast", "negative", "gamma", "hist_equalization"}
    assert expected_ids.issubset(METHOD_REGISTRY.keys())

    rng = np.random.default_rng(42)
    frame_vga = rng.integers(0, 256, size=(480, 640, 3), dtype=np.uint8)

    engine = PipelineEngine()
    engine.add_step("hist_equalization")
    step_gamma = engine.add_step("gamma")
    engine.update_step_param(step_gamma.step_uid, "gamma", 0.8)
    engine.add_step("negative")

    # Pemanasan cache LUT lalu ukur rata-rata 5 eksekusi
    engine.run(frame_vga)
    start = time.perf_counter()
    for _ in range(5):
        out, meta = engine.run(frame_vga)
    avg_ms = ((time.perf_counter() - start) * 1000.0) / 5.0

    assert out.shape == (480, 640, 3)
    assert out.dtype == np.uint8
    assert meta["steps_applied"] == 3
    assert avg_ms < 25.0
