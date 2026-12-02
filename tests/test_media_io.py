"""Unit dan integration test untuk modul media-io (src/io/)."""

from __future__ import annotations

from pathlib import Path
import sys
import threading
import time

import cv2
import numpy as np
import pytest

from src.io import (
    CAMERA_MAX_PREVIEW_EDGE,
    PHOTO_MAX_PREVIEW_EDGE,
    VIDEO_MAX_PREVIEW_EDGE,
    CameraSource,
    LiveVideoRecorder,
    MediaController,
    MediaError,
    PhotoSource,
    RecordingStats,
    VideoSource,
    default_recording_path,
    export_image,
    export_video,
)


def _write_synthetic_png(path: Path, width: int = 1280, height: int = 720) -> np.ndarray:
    """Membuat file foto sintetis menggunakan cv2.imencode agar aman path spasi/Unicode."""
    path.parent.mkdir(parents=True, exist_ok=True)
    x = np.linspace(0, 255, width, dtype=np.uint8)
    y = np.linspace(0, 255, height, dtype=np.uint8)
    b = np.tile(x, (height, 1))
    g = np.tile(y[:, np.newaxis], (1, width))
    r = np.full((height, width), 110, dtype=np.uint8)
    frame = np.stack([b, g, r], axis=-1)
    ok, encoded = cv2.imencode(path.suffix, frame)
    assert ok
    path.write_bytes(encoded.tobytes())
    return frame


