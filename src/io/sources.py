"""Manajemen 4 sumber media (Foto, Video, Live Kamera, Rekam Kamera) untuk miaw-citra."""

from __future__ import annotations

from dataclasses import dataclass
import math
import os
from pathlib import Path
import threading
import time
from typing import Any, Callable, Literal, Protocol

import cv2
import numpy as np

SourceType = Literal["photo", "video_file", "live_camera", "live_camera_record"]

SUPPORTED_PHOTO_EXTENSIONS: tuple[str, ...] = (".jpg", ".jpeg", ".png", ".bmp", ".webp")
SUPPORTED_VIDEO_EXTENSIONS: tuple[str, ...] = (".mp4", ".avi", ".mkv", ".mov")

PHOTO_MAX_PREVIEW_EDGE = 960
VIDEO_MAX_PREVIEW_EDGE = 720
CAMERA_MAX_PREVIEW_EDGE = 720
THREAD_JOIN_TIMEOUT_SEC = 1.5
_DEFAULT_FPS = 30.0


@dataclass(frozen=True)
class MediaInfo:
    """Metadata ringkas dari sumber media yang sedang aktif."""

    source_type: SourceType
    label: str
    width: int
    height: int
    fps: float
    total_frames: int
    current_frame: int


class MediaError(Exception):
    """Error terstruktur untuk kegagalan akses file atau kamera."""


class MediaSource(Protocol):
    """Protokol umum untuk seluruh sumber media pada modul media-io."""

    source_type: SourceType

    def open(self) -> None:
        """Membuka sumber media dan menyiapkan pembacaan frame."""
        ...

    def read_latest(self) -> np.ndarray | None:
        """Mengembalikan frame preview BGR uint8 terbaru atau None jika belum tersedia."""
        ...

    def info(self) -> MediaInfo:
        """Mengembalikan metadata MediaInfo sumber saat ini."""
        ...

    def is_open(self) -> bool:
        """Menunjukkan apakah sumber media masih terbuka."""
        ...

    def close(self) -> None:
        """Menutup sumber media dan melepaskan seluruh resource."""
        ...


def _to_uint8(array: np.ndarray) -> np.ndarray:
    """Mengonversi array numerik ke uint8 secara aman dengan clipping [0, 255]."""
    if array.dtype == np.uint8:
        return array
    return np.clip(array, 0, 255).astype(np.uint8)


def normalize_bgr_uint8(frame: np.ndarray) -> np.ndarray:
    """Memvalidasi dan menormalkan frame menjadi BGR uint8 3-channel."""
    if frame is None or not isinstance(frame, np.ndarray) or frame.size == 0:
        raise MediaError("Frame citra kosong atau tidak valid.")

    if frame.ndim == 2:
        return cv2.cvtColor(_to_uint8(frame), cv2.COLOR_GRAY2BGR)

    if frame.ndim == 3:
        channels = frame.shape[2]
        if channels == 3:
            return _to_uint8(frame)
        if channels == 4:
            return cv2.cvtColor(_to_uint8(frame), cv2.COLOR_BGRA2BGR)

    raise MediaError(f"Format dimensi frame tidak didukung: {frame.shape}.")


def scale_preview_frame(frame_bgr: np.ndarray, max_edge: int) -> np.ndarray:
    """Melakukan downscale proporsional jika sisi terpanjang melebihi max_edge."""
    normalized = normalize_bgr_uint8(frame_bgr)
    if max_edge <= 0:
        raise MediaError("Batas sisi preview harus bernilai positif.")

    height, width = normalized.shape[:2]
    longest = max(height, width)
    if longest <= max_edge:
        return normalized.copy()

    scale = max_edge / float(longest)
    new_width = max(1, int(round(width * scale)))
    new_height = max(1, int(round(height * scale)))
    return cv2.resize(normalized, (new_width, new_height), interpolation=cv2.INTER_AREA)


