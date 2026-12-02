"""Uji kontrak, hasil matematis, dan integrasi metode milik Anggota 2."""

from __future__ import annotations

from itertools import product

import cv2
import numpy as np
import pytest

from src.engine.base import BaseProcessor
from src.engine.pipeline import METHOD_REGISTRY, PipelineEngine
from src.engine.restoration_seg import (
    EdgeDetectionProcessor, NoiseFilterProcessor, SharpeningProcessor,
    ThresholdingProcessor, get_processors,
)

PROCESSORS = get_processors()
MODES = [
    *[(NoiseFilterProcessor(), {"add_noise": noise, "filter_type": filter_type})
      for noise, filter_type in product(("none", "salt_pepper", "gaussian"),
                                         ("median", "gaussian", "mean"))],
    *[(SharpeningProcessor(), {"mode": mode}) for mode in ("unsharp_mask", "laplacian")],
    *[(EdgeDetectionProcessor(), {"operator": op}) for op in ("canny", "sobel", "prewitt")],
    *[(ThresholdingProcessor(), {"mode": mode}) for mode in ("otsu", "manual", "adaptive_gaussian")],
]


@pytest.mark.parametrize("processor,params", MODES)
@pytest.mark.parametrize("shape", [(1, 1, 3), (2, 5, 3), (32, 40, 3)])
def test_all_modes_preserve_contract_and_input(processor, params, shape):
    frame = np.random.default_rng(9).integers(0, 256, shape, dtype=np.uint8)
    snapshot, original_params = frame.copy(), params.copy()
    frame.flags.writeable = False
    result, metadata = processor.apply(frame, params)
    assert result.shape == shape
    assert result.dtype == np.uint8
    assert isinstance(metadata, dict)
    assert not np.shares_memory(result, frame)
    np.testing.assert_array_equal(frame, snapshot)
    assert params == original_params