def _write_synthetic_mp4(
    path: Path,
    frame_count: int = 8,
    width: int = 800,
    height: int = 600,
    fps: float = 20.0,
) -> list[np.ndarray]:
    """Membuat video .mp4 sintetis dengan warna berbeda tiap frame."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(path), fourcc, fps, (width, height))
    assert writer.isOpened()
    frames: list[np.ndarray] = []
    try:
        for idx in range(frame_count):
            val = min(255, 20 + idx * 28)
            frame = np.zeros((height, width, 3), dtype=np.uint8)
            frame[:, :, 0] = val
            frame[:, :, 1] = 255 - val
            frame[:, :, 2] = 64
            writer.write(frame)
            frames.append(frame)
    finally:
        writer.release()
    return frames


class _MockCapture:
    """Tiruan cv2.VideoCapture untuk menguji CameraSource secara deterministik."""

    def __init__(
        self,
        *,
        opened: bool = True,
        frames: list[np.ndarray] | None = None,
        fps: float = 30.0,
    ) -> None:
        self._opened = opened
        self._frames = frames if frames is not None else []
        self._fps = fps
        self._cursor = 0
        self.released = False

    def isOpened(self) -> bool:
        return self._opened and not self.released

    def read(self) -> tuple[bool, np.ndarray | None]:
        if not self.isOpened() or not self._frames:
            return False, None
        frame = self._frames[self._cursor % len(self._frames)]
        self._cursor += 1
        return True, frame.copy()

    def get(self, prop_id: int) -> float:
        if prop_id == cv2.CAP_PROP_FPS:
            return self._fps
        return 0.0

    def release(self) -> None:
        self.released = True
        self._opened = False


def test_source_module_boundary_no_ui_imports() -> None:
    """Modul src.io tidak boleh mengimpor tkinter atau customtkinter."""
    assert "customtkinter" not in sys.modules
    assert "tkinter" not in sys.modules


def test_source_photo_explicit_open_and_context_manager(
    tmp_path: Path,
) -> None:
    """PhotoSource mendukung open()/read_latest()/info()/original_full_bgr serta context manager."""
    photo_path = tmp_path / "KULIAH Semester 5" / "citra uji_é.png"
    original = _write_synthetic_png(photo_path, width=1600, height=1000)

    source = PhotoSource(photo_path)
    assert source.source_type == "photo"
    assert source.read_latest() is None

    source.open()
    try:
        info = source.info()
        preview = source.read_latest()
        full = source.original_full_bgr

        assert info.source_type == "photo"
        assert info.label == photo_path.name
        assert (info.width, info.height) == (1600, 1000)
        assert info.total_frames == 1
        assert info.current_frame == 0

        assert full.shape == original.shape
        assert np.array_equal(full, original)
        assert preview is not None
        assert max(preview.shape[:2]) == PHOTO_MAX_PREVIEW_EDGE
        assert preview.shape == (600, 960, 3)
        assert preview.dtype == np.uint8
    finally:
        source.close()

    assert source.read_latest() is None
    with pytest.raises(MediaError):
        _ = source.original_full_bgr
    with pytest.raises(MediaError):
        source.get_latest_frame()

    with PhotoSource(photo_path) as ctx_source:
        assert ctx_source.is_open()
        assert ctx_source.read_latest() is not None


def test_source_photo_rejects_missing_unsupported_and_corrupt_files(
    tmp_path: Path,
) -> None:
    """PhotoSource melempar MediaError saat open() untuk file hilang, ekstensi salah, atau korup."""
    with pytest.raises(MediaError, match="tidak ditemukan"):
        PhotoSource(tmp_path / "tidak_ada.png").open()

    wrong_ext = tmp_path / "catatan.txt"
    wrong_ext.write_text("bukan gambar", encoding="utf-8")
    with pytest.raises(MediaError, match="tidak didukung"):
        PhotoSource(wrong_ext).open()

    corrupt_img = tmp_path / "rusak.jpg"
    corrupt_img.write_bytes(b"not-a-valid-jpeg-payload")
    with pytest.raises(MediaError, match="korup|gagal didekode"):
        PhotoSource(corrupt_img).open()


def test_source_video_file_controls_seek_play_pause_loop_and_cleanup(
    tmp_path: Path,
) -> None:
    """VideoSource mendukung open(), read_latest(), info(), is_playing, seek, play/pause, loop, dan close()."""
    video_path = tmp_path / "Folder Spasi" / "klip_uji.mp4"
    _write_synthetic_mp4(video_path, frame_count=8, width=1280, height=720, fps=24.0)

    baseline_threads = threading.active_count()
    video = VideoSource(video_path)
    assert video.source_type == "video_file"
    assert video.read_latest() is None
    assert video.is_playing is False

    video.open()
    try:
        info = video.info()
        assert info.source_type == "video_file"
        assert info.width == 1280
        assert info.height == 720
        assert info.total_frames == 8
        assert video.is_playing is False
        assert not video.loop

        preview = video.read_latest()
        full = video.get_full_frame()
        assert preview is not None
        assert max(preview.shape[:2]) <= VIDEO_MAX_PREVIEW_EDGE
        assert preview.shape[:2] == (405, 720)
        assert full.shape[:2] == (720, 1280)

        seeked = video.seek(5)
        assert seeked.shape[:2] == (405, 720)
        assert video.info().current_frame == 5

        seeked_clamped = video.seek(999)
        assert seeked_clamped.shape[:2] == (405, 720)
        assert video.info().current_frame == 7

        video.set_loop(True)
        assert video.loop is True

        assert video.toggle_play() is True
        assert video.is_playing is True
        time.sleep(0.15)
        assert video.toggle_play() is False
        assert video.is_playing is False
    finally:
        video.close()

    assert not video.is_open()
    assert video.read_latest() is None
    assert threading.active_count() <= baseline_threads + 1


def test_source_video_live_compat_defaults_autoplay_and_loop(tmp_path: Path) -> None:
    """VideoSource(path, live=True) mengaktifkan autoplay dan loop dengan source_type video_file."""
    video_path = tmp_path / "live_klip.mp4"
    _write_synthetic_mp4(video_path, frame_count=6, width=960, height=540, fps=30.0)

    live_video = VideoSource(video_path, live=True)
    assert live_video.source_type == "video_file"
    live_video.open()
    try:
        info = live_video.info()
        assert info.source_type == "video_file"
        assert live_video.is_playing is True
        assert live_video.loop is True

        time.sleep(0.25)
        frame = live_video.read_latest()
        assert frame is not None
        assert max(frame.shape[:2]) == VIDEO_MAX_PREVIEW_EDGE
        assert frame.shape[:2] == (405, 720)
    finally:
        live_video.close()


def test_source_video_rejects_invalid_or_corrupt_file(tmp_path: Path) -> None:
    """VideoSource melempar MediaError saat open() untuk file hilang, format salah, atau file korup."""
    with pytest.raises(MediaError, match="tidak ditemukan"):
        VideoSource(tmp_path / "hilang.mp4").open()

    bad_ext = tmp_path / "data.csv"
    bad_ext.write_text("a,b,c", encoding="utf-8")
    with pytest.raises(MediaError, match="tidak didukung"):
        VideoSource(bad_ext).open()

    corrupt_vid = tmp_path / "rusak.mp4"
    corrupt_vid.write_bytes(b"invalid-mp4-bytes")
    with pytest.raises(MediaError):
        VideoSource(corrupt_vid).open()


def test_source_camera_fallback_freeze_resume_and_release() -> None:
    """CameraSource menguji open(), read_latest(), info(), is_frozen, fallback CAP_DSHOW, dan release."""
    frame_a = np.full((900, 1200, 3), 30, dtype=np.uint8)
    frame_b = np.full((900, 1200, 3), 210, dtype=np.uint8)
    calls: list[tuple[int, int | None]] = []
    created_caps: list[_MockCapture] = []

    def mock_factory(index: int, backend: int | None = None) -> _MockCapture:
        calls.append((index, backend))
        if backend == cv2.CAP_DSHOW:
            cap = _MockCapture(opened=False)
        else:
            cap = _MockCapture(opened=True, frames=[frame_a, frame_b, frame_b])
        created_caps.append(cap)
        return cap

    cam = CameraSource(device_index=0, capture_factory=mock_factory)
    assert cam.source_type == "live_camera"
    assert cam.read_latest() is None
    assert cam.is_frozen is False

    cam.open()
    try:
        info = cam.info()
        assert info.source_type == "live_camera"
        assert (info.width, info.height) == (1200, 900)
        latest = cam.read_latest()
        assert latest is not None
        assert max(latest.shape[:2]) == CAMERA_MAX_PREVIEW_EDGE

        time.sleep(0.05)
        cam.freeze()
        assert cam.is_frozen is True
        frozen_sample = cam.read_latest()
        assert frozen_sample is not None
        time.sleep(0.03)
        assert np.array_equal(cam.read_latest(), frozen_sample)

        assert cam.toggle_freeze() is False
        assert cam.is_frozen is False
    finally:
        cam.close()

    assert cam.read_latest() is None
    assert calls[0][0] == 0
    assert all(cap.released for cap in created_caps)


def test_source_camera_errors_on_invalid_index_or_unavailable_device() -> None:
    """CameraSource melempar MediaError saat open() dengan indeks negatif, kamera mati, atau frame kosong."""
    with pytest.raises(MediaError, match="tidak valid"):
        CameraSource(device_index=-1).open()

    def closed_factory(index: int, backend: int | None = None) -> _MockCapture:
        return _MockCapture(opened=False)

    with pytest.raises(MediaError, match="tidak ditemukan|dipakai"):
        CameraSource(device_index=2, capture_factory=closed_factory).open()

    empty_cap = _MockCapture(opened=True, frames=[])

    def empty_frame_factory(index: int, backend: int | None = None) -> _MockCapture:
        return empty_cap

    with pytest.raises(MediaError, match="gagal mengambil frame"):
        CameraSource(device_index=0, capture_factory=empty_frame_factory).open()
    assert empty_cap.released is True


def test_source_controller_switches_all_4_modes_cleanly(tmp_path: Path) -> None:
    """MediaController menutup sumber lama setiap berpindah di antara 4 mode input."""
    photo_path = tmp_path / "foto.png"
    video_path = tmp_path / "video.mp4"
    _write_synthetic_png(photo_path, width=640, height=480)
    _write_synthetic_mp4(video_path, frame_count=4, width=640, height=480)

    cam_cap = _MockCapture(opened=True, frames=[np.full((480, 640, 3), 90, dtype=np.uint8)])
    rec_cap = _MockCapture(opened=True, frames=[np.full((480, 640, 3), 140, dtype=np.uint8)])
    controller = MediaController()
    assert controller.read_latest() is None

    try:
        p = controller.open_photo(photo_path)
        assert controller.info().source_type == "photo"
        assert controller.read_latest() is not None

        v = controller.open_video(video_path)
        assert not p.is_open()
        assert controller.info().source_type == "video_file"

        c = controller.open_camera(0, capture_factory=lambda idx, backend=None: cam_cap)
        assert not v.is_open()
        assert controller.info().source_type == "live_camera"

        rc = controller.open_camera_record(0, capture_factory=lambda idx, backend=None: rec_cap)
        assert not c.is_open()
        assert cam_cap.released is True
        assert controller.info().source_type == "live_camera_record"
        assert rc.read_latest() is not None
    finally:
        controller.close()

    assert controller.active_source is None
    assert controller.read_latest() is None
    assert not rc.is_open()
    assert rec_cap.released is True


def test_export_image_full_resolution_with_spaced_and_unicode_path(
    tmp_path: Path,
) -> None:
    """export_image menyimpan resolusi penuh pada path berspasi/Unicode dan terbaca lagi."""
    frame = np.zeros((1080, 1920, 3), dtype=np.uint8)
    frame[:, :, 0] = 45
    frame[:, :, 1] = 150
    frame[:, :, 2] = 225

    png_out = tmp_path / "Hasil Ekspor" / "keluaran_é.png"
    jpg_out = tmp_path / "Hasil Ekspor" / "keluaran_é.jpg"

    export_image(png_out, frame)
    export_image(jpg_out, frame)

    assert png_out.is_file()
    assert jpg_out.is_file()

    loaded_png = cv2.imdecode(np.fromfile(str(png_out), dtype=np.uint8), cv2.IMREAD_COLOR)
    assert loaded_png is not None
    assert loaded_png.shape == (1080, 1920, 3)
    assert np.array_equal(loaded_png, frame)

    with pytest.raises(MediaError, match="tidak didukung"):
        export_image(tmp_path / "hasil.gif", frame)

    with pytest.raises(MediaError):
        export_image(tmp_path / "kosong.png", np.array([], dtype=np.uint8))


def test_export_video_full_res_progress_and_readable_output(tmp_path: Path) -> None:
    """export_video memproses seluruh frame beresolusi penuh dan melaporkan progress."""
    in_path = tmp_path / "Folder Video" / "input_full.mp4"
    out_path = tmp_path / "Folder Output" / "output_negatif.mp4"
    source_frames = _write_synthetic_mp4(in_path, frame_count=6, width=1024, height=768, fps=25.0)

    seen_shapes: list[tuple[int, ...]] = []
    progress_log: list[tuple[int, int]] = []

    def invert_fn(frame: np.ndarray) -> np.ndarray:
        seen_shapes.append(frame.shape)
        return (255 - frame).astype(np.uint8)

    completed = export_video(
        in_path,
        out_path,
        invert_fn,
        on_progress=lambda done, total: progress_log.append((done, total)),
    )

    assert completed is True
    assert out_path.is_file()
    assert len(seen_shapes) == len(source_frames)
    assert all(shape == (768, 1024, 3) for shape in seen_shapes)
    assert progress_log[-1] == (6, 6)

    cap = cv2.VideoCapture(str(out_path))
    try:
        assert cap.isOpened()
        exported_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        out_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        out_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        ret, first_exported = cap.read()
        assert ret is True
        assert first_exported is not None
        assert (out_w, out_h) == (1024, 768)
        assert exported_count == len(source_frames)
        expected_first = (255 - source_frames[0]).astype(np.int16)
        diff = np.abs(first_exported.astype(np.int16) - expected_first)
        assert float(diff.mean()) < 12.0
    finally:
        cap.release()


def test_export_video_supports_cancellation_and_handles_missing_input(
    tmp_path: Path,
) -> None:
    """export_video berhenti lebih awal saat cancel_event diset dan menolak input hilang."""
    in_path = tmp_path / "sumber_cancel.mp4"
    out_path = tmp_path / "batal.mp4"
    _write_synthetic_mp4(in_path, frame_count=10, width=640, height=480, fps=24.0)

    cancel_event = threading.Event()
    calls = 0

    def cancel_after_two(frame: np.ndarray) -> np.ndarray:
        nonlocal calls
        calls += 1
        if calls >= 2:
            cancel_event.set()
        return frame

    completed = export_video(in_path, out_path, cancel_after_two, cancel_event=cancel_event)
    assert completed is False
    assert calls == 2

    with pytest.raises(MediaError, match="tidak ditemukan"):
        export_video(tmp_path / "tidak_ada.mp4", out_path, lambda f: f)


def test_export_default_recording_path_uses_miaw_citra_subfolder(tmp_path: Path) -> None:
    """default_recording_path membuat path MP4 unik di dalam <base>/miaw-citra/."""
    first = default_recording_path(tmp_path)
    assert first.parent == tmp_path / "miaw-citra"
    assert first.suffix == ".mp4"
    assert first.name.startswith("rekam_")

    first.parent.mkdir(parents=True, exist_ok=True)
    first.write_bytes(b"placeholder")
    second = default_recording_path(tmp_path)
    assert second != first
    assert second.parent == first.parent


def test_export_live_video_recorder_pacing_pause_and_readable_mp4(tmp_path: Path) -> None:
    """LiveVideoRecorder menjaga durasi sesuai waktu nyata dan menghasilkan MP4 valid."""
    out_path = tmp_path / "Videos" / "miaw-citra" / "auto_rekam.mp4"
    recorder = LiveVideoRecorder(out_path, target_fps=20.0)
    frame_a = np.full((360, 640, 3), 75, dtype=np.uint8)
    frame_b = np.full((360, 640, 3), 185, dtype=np.uint8)

    recorder.start()
    try:
        for idx in range(4):
            recorder.submit_frame(frame_a if idx % 2 == 0 else frame_b)
            time.sleep(0.08)

        recorder.pause()
        paused_stats = recorder.stats()
        assert paused_stats.is_paused is True
        time.sleep(0.15)
        recorder.submit_frame(frame_a)

        recorder.resume()
        recorder.submit_frame(frame_b)
        time.sleep(0.12)
    finally:
        final_stats = recorder.stop()

    assert isinstance(final_stats, RecordingStats)
    assert final_stats.is_recording is False
    assert out_path.is_file()
    assert final_stats.bytes_written > 0
    # Karena pacing 20 FPS selama ~0.44s aktif, jumlah frame lebih besar dari jumlah submit (5).
    assert final_stats.frames_written >= 6

    # Idempotent stop() aman dipanggil ulang.
    second_stats = recorder.stop()
    assert second_stats.frames_written == final_stats.frames_written

    cap = cv2.VideoCapture(str(out_path))
    try:
        assert cap.isOpened()
        out_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        out_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        out_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        ret, decoded = cap.read()
        assert ret is True
        assert decoded is not None
        assert (out_w, out_h) == (640, 360)
        assert out_frames == final_stats.frames_written
    finally:
        cap.release()