def _sanitize_fps(raw_fps: float) -> float:
    """Menjaga nilai FPS tetap valid dan positif."""
    if raw_fps is None or not math.isfinite(raw_fps) or raw_fps <= 0.0:
        return _DEFAULT_FPS
    return float(raw_fps)


class PhotoSource:
    """Sumber media untuk satu file foto lokal."""

    source_type: SourceType = "photo"

    def __init__(
        self,
        path: str | Path,
        max_preview_edge: int = PHOTO_MAX_PREVIEW_EDGE,
    ) -> None:
        """Menyiapkan path foto lokal sebelum dibuka lewat open()."""
        self._path = Path(path)
        self._max_preview_edge = max_preview_edge
        self._full_frame: np.ndarray | None = None
        self._preview_frame: np.ndarray | None = None
        self._width = 0
        self._height = 0
        self._opened = False

    @property
    def path(self) -> Path:
        """Mengembalikan path file foto sumber."""
        return self._path

    @property
    def original_full_bgr(self) -> np.ndarray:
        """Mengembalikan salinan frame asli beresolusi penuh untuk kebutuhan ekspor."""
        if not self._opened or self._full_frame is None:
            raise MediaError("Sumber foto belum dibuka atau sudah ditutup.")
        return self._full_frame.copy()

    def open(self) -> None:
        """Membaca foto dari disk secara aman terhadap path berspasi atau Unicode."""
        if self._opened:
            return

        if not self._path.is_file():
            raise MediaError(f"File foto tidak ditemukan: {self._path}")

        ext = self._path.suffix.lower()
        if ext not in SUPPORTED_PHOTO_EXTENSIONS:
            supported = ", ".join(SUPPORTED_PHOTO_EXTENSIONS)
            raise MediaError(
                f"Format foto '{ext or 'tanpa ekstensi'}' tidak didukung. Gunakan: {supported}."
            )

        try:
            raw_bytes = np.fromfile(str(self._path), dtype=np.uint8)
        except OSError as exc:
            raise MediaError(f"Gagal membaca file foto '{self._path}': {exc}") from exc

        if raw_bytes.size == 0:
            raise MediaError(f"File foto kosong atau tidak dapat dibaca: {self._path}")

        decoded = cv2.imdecode(raw_bytes, cv2.IMREAD_COLOR)
        if decoded is None or decoded.size == 0:
            raise MediaError(f"File foto korup atau gagal didekode: {self._path}")

        full_frame = normalize_bgr_uint8(decoded)
        preview_frame = scale_preview_frame(full_frame, self._max_preview_edge)
        self._full_frame = full_frame
        self._preview_frame = preview_frame
        self._height, self._width = full_frame.shape[:2]
        self._opened = True

    def is_open(self) -> bool:
        """Mengembalikan True selama sumber foto sedang terbuka."""
        return self._opened

    def read_latest(self) -> np.ndarray | None:
        """Mengembalikan salinan frame preview BGR uint8 atau None jika belum dibuka."""
        if not self._opened or self._preview_frame is None:
            return None
        return self._preview_frame.copy()

    def get_latest_frame(self) -> np.ndarray:
        """Mengembalikan salinan frame preview BGR uint8 atau melempar MediaError."""
        frame = self.read_latest()
        if frame is None:
            raise MediaError("Sumber foto belum dibuka atau sudah ditutup.")
        return frame

    def get_full_frame(self) -> np.ndarray:
        """Mengembalikan salinan frame asli beresolusi penuh."""
        return self.original_full_bgr

    def info(self) -> MediaInfo:
        """Mengembalikan metadata foto yang sedang dimuat."""
        return MediaInfo(
            source_type=self.source_type,
            label=self._path.name,
            width=self._width,
            height=self._height,
            fps=0.0,
            total_frames=1,
            current_frame=0,
        )

    def get_info(self) -> MediaInfo:
        """Alias kompatibilitas untuk info()."""
        return self.info()

    def close(self) -> None:
        """Membebaskan referensi frame foto dari memori."""
        self._opened = False
        self._full_frame = None
        self._preview_frame = None

    def __enter__(self) -> PhotoSource:
        if not self._opened:
            self.open()
        return self

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> None:
        self.close()


