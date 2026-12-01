"""Unit test untuk modul image-engine (PipelineEngine dan METHOD_REGISTRY)."""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from src.engine.base import BaseProcessor, ParamSpec
from src.engine.pipeline import METHOD_REGISTRY, PipelineEngine, register_processor


class _AddOffsetProcessor:
    """Processor uji untuk menambah offset konstan ke piksel."""

    method_id = "test_add"
    display_name = "Test Add"
    category = "Enhancement"
    params_schema = (
        ParamSpec(key="offset", label="Offset", kind="int", default=10, min_val=-255, max_val=255, step=1),
    )

    def apply(self, frame_bgr: np.ndarray, params: dict[str, Any]) -> tuple[np.ndarray, dict[str, Any]]:
        offset = int(params.get("offset", 10))
        result = np.clip(frame_bgr.astype(np.int16) + offset, 0, 255).astype(np.uint8)
        return result, {"last_offset": offset}


class _ScaleProcessor:
    """Processor uji untuk mengalikan intensitas piksel dengan faktor skalar."""

    method_id = "test_scale"
    display_name = "Test Scale"
    category = "Enhancement"
    params_schema = (
        ParamSpec(key="factor", label="Factor", kind="float", default=2.0, min_val=0.1, max_val=5.0, step=0.1),
    )

    def apply(self, frame_bgr: np.ndarray, params: dict[str, Any]) -> tuple[np.ndarray, dict[str, Any]]:
        factor = float(params.get("factor", 2.0))
        result = np.clip(frame_bgr.astype(np.float32) * factor, 0, 255).astype(np.uint8)
        return result, {"last_factor": factor}


class _InvertProcessor:
    """Processor uji untuk membalik nilai piksel (255 - x)."""

    method_id = "test_invert"
    display_name = "Test Invert"
    category = "Enhancement"
    params_schema = ()

    def apply(self, frame_bgr: np.ndarray, params: dict[str, Any]) -> tuple[np.ndarray, dict[str, Any]]:
        return (255 - frame_bgr).astype(np.uint8), {"inverted": True}


class _OtsuMetaProcessor:
    """Processor uji yang menyertakan metadata otsu_threshold."""

    method_id = "test_otsu"
    display_name = "Test Otsu"
    category = "Segmentation"
    params_schema = ()

    def apply(self, frame_bgr: np.ndarray, params: dict[str, Any]) -> tuple[np.ndarray, dict[str, Any]]:
        return frame_bgr.copy(), {"otsu_threshold": 128}


@pytest.fixture
def dummy_registry() -> dict[str, BaseProcessor]:
    """Menyediakan registri processor uji yang terisolasi dari modul lain."""
    registry: dict[str, BaseProcessor] = {}
    for processor in (
        _AddOffsetProcessor(),
        _ScaleProcessor(),
        _InvertProcessor(),
        _OtsuMetaProcessor(),
    ):
        register_processor(processor, registry)
    return registry


def test_pipeline_empty_returns_original_copy_without_mutation(
    gradient_bgr_frame: np.ndarray,
    dummy_registry: dict[str, BaseProcessor],
) -> None:
    """Pipeline kosong harus mengembalikan salinan frame asli dan steps_applied=0."""
    engine = PipelineEngine(registry=dummy_registry)
    original_snapshot = gradient_bgr_frame.copy()

    output, metadata = engine.run(gradient_bgr_frame)

    assert np.array_equal(output, original_snapshot)
    assert output is not gradient_bgr_frame
    assert metadata == {"steps_applied": 0}


def test_pipeline_all_disabled_steps_returns_original_copy(
    gradient_bgr_frame: np.ndarray,
    dummy_registry: dict[str, BaseProcessor],
) -> None:
    """Pipeline dengan seluruh langkah nonaktif harus bertindak seperti pipeline kosong."""
    engine = PipelineEngine(registry=dummy_registry)
    step = engine.add_step("test_invert")
    engine.set_step_enabled(step.step_uid, False)

    output, metadata = engine.run(gradient_bgr_frame)

    assert np.array_equal(output, gradient_bgr_frame)
    assert output is not gradient_bgr_frame
    assert metadata == {"steps_applied": 0}


