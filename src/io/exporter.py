"""Ekspor foto, render video resolusi penuh, dan perekam kamera otomatis untuk media-io."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import math
from pathlib import Path
import threading
import time
from typing import Callable

import cv2
import numpy as np

from src.io.sources import (
    SUPPORTED_PHOTO_EXTENSIONS,
    MediaError,
    normalize_bgr_uint8,
)

_DEFAULT_EXPORT_FPS = 30.0
_DEFAULT_RECORD_FPS = 20.0


def _sanitize_export_fps(raw_fps: float, fallback: float = _DEFAULT_EXPORT_FPS) -> float:
    """Memastikan FPS ekspor video bernilai valid dan positif."""
    if raw_fps is None or not math.isfinite(raw_fps) or raw_fps <= 0.0:
        return fallback
    return float(raw_fps)


def default_recording_path(base_dir: Path | str | None = None) -> Path:
    """Menentukan path otomatis untuk rekaman kamera di Videos/miaw-citra."""
    root = Path(base_dir) if base_dir is not None else (Path.home() / "Videos")
    target_dir = root / "miaw-citra"
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    candidate = target_dir / f"rekam_{stamp}.mp4"
    suffix = 1
    while candidate.exists():
        candidate = target_dir / f"rekam_{stamp}_{suffix}.mp4"
        suffix += 1
    return candidate


@dataclass(frozen=True)
class RecordingStats:
    """Statistik sesi perekaman kamera otomatis."""

    output_path: Path
    is_recording: bool
    is_paused: bool
    elapsed_seconds: float
    frames_written: int
    bytes_written: int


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


class LiveVideoRecorder:
    """Perekam frame terproses secara non-blocking dengan pacing waktu nyata ke MP4."""

    def __init__(
        self,
        output_path: str | Path,
        target_fps: float = _DEFAULT_RECORD_FPS,
    ) -> None:
        """Menyiapkan perekam kamera otomatis ke file MP4."""
        self._output_path = Path(output_path)
        self._target_fps = _sanitize_export_fps(target_fps, fallback=_DEFAULT_RECORD_FPS)

        self._lock = threading.Lock()
        self._wakeup = threading.Event()
        self._stop_event = threading.Event()
        self._worker: threading.Thread | None = None

        self._started = False
        self._stopped = False
        self._paused = False
        self._pending_frame: np.ndarray | None = None
        self._latest_frame: np.ndarray | None = None
        self._width = 0
        self._height = 0
        self._active_accumulated = 0.0
        self._active_segment_start: float | None = None
        self._frames_written = 0
        self._bytes_written = 0
        self._error: Exception | None = None

    @property
    def output_path(self) -> Path:
        """Mengembalikan path file MP4 tujuan rekaman."""
        return self._output_path

    def start(self) -> None:
        """Memulai thread penulis latar untuk sesi rekaman saat ini."""
        with self._lock:
            if self._stopped:
                raise MediaError("Sesi perekaman sudah dihentikan.")
            if self._started:
                return
            try:
                self._output_path.parent.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                raise MediaError(
                    f"Gagal membuat direktori rekaman '{self._output_path.parent}': {exc}"
                ) from exc
            self._started = True
            self._stop_event.clear()
            self._wakeup.clear()
            self._worker = threading.Thread(
                target=self._write_loop,
                name="miaw-live-recorder",
                daemon=True,
            )
            self._worker.start()

    def submit_frame(self, frame_bgr: np.ndarray) -> None:
        """Mengirim frame hasil olahan untuk direkam tanpa memblokir pemanggil."""
        normalized = normalize_bgr_uint8(frame_bgr)
        with self._lock:
            if self._stopped:
                return
            if not self._started:
                should_start = True
            else:
                should_start = False
        if should_start:
            self.start()

        now = time.perf_counter()
        with self._lock:
            if self._stopped or self._paused:
                return
            if self._active_segment_start is None and self._active_accumulated == 0.0:
                self._active_segment_start = now
            elif self._active_segment_start is None:
                self._active_segment_start = now
            self._pending_frame = normalized.copy()
            self._wakeup.set()

    def pause(self) -> None:
        """Menjeda perekaman dan membekukan hitungan durasi aktif."""
        now = time.perf_counter()
        with self._lock:
            if not self._started or self._stopped or self._paused:
                return
            if self._active_segment_start is not None:
                self._active_accumulated += max(0.0, now - self._active_segment_start)
                self._active_segment_start = None
            self._paused = True

    def resume(self) -> None:
        """Melanjutkan perekaman dari titik jeda."""
        now = time.perf_counter()
        with self._lock:
            if not self._started or self._stopped or not self._paused:
                return
            self._paused = False
            if self._latest_frame is not None or self._pending_frame is not None:
                self._active_segment_start = now
            self._wakeup.set()

    def _active_elapsed_unlocked(self, now: float) -> float:
        total = self._active_accumulated
        if not self._paused and self._active_segment_start is not None:
            total += max(0.0, now - self._active_segment_start)
        return total

    def stats(self) -> RecordingStats:
        """Mengembalikan snapshot statistik durasi, jumlah frame, dan ukuran file."""
        now = time.perf_counter()
        with self._lock:
            return RecordingStats(
                output_path=self._output_path,
                is_recording=self._started and not self._stopped,
                is_paused=self._paused,
                elapsed_seconds=self._active_elapsed_unlocked(now),
                frames_written=self._frames_written,
                bytes_written=self._bytes_written,
            )

    def _read_file_size(self) -> int:
        try:
            return int(self._output_path.stat().st_size) if self._output_path.exists() else 0
        except OSError:
            return 0

    def _write_loop(self) -> None:
        """Loop worker thread untuk menjaga laju tulis MP4 tetap sinkron waktu nyata."""
        interval = 1.0 / self._target_fps
        max_catchup = max(1, int(round(self._target_fps)))
        writer: cv2.VideoWriter | None = None
        try:
            while not self._stop_event.is_set():
                self._wakeup.wait(timeout=interval)
                self._wakeup.clear()

                with self._lock:
                    pending = self._pending_frame
                    self._pending_frame = None
                    paused = self._paused

                if pending is not None:
                    if writer is None:
                        h, w = pending.shape[:2]
                        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
                        writer = cv2.VideoWriter(
                            str(self._output_path), fourcc, self._target_fps, (w, h)
                        )
                        if writer is None or not writer.isOpened():
                            raise MediaError(
                                f"Gagal membuat file rekaman kamera: {self._output_path}"
                            )
                        with self._lock:
                            self._width = w
                            self._height = h
                    prepared = _prepare_output_frame(pending, self._width, self._height)
                    with self._lock:
                        self._latest_frame = prepared

                with self._lock:
                    frame_to_write = self._latest_frame
                    paused = self._paused
                    written = self._frames_written
                    elapsed = self._active_elapsed_unlocked(time.perf_counter())

                if writer is not None and frame_to_write is not None and not paused:
                    target_count = max(1, int(elapsed * self._target_fps) + 1)
                    needed = min(max_catchup, max(0, target_count - written))
                    for _ in range(needed):
                        writer.write(frame_to_write)
                    if needed > 0:
                        size_now = self._read_file_size()
                        with self._lock:
                            self._frames_written += needed
                            self._bytes_written = size_now

            # Pastikan frame terakhir sempat tertulis jika dihentikan segera setelah submit pertama.
            with self._lock:
                pending = self._pending_frame
                self._pending_frame = None
                written = self._frames_written
                paused = self._paused
            if pending is not None and not paused:
                if writer is None:
                    h, w = pending.shape[:2]
                    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
                    writer = cv2.VideoWriter(
                        str(self._output_path), fourcc, self._target_fps, (w, h)
                    )
                    if writer is None or not writer.isOpened():
                        raise MediaError(
                            f"Gagal membuat file rekaman kamera: {self._output_path}"
                        )
                    self._width = w
                    self._height = h
                if written == 0:
                    writer.write(_prepare_output_frame(pending, self._width, self._height))
                    with self._lock:
                        self._frames_written += 1
        except Exception as exc:  # noqa: BLE001 - diteruskan saat stop()
            with self._lock:
                self._error = exc
        finally:
            if writer is not None:
                writer.release()
            final_size = self._read_file_size()
            with self._lock:
                self._bytes_written = final_size

    def stop(self) -> RecordingStats:
        """Menghentikan perekaman secara bersih dan menutup file MP4."""
        now = time.perf_counter()
        with self._lock:
            if not self._started:
                self._stopped = True
                return RecordingStats(
                    output_path=self._output_path,
                    is_recording=False,
                    is_paused=False,
                    elapsed_seconds=0.0,
                    frames_written=0,
                    bytes_written=0,
                )
            if not self._stopped:
                if not self._paused and self._active_segment_start is not None:
                    self._active_accumulated += max(0.0, now - self._active_segment_start)
                    self._active_segment_start = None
                self._stopped = True
                self._stop_event.set()
                self._wakeup.set()
            worker = self._worker

        if worker is not None and worker.is_alive() and threading.current_thread() is not worker:
            worker.join(timeout=2.0)

        with self._lock:
            self._worker = None
            err = self._error
            stats = RecordingStats(
                output_path=self._output_path,
                is_recording=False,
                is_paused=self._paused,
                elapsed_seconds=self._active_accumulated,
                frames_written=self._frames_written,
                bytes_written=self._bytes_written,
            )
        if err is not None:
            if isinstance(err, MediaError):
                raise err
            raise MediaError(str(err) or err.__class__.__name__) from err
        return stats