class VideoSource:
    """Sumber media untuk mode Upload Video (video_file)."""

    def __init__(
        self,
        path: str | Path,
        live: bool = False,
        *,
        live_mode: bool | None = None,
        loop: bool | None = None,
        auto_play: bool | None = None,
        max_preview_edge: int = VIDEO_MAX_PREVIEW_EDGE,
    ) -> None:
        """Menyiapkan konfigurasi VideoSource sebelum dibuka lewat open()."""
        effective_live = bool(live if live_mode is None else live_mode)
        self._path = Path(path)
        self._source_type: SourceType = "video_file"
        self._default_loop = True if loop is None and effective_live else bool(loop)
        self._default_auto_play = (
            True if auto_play is None and effective_live else bool(auto_play)
        )
        self._max_preview_edge = max_preview_edge

        self._loop = self._default_loop
        self._cap: cv2.VideoCapture | None = None
        self._width = 0
        self._height = 0
        self._fps = _DEFAULT_FPS
        self._total_frames = 0
        self._current_frame = 0
        self._latest_full_frame: np.ndarray | None = None
        self._latest_preview_frame: np.ndarray | None = None

        self._lock = threading.Lock()
        self._cap_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._play_event = threading.Event()
        self._worker: threading.Thread | None = None
        self._opened = False

    @property
    def source_type(self) -> SourceType:
        """Mengembalikan tipe sumber ('video_file' atau 'live_video')."""
        return self._source_type

    @property
    def path(self) -> Path:
        """Mengembalikan path file video sumber."""
        return self._path

    @property
    def loop(self) -> bool:
        """Menunjukkan apakah mode putar ulang (loop) aktif."""
        with self._lock:
            return self._loop

    @property
    def is_playing(self) -> bool:
        """Mengembalikan True jika video sedang dalam status play."""
        return self._opened and self._play_event.is_set()

    def open(self) -> None:
        """Membuka capture file video lokal dan memulai worker thread pembaca frame."""
        if self._opened:
            return

        if not self._path.is_file():
            raise MediaError(f"File video tidak ditemukan: {self._path}")

        ext = self._path.suffix.lower()
        if ext not in SUPPORTED_VIDEO_EXTENSIONS:
            supported = ", ".join(SUPPORTED_VIDEO_EXTENSIONS)
            raise MediaError(
                f"Format video '{ext or 'tanpa ekstensi'}' tidak didukung. Gunakan: {supported}."
            )

        cap = cv2.VideoCapture(str(self._path))
        if cap is None or not cap.isOpened():
            if cap is not None:
                cap.release()
            raise MediaError(f"Gagal membuka file video: {self._path}")

        ret, first_frame = cap.read()
        if not ret or first_frame is None or first_frame.size == 0:
            cap.release()
            raise MediaError(
                f"Video tidak memiliki frame yang dapat didekode atau file korup: {self._path}"
            )

        normalized_first = normalize_bgr_uint8(first_frame)
        height, width = normalized_first.shape[:2]
        fps = _sanitize_fps(float(cap.get(cv2.CAP_PROP_FPS)))
        raw_total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        total_frames = max(1, raw_total)

        self._cap = cap
        self._width = width
        self._height = height
        self._fps = fps
        self._total_frames = total_frames
        self._current_frame = 0
        self._latest_full_frame = normalized_first
        self._latest_preview_frame = scale_preview_frame(
            normalized_first, self._max_preview_edge
        )
        self._loop = self._default_loop

        self._stop_event = threading.Event()
        self._play_event = threading.Event()
        if self._default_auto_play:
            self._play_event.set()

        self._opened = True
        self._worker = threading.Thread(
            target=self._read_loop,
            name=f"miaw-video-{self._source_type}",
            daemon=True,
        )
        self._worker.start()

    def set_loop(self, enabled: bool) -> None:
        """Mengaktifkan atau menonaktifkan mode loop video."""
        with self._lock:
            self._loop = bool(enabled)

    def is_open(self) -> bool:
        """Mengembalikan True selama VideoSource sedang aktif."""
        return self._opened

    def play(self) -> None:
        """Memulai atau melanjutkan pemutaran frame video."""
        if not self._opened:
            raise MediaError("Sumber video belum dibuka atau sudah ditutup.")
        self._play_event.set()

    def pause(self) -> None:
        """Menjeda pemutaran frame video."""
        self._play_event.clear()

    def toggle_play(self) -> bool:
        """Mengubah status play/pause dan mengembalikan status play terbaru."""
        if self.is_playing:
            self.pause()
            return False
        self.play()
        return True

    def seek(self, frame_idx: int) -> np.ndarray:
        """Melompat ke indeks frame tertentu secara aman dan mengembalikan frame preview."""
        if not self._opened:
            raise MediaError("Sumber video belum dibuka atau sudah ditutup.")

        clamped_idx = max(0, min(int(frame_idx), self._total_frames - 1))
        with self._cap_lock:
            if not self._opened or self._cap is None or not self._cap.isOpened():
                raise MediaError("Sumber video sudah ditutup.")
            self._cap.set(cv2.CAP_PROP_POS_FRAMES, clamped_idx)
            ret, frame = self._cap.read()
            if not ret or frame is None or frame.size == 0:
                raise MediaError(
                    f"Gagal melakukan seek ke frame {clamped_idx} pada '{self._path.name}'."
                )

        normalized = normalize_bgr_uint8(frame)
        preview = scale_preview_frame(normalized, self._max_preview_edge)
        with self._lock:
            self._latest_full_frame = normalized
            self._latest_preview_frame = preview
            self._current_frame = clamped_idx
        return preview.copy()

    def read_latest(self) -> np.ndarray | None:
        """Mengembalikan salinan frame preview terbaru atau None jika belum dibuka."""
        if not self._opened:
            return None
        with self._lock:
            if self._latest_preview_frame is None:
                return None
            return self._latest_preview_frame.copy()

    def get_latest_frame(self) -> np.ndarray:
        """Mengembalikan salinan frame preview BGR uint8 terbaru."""
        frame = self.read_latest()
        if frame is None:
            raise MediaError("Sumber video belum dibuka atau sudah ditutup.")
        return frame

    def get_full_frame(self) -> np.ndarray:
        """Mengembalikan salinan frame resolusi asli BGR uint8 terbaru."""
        if not self._opened:
            raise MediaError("Sumber video belum dibuka atau sudah ditutup.")
        with self._lock:
            if self._latest_full_frame is None:
                raise MediaError("Frame video belum tersedia.")
            return self._latest_full_frame.copy()

    def info(self) -> MediaInfo:
        """Mengembalikan metadata MediaInfo video saat ini."""
        with self._lock:
            current_frame = self._current_frame
        return MediaInfo(
            source_type=self._source_type,
            label=self._path.name,
            width=self._width,
            height=self._height,
            fps=self._fps,
            total_frames=self._total_frames,
            current_frame=current_frame,
        )

    def get_info(self) -> MediaInfo:
        """Alias kompatibilitas untuk info()."""
        return self.info()

    def _read_loop(self) -> None:
        """Loop worker thread untuk membaca frame video sesuai interval FPS."""
        frame_interval = 1.0 / self._fps
        while not self._stop_event.is_set():
            if not self._play_event.wait(timeout=0.05):
                continue
            if self._stop_event.is_set():
                break

            tick_start = time.perf_counter()
            frame: np.ndarray | None = None
            next_index: int | None = None

            with self._cap_lock:
                if self._stop_event.is_set() or self._cap is None or not self._cap.isOpened():
                    break
                ret, raw_frame = self._cap.read()
                if ret and raw_frame is not None and raw_frame.size > 0:
                    frame = raw_frame
                    pos_frames = int(self._cap.get(cv2.CAP_PROP_POS_FRAMES) or 0)
                    next_index = max(0, min(pos_frames - 1, self._total_frames - 1))
                else:
                    with self._lock:
                        should_loop = self._loop
                    if should_loop:
                        self._cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        ret_loop, loop_frame = self._cap.read()
                        if ret_loop and loop_frame is not None and loop_frame.size > 0:
                            frame = loop_frame
                            next_index = 0
                        else:
                            self._play_event.clear()
                    else:
                        self._play_event.clear()

            if frame is not None and next_index is not None:
                normalized = normalize_bgr_uint8(frame)
                preview = scale_preview_frame(normalized, self._max_preview_edge)
                with self._lock:
                    self._latest_full_frame = normalized
                    self._latest_preview_frame = preview
                    self._current_frame = next_index

            elapsed = time.perf_counter() - tick_start
            remaining = frame_interval - elapsed
            if remaining > 0.0:
                self._stop_event.wait(remaining)

    def close(self) -> None:
        """Menghentikan worker thread dan melepaskan cv2.VideoCapture."""
        if not self._opened:
            return
        self._opened = False
        self._stop_event.set()
        self._play_event.set()
        if (
            self._worker is not None
            and self._worker.is_alive()
            and threading.current_thread() is not self._worker
        ):
            self._worker.join(timeout=THREAD_JOIN_TIMEOUT_SEC)
        self._worker = None
        with self._cap_lock:
            if self._cap is not None:
                self._cap.release()
                self._cap = None

    def __enter__(self) -> VideoSource:
        if not self._opened:
            self.open()
        return self

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> None:
        self.close()


