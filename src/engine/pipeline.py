"""Mesin eksekusi pipeline berantai dan registri metode untuk image-engine."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
import importlib
import time
from typing import Any
from uuid import uuid4

import numpy as np

from src.engine.base import BaseProcessor, PipelineStep, ensure_uint8_bgr

_PROCESSOR_MODULES: tuple[str, ...] = (
    "src.engine.enhancement",
    "src.engine.restoration_seg",
)


def register_processor(
    processor: BaseProcessor,
    registry: dict[str, BaseProcessor],
) -> None:
    """Mendaftarkan satu processor ke registri dengan validasi kontrak dan keunikan ID."""
    if not isinstance(processor, BaseProcessor):
        raise TypeError(f"Processor tidak memenuhi kontrak BaseProcessor: {processor!r}")
    method_id = processor.method_id
    if not method_id:
        raise ValueError("method_id processor tidak boleh kosong.")
    if method_id in registry:
        raise ValueError(f"Duplikasi method_id pada registri: '{method_id}'.")
    registry[method_id] = processor


def _extract_module_processors(module: Any) -> Iterable[BaseProcessor]:
    """Mengambil daftar processor dari modul metode yang tersedia."""
    if hasattr(module, "get_processors") and callable(module.get_processors):
        return module.get_processors()
    if hasattr(module, "PROCESSORS"):
        return module.PROCESSORS
    return (
        value
        for value in vars(module).values()
        if isinstance(value, BaseProcessor)
    )


def build_method_registry() -> dict[str, BaseProcessor]:
    """Membangun registri metode dari modul enhancement dan restoration_seg jika tersedia."""
    registry: dict[str, BaseProcessor] = {}
    for module_name in _PROCESSOR_MODULES:
        try:
            module = importlib.import_module(module_name)
        except ImportError:
            continue
        for processor in _extract_module_processors(module):
            register_processor(processor, registry)
    return registry


METHOD_REGISTRY: dict[str, BaseProcessor] = build_method_registry()


class PipelineEngine:
    """Mengelola urutan langkah pengolahan citra dan mengeksekusinya secara berantai."""

    def __init__(self, registry: Mapping[str, BaseProcessor] | None = None) -> None:
        """Menginisialisasi pipeline kosong dengan registri metode yang dipilih."""
        self._registry: Mapping[str, BaseProcessor] = (
            METHOD_REGISTRY if registry is None else registry
        )
        self._steps: list[PipelineStep] = []

    @property
    def registry(self) -> Mapping[str, BaseProcessor]:
        """Mengembalikan registri metode yang digunakan oleh pipeline."""
        return self._registry

    @property
    def steps(self) -> list[PipelineStep]:
        """Mengembalikan salinan daftar langkah pipeline saat ini."""
        return list(self._steps)

    def _find_step_index(self, step_uid: str) -> int:
        """Mencari indeks langkah berdasarkan step_uid atau melempar KeyError."""
        for index, step in enumerate(self._steps):
            if step.step_uid == step_uid:
                return index
        raise KeyError(f"Langkah dengan step_uid '{step_uid}' tidak ditemukan.")

    def add_step(self, method_id: str, index: int | None = None) -> PipelineStep:
        """Menambahkan langkah baru dengan parameter default dari skema processor."""
        if method_id not in self._registry:
            raise KeyError(f"Metode '{method_id}' tidak terdaftar di METHOD_REGISTRY.")

        processor = self._registry[method_id]
        default_params = {spec.key: spec.default for spec in processor.params_schema}
        step = PipelineStep(
            step_uid=uuid4().hex[:8],
            method_id=method_id,
            params=default_params,
            enabled=True,
        )

        if index is None:
            self._steps.append(step)
        else:
            clamped_index = max(0, min(index, len(self._steps)))
            self._steps.insert(clamped_index, step)
        return step

    def remove_step(self, step_uid: str) -> None:
        """Menghapus langkah dari pipeline berdasarkan step_uid."""
        index = self._find_step_index(step_uid)
        del self._steps[index]

    def move_step(self, step_uid: str, direction: int) -> None:
        """Menggeser posisi langkah ke atas (direction < 0) atau ke bawah (direction > 0)."""
        index = self._find_step_index(step_uid)
        if direction == 0:
            return

        offset = -1 if direction < 0 else 1
        target_index = max(0, min(index + offset, len(self._steps) - 1))
        if target_index == index:
            return

        step = self._steps.pop(index)
        self._steps.insert(target_index, step)

    def set_step_enabled(self, step_uid: str, enabled: bool) -> None:
        """Mengaktifkan atau menonaktifkan langkah tanpa menghapusnya dari pipeline."""
        index = self._find_step_index(step_uid)
        self._steps[index].enabled = bool(enabled)

    def update_step_param(self, step_uid: str, key: str, value: Any) -> None:
        """Memperbarui nilai satu parameter pada langkah tertentu."""
        index = self._find_step_index(step_uid)
        step = self._steps[index]
        processor = self._registry[step.method_id]
        valid_keys = {spec.key for spec in processor.params_schema}
        if key not in valid_keys:
            raise KeyError(
                f"Parameter '{key}' tidak valid untuk metode '{step.method_id}'."
            )
        step.params[key] = value

    def clear(self) -> None:
        """Menghapus seluruh langkah dari pipeline."""
        self._steps.clear()

    def run(self, frame_bgr: np.ndarray) -> tuple[np.ndarray, dict[str, Any]]:
        """Menjalankan seluruh langkah aktif secara berurutan tanpa memutasi input asli."""
        current = ensure_uint8_bgr(frame_bgr).copy()
        active_steps = [step for step in self._steps if step.enabled]

        if not active_steps:
            return current, {"steps_applied": 0}

        start_time = time.perf_counter()
        combined_metadata: dict[str, Any] = {}

        for step in active_steps:
            processor = self._registry[step.method_id]
            processed_frame, step_metadata = processor.apply(current, dict(step.params))
            current = ensure_uint8_bgr(processed_frame)
            if step_metadata:
                combined_metadata.update(step_metadata)

        elapsed_ms = round((time.perf_counter() - start_time) * 1000.0, 3)
        combined_metadata["steps_applied"] = len(active_steps)
        combined_metadata["elapsed_ms"] = elapsed_ms
        return current, combined_metadata
