"""Unit test untuk kontrak dasar dan helper validasi pada src.engine.base."""

from __future__ import annotations

import numpy as np
import pytest

from src.engine.base import (
    BaseProcessor,
    ParamSpec,
    PipelineStep,
    ProcessResult,
    ensure_uint8_bgr,
)


def test_ensure_uint8_bgr_accepts_bgr_uint8(gradient_bgr_frame: np.ndarray) -> None:
    """Frame BGR uint8 valid harus dipertahankan bentuk, dtype, dan nilainya."""
    result = ensure_uint8_bgr(gradient_bgr_frame)
    assert result.shape == gradient_bgr_frame.shape
    assert result.dtype == np.uint8
    assert np.array_equal(result, gradient_bgr_frame)


def test_ensure_uint8_bgr_converts_grayscale_to_3ch(grayscale_frame: np.ndarray) -> None:
    """Frame grayscale 2D harus dikonversi ke BGR 3-channel dengan kanal identik."""
    result = ensure_uint8_bgr(grayscale_frame)
    assert result.shape == (*grayscale_frame.shape, 3)
    assert result.dtype == np.uint8
    assert np.array_equal(result[:, :, 0], grayscale_frame)
    assert np.array_equal(result[:, :, 1], grayscale_frame)
    assert np.array_equal(result[:, :, 2], grayscale_frame)


def test_ensure_uint8_bgr_clips_float_values() -> None:
    """Frame float dengan nilai di luar [0, 255] harus di-clip sebelum cast uint8."""
    raw = np.array([[[-10.5, 127.6, 300.2]]], dtype=np.float32)
    result = ensure_uint8_bgr(raw)
    assert result.dtype == np.uint8
    assert result.shape == (1, 1, 3)
    assert result.tolist() == [[[0, 127, 255]]]


@pytest.mark.parametrize(
    "invalid_frame",
    [
        None,
        np.array([], dtype=np.uint8),
        np.zeros((10, 10, 4), dtype=np.uint8),
        np.zeros((2, 2, 2, 3), dtype=np.uint8),
    ],
)
def test_ensure_uint8_bgr_rejects_invalid_inputs(invalid_frame: object) -> None:
    """Input None, kosong, atau jumlah kanal tidak valid harus memicu ValueError."""
    with pytest.raises(ValueError):
        ensure_uint8_bgr(invalid_frame)  # type: ignore[arg-type]


def test_contracts_instantiation_and_protocol() -> None:
    """Dataclass kontrak dan Protocol BaseProcessor dapat digunakan sesuai spesifikasi."""
    spec = ParamSpec(
        key="gamma",
        label="Gamma",
        kind="float",
        default=1.0,
        min_val=0.1,
        max_val=5.0,
        step=0.1,
    )
    step = PipelineStep(step_uid="step-1", method_id="gamma", params={"gamma": 1.2})
    frame = np.zeros((4, 4, 3), dtype=np.uint8)
    result = ProcessResult(frame=frame, metadata={"gamma": 1.2})

    class DummyProcessor:
        method_id = "dummy"
        display_name = "Dummy"
        category = "enhancement"
        params_schema = (spec,)

        def apply(
            self, frame_bgr: np.ndarray, params: dict[str, object]
        ) -> tuple[np.ndarray, dict[str, object]]:
            return frame_bgr, {"applied": True}

    assert step.enabled is True
    assert result.metadata["gamma"] == 1.2
    assert isinstance(DummyProcessor(), BaseProcessor)