class CameraSource:
    """Sumber media untuk Live Kamera dan Rekam Kamera Otomatis."""

    def __init__(
        self,
        device_index: int = 0,
        max_preview_edge: int = CAMERA_MAX_PREVIEW_EDGE,
        capture_factory: Callable[..., Any] | None = None,
        source_type: SourceType = "live_camera",
    ) -> None:
        """Menyiapkan konfigurasi perangkat kamera sebelum dibuka lewat open()."""
        if source_type not in ("live_camera", "live_camera_record"):
            raise MediaError(f"Tipe sumber kamera tidak didukung: {source_type}")
        self._source_type: SourceType = source_type
        self._device_index = int(device_index)
        self._max_preview_edge = max_preview_edge
        self._factory = cv2.VideoCapture if capture_factory is None else capture_factory

        self._cap: Any = None
        self._width = 0
        self._height = 0
        self._fps = _DEFAULT_FPS
        self._frame_counter = 0

        self._latest_full_frame: np.ndarray | None = None
        self._latest_preview_frame: np.ndarray | None = None
        self._frozen = False
        self._frozen_full_frame: np.ndarray | None = None
        self._frozen_preview_frame: np.ndarray | None = None

        self._lock = threading.Lock()
        self._cap_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._worker: threading.Thread | None = None
        self._opened = False

    def open(self) -> None:
        """Membuka perangkat kamera berdasarkan indeks dan memulai worker thread."""
        if self._opened:
            return

        if self._device_index < 0:
            raise MediaError(
                f"Indeks kamera tidak valid: {self._device_index}. Harus >= 0."
            )

        cap = self._open_capture(self._factory, self._device_index)
        if cap is None or not cap.isOpened():
            if cap is not None:
                cap.release()
            raise MediaError(
                f"Kamera indeks {self._device_index} tidak ditemukan atau sedang dipakai aplikasi lain."
            )

        ret, first_frame = cap.read()
        if not ret or first_frame is None or first_frame.size == 0:
            cap.release()
            raise MediaError(
                f"Kamera indeks {self._device_index} terbuka, tetapi gagal mengambil frame awal."
            )

        normalized_first = normalize_bgr_uint8(first_frame)
        height, width = normalized_first.shape[:2]
        fps = _sanitize_fps(float(cap.get(cv2.CAP_PROP_FPS)))

        self._cap = cap
        self._width = width
        self._height = height
        self._fps = fps
        self._frame_counter = 1
        self._latest_full_frame = normalized_first
        self._latest_preview_frame = scale_preview_frame(
            normalized_first, self._max_preview_edge
        )
        self._frozen = False
        self._frozen_full_frame = None
        self._frozen_preview_frame = None

        self._stop_event = threading.Event()
        self._opened = True
        self._worker = threading.Thread(
            target=self._capture_loop,
            name=f"miaw-camera-{self._device_index}",
            daemon=True,
        )
        self._worker.start()

    @staticmethod
    def _open_capture(factory: Callable[..., Any], device_index: int) -> Any:
        """Membuka capture dengan prioritas CAP_DSHOW di Windows lalu fallback default."""
        if os.name == "nt":
            try:
                cap_dshow = factory(device_index, cv2.CAP_DSHOW)
                if cap_dshow is not None and cap_dshow.isOpened():
                    return cap_dshow
                if cap_dshow is not None:
                    cap_dshow.release()
            except TypeError:
                pass
        return factory(device_index)

    @property
    def source_type(self) -> SourceType:
        """Mengembalikan tipe sumber ('live_camera' atau 'live_camera_record')."""
        return self._source_type

    @property
    def device_index(self) -> int:
        """Mengembalikan indeks kamera yang dibuka."""
        return self._device_index

    @property
    def is_frozen(self) -> bool:
        """Mengembalikan True jika tampilan kamera sedang di-freeze."""
        with self._lock:
            return self._frozen

    def is_open(self) -> bool:
        """Mengembalikan True selama CameraSource masih aktif."""
        return self._opened

    def freeze(self) -> None:
        """Membekukan frame kamera terakhir untuk inspeksi detail."""
        if not self._opened:
            raise MediaError("Sumber kamera belum dibuka atau sudah ditutup.")
        with self._lock:
            if not self._frozen and self._latest_full_frame is not None and self._latest_preview_frame is not None:
                self._frozen = True
                self._frozen_full_frame = self._latest_full_frame.copy()
                self._frozen_preview_frame = self._latest_preview_frame.copy()

    def resume(self) -> None:
        """Melanjutkan pembaruan frame live dari kamera."""
        if not self._opened:
            raise MediaError("Sumber kamera belum dibuka atau sudah ditutup.")
        with self._lock:
            self._frozen = False
            self._frozen_full_frame = None
            self._frozen_preview_frame = None

    def toggle_freeze(self) -> bool:
        """Mengubah status freeze/resume dan mengembalikan status freeze terbaru."""
        if self.is_frozen:
            self.resume()
            return False
        self.freeze()
        return True

    def read_latest(self) -> np.ndarray | None:
        """Mengembalikan frame preview terbaru (atau frame beku) atau None jika belum dibuka."""
        if not self._opened:
            return None
        with self._lock:
            if self._frozen and self._frozen_preview_frame is not None:
                return self._frozen_preview_frame.copy()
            if self._latest_preview_frame is None:
                return None
            return self._latest_preview_frame.copy()

    def get_latest_frame(self) -> np.ndarray:
        """Mengembalikan frame preview terbaru (atau frame beku saat mode Freeze)."""
        frame = self.read_latest()
        if frame is None:
            raise MediaError("Sumber kamera belum dibuka atau sudah ditutup.")
        return frame

    def get_full_frame(self) -> np.ndarray:
        """Mengembalikan frame resolusi penuh terbaru (atau frame beku saat mode Freeze)."""
        if not self._opened:
            raise MediaError("Sumber kamera belum dibuka atau sudah ditutup.")
        with self._lock:
            if self._frozen and self._frozen_full_frame is not None:
                return self._frozen_full_frame.copy()
            if self._latest_full_frame is None:
                raise MediaError("Frame kamera belum tersedia.")
            return self._latest_full_frame.copy()

    def info(self) -> MediaInfo:
        """Mengembalikan metadata MediaInfo kamera saat ini."""
        with self._lock:
            current_frame = self._frame_counter
        return MediaInfo(
            source_type=self.source_type,
            label=f"Kamera {self._device_index}",
            width=self._width,
            height=self._height,
            fps=self._fps,
            total_frames=0,
            current_frame=current_frame,
        )

    def get_info(self) -> MediaInfo:
        """Alias kompatibilitas untuk info()."""
        return self.info()

    def _capture_loop(self) -> None:
        """Membaca frame terbaru secara kontinyu tanpa menumpuk antrean frame lama."""
        while not self._stop_event.is_set():
            with self._cap_lock:
                if self._stop_event.is_set() or self._cap is None or not self._cap.isOpened():
                    break
                ret, raw_frame = self._cap.read()

            if ret and raw_frame is not None and raw_frame.size > 0:
                normalized = normalize_bgr_uint8(raw_frame)
                preview = scale_preview_frame(normalized, self._max_preview_edge)
                with self._lock:
                    self._latest_full_frame = normalized
                    self._latest_preview_frame = preview
                    self._frame_counter += 1
            self._stop_event.wait(0.005)

    def close(self) -> None:
        """Menghentikan worker thread dan melepaskan kamera agar lampu webcam mati."""
        if not self._opened:
            return
        self._opened = False
        self._stop_event.set()
        if (
            self._worker is not None
            and self._worker.is_alive()
            and threading.current_thread() is not self._worker
        ):
            self._worker.join(timeout=THREAD_JOIN_TIMEOUT_SEC)
        self._worker = None
        with self._cap_lock:
            if self._cap is not None:
                self._cap.release()
                self._cap = None

    def __enter__(self) -> CameraSource:
        if not self._opened:
            self.open()
        return self

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> None:
        self.close()