@pytest.mark.parametrize("processor", PROCESSORS)
def test_grayscale_float_and_noncontiguous_frames(processor):
    gray = np.array([[-10, 120.9, 400], [255, 100, 0]], dtype=np.float32)
    converted = cv2.cvtColor(np.clip(gray, 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)
    actual, _ = processor.apply(gray, {})
    expected, _ = processor.apply(converted, {})
    np.testing.assert_array_equal(actual, expected)
    actual, _ = processor.apply(converted[:, ::-1], {})
    expected, _ = processor.apply(converted[:, ::-1].copy(), {})
    np.testing.assert_array_equal(actual, expected)


@pytest.mark.parametrize("processor", PROCESSORS)
@pytest.mark.parametrize("frame", [None, [], np.empty((0, 4, 3)), np.zeros((3, 4, 4)),
    np.zeros(5), np.full((2, 2), np.nan), np.full((2, 2), np.inf),
    np.full((2, 2), "x"), np.zeros((2, 2), dtype=complex)])
def test_invalid_frame_is_rejected(processor, frame):
    with pytest.raises(ValueError):
        processor.apply(frame, {})


@pytest.mark.parametrize("processor", PROCESSORS)
def test_default_schema_and_invalid_parameters(processor, constant_bgr_frame):
    assert isinstance(processor, BaseProcessor)
    defaults = {spec.key: spec.default for spec in processor.params_schema}
    expected, _ = processor.apply(constant_bgr_frame, defaults)
    actual, _ = processor.apply(constant_bgr_frame, {})
    np.testing.assert_array_equal(actual, expected)
    for invalid in ({"unknown": 1}, None):
        with pytest.raises(ValueError):
            processor.apply(constant_bgr_frame, invalid)
    for spec in processor.params_schema:
        if spec.kind == "choice":
            invalid_values = ["invalid", [], 1]
        elif spec.kind == "bool":
            invalid_values = [0, "false", None]
        else:
            invalid_values = [True, "3", np.nan, np.inf, spec.min_val - 1, spec.max_val + 1, 10**100]
            if spec.kind == "int":
                invalid_values.append(spec.default + 0.5)
                if spec.step == 2:
                    invalid_values.append(spec.min_val + 1)
        for value in invalid_values:
            with pytest.raises(ValueError, match=spec.key):
                processor.apply(constant_bgr_frame, {spec.key: value})


@pytest.mark.parametrize("processor", PROCESSORS)
def test_numeric_parameter_limits(processor, gradient_bgr_frame):
    for spec in processor.params_schema:
        if spec.kind not in ("int", "float"):
            continue
        for bound in (spec.min_val, spec.max_val):
            params = {spec.key: bound}
            if processor.method_id == "edge_detection":
                params.update(low_thresh=10, high_thresh=300)
                params[spec.key] = bound
            result, _ = processor.apply(gradient_bgr_frame, params)
            assert result.shape == gradient_bgr_frame.shape


@pytest.mark.parametrize("filter_type", ["median", "gaussian", "mean"])
def test_filter_reduces_noise(filter_type):
    clean = np.full((64, 64, 3), 128, dtype=np.uint8)
    rng = np.random.default_rng(41)
    if filter_type == "median":
        noisy = clean.copy()
        coords = rng.choice(64 * 64, 300, replace=False)
        noisy.reshape(-1, 3)[coords[:150]] = 0
        noisy.reshape(-1, 3)[coords[150:]] = 255
    else:
        noisy = np.clip(clean.astype(float) + rng.normal(0, 20, clean.shape), 0, 255).astype(np.uint8)
    result, _ = NoiseFilterProcessor().apply(noisy, {"filter_type": filter_type})
    before = np.mean((noisy.astype(float) - clean) ** 2)
    after = np.mean((result.astype(float) - clean) ** 2)
    assert after < before * 0.4


@pytest.mark.parametrize("mode", ["salt_pepper", "gaussian"])
def test_noise_amount_and_reproducibility(monkeypatch, mode):
    from src.engine import restoration_seg

    original_rng = np.random.default_rng
    monkeypatch.setattr(restoration_seg.np.random, "default_rng", lambda: original_rng(42))
    frame = np.full((100, 100, 3), 128, dtype=np.uint8)
    processor = NoiseFilterProcessor()
    params = {"add_noise": mode, "noise_amount": 0.2, "filter_type": "mean"}
    first, _ = processor.apply(frame, params)
    second, _ = processor.apply(frame, params)
    np.testing.assert_array_equal(first, second)
    assert np.any(first != frame)
    zero, _ = processor.apply(frame, {**params, "noise_amount": 0})
    np.testing.assert_array_equal(zero, frame)
    # Inspect the simulated input to distinguish noise generation from denoising.
    monkeypatch.setattr(restoration_seg.cv2, "blur", lambda source, _: source.copy())
    noisy, _ = processor.apply(frame, params)
    if mode == "salt_pepper":
        assert np.count_nonzero(np.any(noisy != frame, axis=2)) == 2000
        assert np.count_nonzero(noisy[:, :, 0] == 0) == 1000
        assert np.count_nonzero(noisy[:, :, 0] == 255) == 1000
    else:
        assert 48 < noisy.std() < 52
        assert abs(float(noisy.mean()) - 128) < 2
    np.testing.assert_array_equal(frame, np.full_like(frame, 128))


@pytest.mark.parametrize("mode", ["unsharp_mask", "laplacian"])
def test_sharpening_identity_and_constant(mode, gradient_bgr_frame, constant_bgr_frame):
    processor = SharpeningProcessor()
    actual, _ = processor.apply(gradient_bgr_frame, {"mode": mode, "strength": 0})
    np.testing.assert_array_equal(actual, gradient_bgr_frame)
    actual, _ = processor.apply(constant_bgr_frame, {"mode": mode, "strength": 3})
    np.testing.assert_array_equal(actual, constant_bgr_frame)


@pytest.mark.parametrize("mode,expected", [("unsharp_mask", 170), ("laplacian", 200)])
def test_sharpening_known_impulse(mode, expected):
    frame = np.full((7, 7, 3), 100, dtype=np.uint8)
    frame[3, 3] = 140
    strength = 1.0 if mode == "unsharp_mask" else 0.375
    result, _ = SharpeningProcessor().apply(frame, {"mode": mode, "strength": strength})
    assert np.all(result[3, 3] == expected)
    assert np.all(result[3, 2] < 100)


@pytest.mark.parametrize("operator", ["canny", "sobel", "prewitt"])
def test_edges_on_constant_and_vertical_boundary(operator):
    processor = EdgeDetectionProcessor()
    frame = np.full((32, 32, 3), 120, dtype=np.uint8)
    flat, _ = processor.apply(frame, {"operator": operator})
    assert not flat.any()
    frame[:, 16:] = 240
    result, _ = processor.apply(frame, {"operator": operator})
    assert result[:, 14:18].any()
    assert not result[:, :12].any() and not result[:, 20:].any()
    np.testing.assert_array_equal(result[:, :, 0], result[:, :, 1])
    np.testing.assert_array_equal(result[:, :, 1], result[:, :, 2])


def test_canny_threshold_order(constant_bgr_frame):
    with pytest.raises(ValueError, match="Low threshold"):
        EdgeDetectionProcessor().apply(constant_bgr_frame, {"low_thresh": 200, "high_thresh": 50})


@pytest.mark.parametrize("threshold", [0, 127, 255])
def test_manual_threshold_boundary_and_inversion(threshold):
    frame = np.arange(256, dtype=np.uint8).reshape(16, 16)
    processor = ThresholdingProcessor()
    result, metadata = processor.apply(frame, {"mode": "manual", "threshold": threshold})
    expected = np.where(frame > threshold, 255, 0).astype(np.uint8)
    np.testing.assert_array_equal(result[:, :, 0], expected)
    inverted, _ = processor.apply(frame, {"mode": "manual", "threshold": threshold, "invert": True})
    np.testing.assert_array_equal(inverted, 255 - result)
    assert metadata == {}


@pytest.mark.parametrize("mode", ["otsu", "adaptive_gaussian"])
def test_threshold_binary_inversion_and_metadata(mode, grayscale_frame):
    processor = ThresholdingProcessor()
    result, metadata = processor.apply(grayscale_frame, {"mode": mode})
    inverted, _ = processor.apply(grayscale_frame, {"mode": mode, "invert": True})
    assert set(np.unique(result)) == {0, 255}
    np.testing.assert_array_equal(inverted, 255 - result)
    if mode == "otsu":
        counts = np.bincount(grayscale_frame.ravel(), minlength=256)
        # Independent exhaustive between-class variance, not another Otsu call.
        scores = []
        for threshold in range(256):
            low, high = counts[:threshold + 1], counts[threshold + 1:]
            if low.sum() == 0 or high.sum() == 0:
                scores.append(0.0)
            else:
                m0 = np.dot(np.arange(threshold + 1), low) / low.sum()
                m1 = np.dot(np.arange(threshold + 1, 256), high) / high.sum()
                scores.append(float(low.sum()) * float(high.sum()) * (m0 - m1) ** 2)
        assert metadata["otsu_threshold"] == int(np.argmax(scores))
    else:
        assert metadata == {}


def test_adaptive_threshold_handles_local_illumination():
    frame = np.full((40, 80), 60, dtype=np.uint8)
    frame[:, 40:] = 200
    frame[15:25, 15:25] = 30
    frame[15:25, 55:65] = 170
    result, _ = ThresholdingProcessor().apply(frame, {"mode": "adaptive_gaussian"})
    assert result[15, 20, 0] == 0 and result[15, 60, 0] == 0
    assert result[5, 20, 0] == 255 and result[5, 60, 0] == 255


def test_registry_and_pipeline_use_real_processors(gradient_bgr_frame):
    expected_ids = {p.method_id for p in PROCESSORS}
    assert expected_ids <= METHOD_REGISTRY.keys()
    engine = PipelineEngine()
    engine.add_step("noise_filter")
    engine.add_step("sharpening")
    engine.add_step("edge_detection")
    engine.add_step("thresholding")
    snapshot = gradient_bgr_frame.copy()
    expected = snapshot.copy()
    for step in engine.steps:
        expected, last_metadata = METHOD_REGISTRY[step.method_id].apply(expected, step.params)
    actual, metadata = engine.run(gradient_bgr_frame)
    np.testing.assert_array_equal(actual, expected)
    np.testing.assert_array_equal(gradient_bgr_frame, snapshot)
    assert metadata["steps_applied"] == 4
    assert metadata["otsu_threshold"] == last_metadata["otsu_threshold"]


def test_real_pipeline_order_and_disabled_steps(gradient_bgr_frame):
    engine = PipelineEngine()
    blur = engine.add_step("noise_filter")
    engine.update_step_param(blur.step_uid, "filter_type", "mean")
    threshold = engine.add_step("thresholding")
    engine.update_step_param(threshold.step_uid, "mode", "manual")
    first, _ = engine.run(gradient_bgr_frame)
    engine.move_step(threshold.step_uid, -1)
    second, _ = engine.run(gradient_bgr_frame)
    assert not np.array_equal(first, second)
    engine.set_step_enabled(blur.step_uid, False)
    actual, metadata = engine.run(gradient_bgr_frame)
    expected, _ = ThresholdingProcessor().apply(gradient_bgr_frame, threshold.params)
    np.testing.assert_array_equal(actual, expected)
    assert metadata["steps_applied"] == 1