def test_pipeline_add_remove_move_and_clear_steps(
    dummy_registry: dict[str, BaseProcessor],
) -> None:
    """Operasi manajemen langkah (add, insert, move, remove, clear) harus akurat."""
    engine = PipelineEngine(registry=dummy_registry)

    s1 = engine.add_step("test_add")
    s2 = engine.add_step("test_scale")
    s3 = engine.add_step("test_invert", index=1)

    assert s1.params == {"offset": 10}
    assert s2.params == {"factor": 2.0}
    assert [step.step_uid for step in engine.steps] == [s1.step_uid, s3.step_uid, s2.step_uid]

    # Geser langkah tengah ke atas (-1) dan uji batas atas
    engine.move_step(s3.step_uid, -1)
    assert [step.step_uid for step in engine.steps] == [s3.step_uid, s1.step_uid, s2.step_uid]
    engine.move_step(s3.step_uid, -1)
    assert [step.step_uid for step in engine.steps] == [s3.step_uid, s1.step_uid, s2.step_uid]

    # Geser langkah terakhir ke bawah (+1) harus tetap di batas akhir
    engine.move_step(s2.step_uid, 1)
    assert [step.step_uid for step in engine.steps] == [s3.step_uid, s1.step_uid, s2.step_uid]

    engine.remove_step(s1.step_uid)
    assert [step.step_uid for step in engine.steps] == [s3.step_uid, s2.step_uid]

    engine.clear()
    assert engine.steps == []


def test_pipeline_order_changes_output_and_preserves_input(
    constant_bgr_frame: np.ndarray,
    dummy_registry: dict[str, BaseProcessor],
) -> None:
    """Urutan eksekusi langkah yang berbeda harus menghasilkan output sesuai urutan."""
    base_frame = np.full((16, 16, 3), 50, dtype=np.uint8)
    input_copy = base_frame.copy()

    # Urutan 1: (50 + 20) * 2 -> invert = 255 - 140 = 115
    engine_a = PipelineEngine(registry=dummy_registry)
    a1 = engine_a.add_step("test_add")
    engine_a.update_step_param(a1.step_uid, "offset", 20)
    engine_a.add_step("test_scale")
    engine_a.add_step("test_invert")
    out_a, meta_a = engine_a.run(base_frame)

    # Urutan 2: invert(50)=205 -> +20=225 -> *2=clip(450)=255
    engine_b = PipelineEngine(registry=dummy_registry)
    engine_b.add_step("test_invert")
    b2 = engine_b.add_step("test_add")
    engine_b.update_step_param(b2.step_uid, "offset", 20)
    engine_b.add_step("test_scale")
    out_b, meta_b = engine_b.run(base_frame)

    assert np.all(out_a == 115)
    assert np.all(out_b == 255)
    assert not np.array_equal(out_a, out_b)
    assert meta_a["steps_applied"] == 3
    assert meta_b["steps_applied"] == 3
    assert "elapsed_ms" in meta_a and meta_a["elapsed_ms"] >= 0.0
    assert np.array_equal(base_frame, input_copy)
    assert np.array_equal(constant_bgr_frame, np.full((64, 64, 3), 128, dtype=np.uint8))


def test_pipeline_merges_step_metadata_and_normalizes_grayscale(
    grayscale_frame: np.ndarray,
    dummy_registry: dict[str, BaseProcessor],
) -> None:
    """Pipeline menormalisasi grayscale 2D ke BGR 3-channel dan menggabungkan metadata."""
    engine = PipelineEngine(registry=dummy_registry)
    engine.add_step("test_otsu")
    engine.add_step("test_add")

    output, metadata = engine.run(grayscale_frame)

    assert output.shape == (*grayscale_frame.shape, 3)
    assert output.dtype == np.uint8
    assert metadata["otsu_threshold"] == 128
    assert metadata["last_offset"] == 10
    assert metadata["steps_applied"] == 2


def test_pipeline_error_handling_and_registry_validation(
    dummy_registry: dict[str, BaseProcessor],
) -> None:
    """Registri dan pipeline harus menolak method_id, step_uid, atau key yang tidak valid."""
    engine = PipelineEngine(registry=dummy_registry)
    step = engine.add_step("test_add")

    with pytest.raises(KeyError):
        engine.add_step("metode_tidak_ada")

    with pytest.raises(KeyError):
        engine.remove_step("uid-palsu")

    with pytest.raises(KeyError):
        engine.move_step("uid-palsu", 1)

    with pytest.raises(KeyError):
        engine.set_step_enabled("uid-palsu", False)

    with pytest.raises(KeyError):
        engine.update_step_param(step.step_uid, "param_palsu", 123)

    with pytest.raises(ValueError):
        register_processor(_AddOffsetProcessor(), dummy_registry)

    assert isinstance(METHOD_REGISTRY, dict)