class MediaController:
    """Pengontrol siklus hidup aktif agar perpindahan antar 4 mode input selalu bersih."""

    def __init__(self) -> None:
        """Menginisialisasi controller dalam kondisi kosong tanpa sumber aktif."""
        self._active_source: PhotoSource | VideoSource | CameraSource | None = None

    @property
    def active_source(self) -> PhotoSource | VideoSource | CameraSource | None:
        """Mengembalikan instance sumber media yang sedang aktif atau None."""
        return self._active_source

    def open_photo(
        self,
        path: str | Path,
        max_preview_edge: int = PHOTO_MAX_PREVIEW_EDGE,
    ) -> PhotoSource:
        """Menutup sumber sebelumnya lalu membuka mode Upload Foto."""
        self.close()
        source = PhotoSource(path, max_preview_edge=max_preview_edge)
        source.open()
        self._active_source = source
        return source

    def open_video(
        self,
        path: str | Path,
        *,
        loop: bool = False,
        auto_play: bool = False,
        max_preview_edge: int = VIDEO_MAX_PREVIEW_EDGE,
    ) -> VideoSource:
        """Menutup sumber sebelumnya lalu membuka mode Upload Video."""
        self.close()
        source = VideoSource(
            path,
            live=False,
            loop=loop,
            auto_play=auto_play,
            max_preview_edge=max_preview_edge,
        )
        source.open()
        self._active_source = source
        return source

    def open_camera_record(
        self,
        device_index: int = 0,
        *,
        max_preview_edge: int = CAMERA_MAX_PREVIEW_EDGE,
        capture_factory: Callable[..., Any] | None = None,
    ) -> CameraSource:
        """Menutup sumber sebelumnya lalu membuka mode Rekam Kamera otomatis."""
        self.close()
        source = CameraSource(
            device_index=device_index,
            max_preview_edge=max_preview_edge,
            capture_factory=capture_factory,
            source_type="live_camera_record",
        )
        source.open()
        self._active_source = source
        return source

    def open_camera(
        self,
        device_index: int = 0,
        *,
        max_preview_edge: int = CAMERA_MAX_PREVIEW_EDGE,
        capture_factory: Callable[..., Any] | None = None,
    ) -> CameraSource:
        """Menutup sumber sebelumnya lalu membuka mode Live Kamera."""
        self.close()
        source = CameraSource(
            device_index=device_index,
            max_preview_edge=max_preview_edge,
            capture_factory=capture_factory,
            source_type="live_camera",
        )
        source.open()
        self._active_source = source
        return source

    def _require_source(self) -> PhotoSource | VideoSource | CameraSource:
        """Memastikan ada sumber media aktif sebelum aksi dilakukan."""
        if self._active_source is None or not self._active_source.is_open():
            raise MediaError("Belum ada sumber media yang aktif.")
        return self._active_source

    def read_latest(self) -> np.ndarray | None:
        """Mengembalikan frame preview terbaru dari sumber aktif atau None jika kosong."""
        if self._active_source is None or not self._active_source.is_open():
            return None
        return self._active_source.read_latest()

    def get_latest_frame(self) -> np.ndarray:
        """Mengembalikan frame preview terbaru dari sumber aktif."""
        return self._require_source().get_latest_frame()

    def get_full_frame(self) -> np.ndarray:
        """Mengembalikan frame resolusi penuh terbaru dari sumber aktif."""
        return self._require_source().get_full_frame()

    def info(self) -> MediaInfo:
        """Mengembalikan metadata MediaInfo dari sumber aktif."""
        return self._require_source().info()

    def get_info(self) -> MediaInfo:
        """Alias kompatibilitas untuk info()."""
        return self.info()

    def play(self) -> None:
        """Memulai pemutaran jika sumber aktif adalah VideoSource."""
        source = self._require_source()
        if not isinstance(source, VideoSource):
            raise MediaError("Kontrol play hanya tersedia pada mode video.")
        source.play()

    def pause(self) -> None:
        """Menjeda pemutaran jika sumber aktif adalah VideoSource."""
        source = self._require_source()
        if not isinstance(source, VideoSource):
            raise MediaError("Kontrol pause hanya tersedia pada mode video.")
        source.pause()

    def toggle_play(self) -> bool:
        """Mengubah play/pause pada VideoSource aktif."""
        source = self._require_source()
        if not isinstance(source, VideoSource):
            raise MediaError("Kontrol play/pause hanya tersedia pada mode video.")
        return source.toggle_play()

    def seek(self, frame_idx: int) -> np.ndarray:
        """Melompat ke indeks frame tertentu pada VideoSource aktif."""
        source = self._require_source()
        if not isinstance(source, VideoSource):
            raise MediaError("Kontrol seek hanya tersedia pada mode video.")
        return source.seek(frame_idx)

    def set_loop(self, enabled: bool) -> None:
        """Mengatur loop pada VideoSource aktif."""
        source = self._require_source()
        if not isinstance(source, VideoSource):
            raise MediaError("Kontrol loop hanya tersedia pada mode video.")
        source.set_loop(enabled)

    def freeze(self) -> None:
        """Membekukan frame pada CameraSource aktif."""
        source = self._require_source()
        if not isinstance(source, CameraSource):
            raise MediaError("Kontrol freeze hanya tersedia pada mode live kamera.")
        source.freeze()

    def resume(self) -> None:
        """Melanjutkan live stream pada CameraSource aktif."""
        source = self._require_source()
        if not isinstance(source, CameraSource):
            raise MediaError("Kontrol resume hanya tersedia pada mode live kamera.")
        source.resume()

    def toggle_freeze(self) -> bool:
        """Mengubah status freeze/resume pada CameraSource aktif."""
        source = self._require_source()
        if not isinstance(source, CameraSource):
            raise MediaError("Kontrol freeze hanya tersedia pada mode live kamera.")
        return source.toggle_freeze()

    def close(self) -> None:
        """Menutup sumber media aktif jika ada."""
        if self._active_source is not None:
            try:
                self._active_source.close()
            finally:
                self._active_source = None
