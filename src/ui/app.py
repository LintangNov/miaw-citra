"""Window utama miaw-citra: menyatukan media-io, image-engine, histogram, dan panel UI.

Semua akses widget terjadi di main thread. Thread latar (buka sumber, export) hanya
menulis ke dict status yang dibaca loop `after()`.
"""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Callable
from pathlib import Path
from tkinter import filedialog
from typing import Any

import customtkinter as ctk
import numpy as np

from src.engine.base import ensure_uint8_bgr
from src.engine.pipeline import PipelineEngine
from src.ui import theme
from src.ui.control_rail import Inspector, MethodSidebar
from src.ui.filedrop import enable_file_drop
from src.ui.histogram_dock import HistogramDock
from src.ui.viewport import CanvasArea, InputKind, StatusBar, TopBar
from src.ui.widgets import SplitSash, scaling_of

TICK_MS = 16
PHOTO_TYPES = [("Gambar", "*.jpg *.jpeg *.png *.bmp *.webp")]
VIDEO_TYPES = [("Video", "*.mp4 *.avi *.mkv *.mov")]
VIDEO_KINDS = ("video_file",)
CAMERA_KINDS = ("live_camera", "live_camera_record")
PHOTO_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
VIDEO_EXTENSIONS = {".mp4", ".avi", ".mkv", ".mov"}


def _flag(source: Any, name: str) -> bool:
    """Membaca status sumber yang bisa berupa property (`is_playing`) atau method (`is_frozen()`)."""
    value = getattr(source, name)
    return bool(value() if callable(value) else value)


class MiawCitraApp(ctk.CTk):
    """Window utama: top bar, sidebar metode, kanvas + histogram, inspector, status bar."""

    def __init__(self) -> None:
        theme.apply_theme()
        super().__init__(fg_color=theme.BG_WINDOW)
        self.title("miaw-citra")
        self.minsize(1024, 680)
        self._fit_window(1280, 800)

        self.engine = PipelineEngine()
        self._source: Any = None
        self._kind: InputKind = "photo"
        self._drops: list[str] = []
        self._last_request: tuple[InputKind, str | None] | None = None
        self._loading: dict[str, Any] | None = None
        self._export: dict[str, Any] | None = None
        self._recorder: Any = None
        self._last_record_stats: Any = None
        self._loop = False
        self._sidebar_width = theme.SIDEBAR_WIDTH
        self._inspector_width = theme.INSPECTOR_WIDTH
        self._drag_start_sidebar = theme.SIDEBAR_WIDTH
        self._drag_start_inspector = theme.INSPECTOR_WIDTH
        self._raw: np.ndarray | None = None
        self._dirty = False
        self._frame_key: int | None = None
        self._force_pull = False
        self._process_error: str | None = None
        self._banner_error = False
        self._frames_rendered = 0
        self._fps_window_start = time.perf_counter()
        self._fps: float | None = None
        self._last_ms: float | None = None
        self._last_otsu: int | None = None
        self._metrics_due = 0.0

        self._build_layout()
        self._bind_shortcuts()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._tick_job = self.after(TICK_MS, self._tick)

    # --- Layout -------------------------------------------------------------------------
    def _fit_window(self, width: int, height: int) -> None:
        """Buka 1280x800. Jika layar (setelah scaling DPI) lebih kecil, buka maximized."""
        scaling = self._get_window_scaling()
        screen_w = self.winfo_screenwidth() / scaling
        screen_h = self.winfo_screenheight() / scaling
        if width + 40 > screen_w or height + 80 > screen_h:
            self.geometry(f"{min(width, int(screen_w))}x{min(height, int(screen_h) - 80)}+0+0")
            self.after(0, lambda: self.state("zoomed"))
        else:
            self.geometry(f"{width}x{height}")

    def _build_layout(self) -> None:
        self.grid_columnconfigure(2, weight=1)
        self.grid_rowconfigure(2, weight=1)

        self.top_bar = TopBar(self, on_select_input=self._choose_source, on_camera_change=self._camera_changed,
                              on_save=self._save)
        self.top_bar.grid(row=0, column=0, columnspan=5, sticky="ew")
        theme.divider(self).grid(row=1, column=0, columnspan=5, sticky="ew")

        # Urutan pembuatan = urutan Tab: top bar, sidebar, kanvas, histogram, inspector.
        self.sidebar = MethodSidebar(self, self.engine.registry, on_pick=self._pick_method)
        self.sidebar.grid(row=2, column=0, sticky="nsew")
        SplitSash(
            self,
            on_start=self._start_left_sash,
            on_drag=self._drag_left_sash,
            on_reset=self._reset_left_sash,
        ).grid(row=2, column=1, sticky="ns")

        center = ctk.CTkFrame(self, corner_radius=0, fg_color=theme.BG_WINDOW)
        center.grid(row=2, column=2, sticky="nsew")
        center.grid_columnconfigure(0, weight=1)
        center.grid_rowconfigure(0, weight=1)
        self.canvas = CanvasArea(
            center, on_add_media=self._add_media, on_replace=self._replace_media,
            on_play_pause=self._play_pause, on_seek=self._seek, on_loop=self._set_loop,
            on_stop_record=self._stop_and_save_recording,
        )
        self.canvas.grid(row=0, column=0, sticky="nsew", padx=theme.PAD, pady=(theme.PAD, theme.GAP))
        self.histogram = HistogramDock(center)
        self.histogram.grid(row=1, column=0, sticky="ew", padx=theme.PAD, pady=(0, theme.PAD))

        SplitSash(
            self,
            on_start=self._start_right_sash,
            on_drag=self._drag_right_sash,
            on_reset=self._reset_right_sash,
        ).grid(row=2, column=3, sticky="ns")
        self.inspector = Inspector(
            self, engine=self.engine, on_change=self._mark_dirty, on_selection=self._on_method_selection
        )
        self.inspector.grid(row=2, column=4, sticky="nsew")

        theme.divider(self).grid(row=3, column=0, columnspan=5, sticky="ew")
        self.status = StatusBar(self)
        self.status.grid(row=4, column=0, columnspan=5, sticky="ew")
        self._on_method_selection(self.inspector.active_method_id())
        self.canvas.show_empty(self._kind)  # dibuka langsung di mode Foto
        theme.install_focus_tracking(self)
        self.bind("<Configure>", self._on_window_resize, add="+")
        self.after(200, lambda: enable_file_drop(self, self._drops.extend))

    # --- Resizable sidebar ---------------------------------------------------------------
    def _window_logical_width(self) -> float:
        w = self.winfo_width()
        if not self.winfo_ismapped() or w <= 1:
            return 1280.0
        return max(1024.0, w / max(0.5, scaling_of(self)))

    def _apply_sidebar_widths(self, left: int, right: int) -> None:
        total = self._window_logical_width()
        max_pair = max(
            theme.SIDEBAR_MIN_WIDTH + theme.INSPECTOR_MIN_WIDTH,
            int(total - theme.CENTER_MIN_WIDTH - 10),
        )
        left = max(theme.SIDEBAR_MIN_WIDTH, min(theme.SIDEBAR_MAX_WIDTH, left))
        right = max(theme.INSPECTOR_MIN_WIDTH, min(theme.INSPECTOR_MAX_WIDTH, right))
        if left + right > max_pair:
            overflow = left + right - max_pair
            take_right = min(overflow, max(0, right - theme.INSPECTOR_MIN_WIDTH))
            right -= take_right
            overflow -= take_right
            if overflow > 0:
                left = max(theme.SIDEBAR_MIN_WIDTH, left - overflow)
        if left != self._sidebar_width:
            self._sidebar_width = left
            self.sidebar.configure(width=left)
        if right != self._inspector_width:
            self._inspector_width = right
            self.inspector.configure(width=right)

    def _start_left_sash(self) -> None:
        self._drag_start_sidebar = self._sidebar_width

    def _drag_left_sash(self, delta: float) -> None:
        max_left = int(self._window_logical_width() - self._inspector_width - theme.CENTER_MIN_WIDTH - 10)
        target = min(theme.SIDEBAR_MAX_WIDTH, max_left, round(self._drag_start_sidebar + delta))
        self._apply_sidebar_widths(max(theme.SIDEBAR_MIN_WIDTH, target), self._inspector_width)

    def _reset_left_sash(self) -> None:
        self._apply_sidebar_widths(theme.SIDEBAR_WIDTH, self._inspector_width)

    def _start_right_sash(self) -> None:
        self._drag_start_inspector = self._inspector_width

    def _drag_right_sash(self, delta: float) -> None:
        max_right = int(self._window_logical_width() - self._sidebar_width - theme.CENTER_MIN_WIDTH - 10)
        target = min(theme.INSPECTOR_MAX_WIDTH, max_right, round(self._drag_start_inspector - delta))
        self._apply_sidebar_widths(self._sidebar_width, max(theme.INSPECTOR_MIN_WIDTH, target))

    def _reset_right_sash(self) -> None:
        self._apply_sidebar_widths(self._sidebar_width, theme.INSPECTOR_WIDTH)

    def _on_window_resize(self, event: Any) -> None:
        if event.widget is self and self.winfo_ismapped():
            self._apply_sidebar_widths(self._sidebar_width, self._inspector_width)

    def _bind_shortcuts(self) -> None:
        self.bind("<space>", lambda _e: self._play_pause())
        for key in ("<Control-o>", "<Control-O>"):
            self.bind(key, lambda _e: self._shortcut_open())
        for key in ("<Control-s>", "<Control-S>"):
            self.bind(key, lambda _e: self._save())
        for key in ("<Control-r>", "<Control-R>"):
            self.bind(key, lambda _e: self.inspector.reset_parameters())
        self.bind("<Escape>", lambda _e: self._escape())
        self.bind("<Alt-Up>", lambda _e: self.inspector.move_selected(-1))
        self.bind("<Alt-Down>", lambda _e: self.inspector.move_selected(1))

    def _pick_method(self, method_id: str) -> None:
        self.inspector.pick_method(method_id)

    def _on_method_selection(self, method_id: str | None) -> None:
        self.sidebar.set_mode(self.inspector.mode)
        self.sidebar.set_selected(method_id)

    # --- Sumber input -----------------------------------------------------------------
    def _choose_source(self, kind: InputKind) -> None:
        """Pill sumber: pindah mode dan tampilkan drop zone. Tidak langsung membuka dialog."""
        if self._export is not None:
            self.top_bar.set_active_input(self._kind)
            self.canvas.show_banner("Penyimpanan masih berjalan. Tekan Esc untuk membatalkan.", [], kind="info")
            return
        if kind == self._kind and (self._source is not None or self._loading is not None):
            return
        self._kind = kind
        self._reset_to_empty()

    def _ask_path(self, kind: InputKind) -> str | None:
        if kind == "photo":
            return filedialog.askopenfilename(title="Pilih foto", filetypes=PHOTO_TYPES) or None
        return filedialog.askopenfilename(title="Pilih video", filetypes=VIDEO_TYPES) or None

    def _add_media(self) -> None:
        """Tombol di drop zone: pilih file, atau nyalakan kamera."""
        if self._kind in CAMERA_KINDS:
            self._open_source(self._kind, None)
            return
        path = self._ask_path(self._kind)
        if path:
            self._open_source(self._kind, path)

    def _replace_media(self) -> None:
        """Tombol di header Asli: `Ganti` file, atau `Matikan kamera`."""
        if self._kind in CAMERA_KINDS:
            self._reset_to_empty()
        else:
            self._add_media()

    def _camera_changed(self) -> None:
        if self._kind in CAMERA_KINDS and (self._source is not None or self._loading is not None):
            self._open_source(self._kind, None)

    def _shortcut_open(self) -> None:
        if self._kind not in CAMERA_KINDS:
            self._add_media()

    def _handle_drops(self) -> None:
        """File yang dijatuhkan ke window: foto dibuka sebagai Foto, video sebagai Video."""
        if not self._drops:
            return
        path = self._drops[0]
        self._drops.clear()
        if self._export is not None:
            self.canvas.show_banner("Penyimpanan masih berjalan. Tekan Esc untuk membatalkan.", [], kind="info")
            return
        extension = os.path.splitext(path)[1].lower()
        if extension in PHOTO_EXTENSIONS:
            kind: InputKind = "photo"
        elif extension in VIDEO_EXTENSIONS:
            kind = self._kind if self._kind in VIDEO_KINDS else "video_file"
        else:
            self.canvas.show_banner("File ini bukan foto atau video yang didukung.", [("Tutup", self._hide_banner)],
                                    kind="info")
            return
        self._open_source(kind, path)

    def _open_source(self, kind: InputKind, path: str | None) -> None:
        self._last_request = (kind, path)
        self._kind = kind
        self.top_bar.set_active_input(kind)
        try:
            from src.io import sources
        except ImportError:
            self._fail_source("modul media-io belum tersedia.", retry=True)
            return

        self._stop_recording(show_banner=False)
        if kind == "photo":
            new_source, message = sources.PhotoSource(path), "Memuat foto..."
        elif kind in VIDEO_KINDS:
            new_source, message = sources.VideoSource(path, live=False), "Memuat video..."
        else:
            if not self.top_bar.has_camera and not self.top_bar.camera_loading:
                self._reset_to_empty()
                self._show_error("Windows tidak menemukan kamera. Colokkan kamera lalu cari ulang.",
                                 [("Cari ulang", self.top_bar.refresh_cameras), ("Tutup", self._hide_banner)])
                return
            index, name = self.top_bar.camera_index, self.top_bar.camera_name
            msg = f"Membuka {name} untuk rekam otomatis..." if kind == "live_camera_record" else f"Membuka {name}..."
            new_source, message = sources.CameraSource(index, source_type=kind), msg

        old_source, self._source = self._source, None
        self._raw = None
        self._last_otsu = None
        self._banner_error = False
        self.top_bar.set_save_enabled(False)
        self.status.set_state("Memuat")
        self.status.set_metrics(None, None, None, None)
        self._last_ms = None
        self._fps = None
        self.canvas.hide_banner()
        self.canvas.configure_transport(None)
        self.canvas.show_loading(message)
        self.histogram.show_empty()

        job: dict[str, Any] = {"source": new_source, "kind": kind, "done": False, "error": None}
        self._loading = job

        def worker() -> None:
            if old_source is not None:
                try:
                    old_source.close()
                except Exception:  # noqa: BLE001 - sumber lama tetap dilepas
                    pass
            try:
                new_source.open()
            except NotImplementedError:
                job["error"] = "sumber input belum diimplementasikan."
            except Exception as error:  # noqa: BLE001 - termasuk MediaError
                job["error"] = str(error) or error.__class__.__name__
            job["done"] = True

        threading.Thread(target=worker, daemon=True).start()

    def _poll_loading(self) -> None:
        job = self._loading
        if job is None or not job["done"]:
            return
        self._loading = None
        if job["error"]:
            self._fail_source(job["error"], retry=True)
            return
        self._source = job["source"]
        kind = job["kind"]
        self.top_bar.set_save_enabled(True)
        self.canvas.set_replace_label("Matikan kamera" if kind in CAMERA_KINDS else "Ganti")
        self._frames_rendered = 0
        self._fps_window_start = time.perf_counter()
        self._frame_key = None
        self._force_pull = True
        if kind == "photo":
            self._raw = self._source.read_latest()
            self._dirty = self._raw is not None
        elif kind in VIDEO_KINDS:
            self._loop = False
            self._source.set_loop(self._loop)
            self.canvas.configure_transport("video")
        elif kind == "live_camera_record":
            self.canvas.configure_transport("record")
            self._start_new_recording()
        else:
            self.canvas.configure_transport("camera")

    def _fail_source(self, message: str, retry: bool) -> None:
        self._reset_to_empty()
        actions: list[tuple[str, Callable[[], None]]] = []
        if retry and self._last_request is not None:
            actions.append(("Coba lagi", lambda: self._open_source(*self._last_request)))
        actions.append(("Tutup", self._hide_banner))
        self._show_error(message, actions)

    def _show_error(self, message: str, actions: list[tuple[str, Callable[[], None]]]) -> None:
        self._banner_error = True
        self.canvas.show_banner(message, actions, kind="error")

    def _hide_banner(self) -> None:
        self._banner_error = False
        self.canvas.hide_banner()

    def _reset_to_empty(self) -> None:
        """Tutup sumber dan tampilkan drop zone untuk sumber yang sedang dipilih."""
        self._close_source()
        self._hide_banner()
        self.top_bar.set_active_input(self._kind)
        self.top_bar.set_save_enabled(False)
        self.canvas.show_empty(self._kind)
        self.histogram.show_empty()
        self.status.set_metrics(None, None, None, None)

    def _close_source(self) -> None:
        self._stop_recording(show_banner=False)
        source, self._source = self._source, None
        self._raw = None
        self._last_otsu = None
        if source is not None:
            try:
                source.close()
            except Exception:  # noqa: BLE001
                pass

    # --- Perekaman kamera otomatis -----------------------------------------------------
    def _start_new_recording(self) -> None:
        self._stop_recording(show_banner=False)
        try:
            from src.io import exporter

            recorder = exporter.LiveVideoRecorder(exporter.default_recording_path())
            recorder.start()
            self._recorder = recorder
            self._last_record_stats = None
            if self._source is not None and _flag(self._source, "is_frozen"):
                self._source.resume()
                self._force_pull = True
            self._hide_banner()
        except Exception as error:  # noqa: BLE001 - error rekaman ditampilkan ke user
            self._recorder = None
            self._show_error(f"memulai perekaman otomatis ({error}).", [("Tutup", self._hide_banner)])

    def _stop_recording(self, show_banner: bool = True) -> Any:
        recorder, self._recorder = self._recorder, None
        if recorder is None:
            return None
        try:
            stats = recorder.stop()
            self._last_record_stats = stats
            if show_banner and stats.frames_written > 0:
                path = stats.output_path
                actions: list[tuple[str, Callable[[], None]]] = [
                    ("Rekam lagi", self._start_new_recording),
                    ("Tutup", self._hide_banner),
                ]
                if os.name == "nt":
                    actions.insert(0, ("Buka folder", lambda p=path: self._open_folder(p)))
                self.canvas.show_banner(f"Rekaman tersimpan: {path}", actions, kind="info")
            return stats
        except Exception as error:  # noqa: BLE001
            if show_banner:
                self._show_error(f"menyimpan rekaman ({error}).", [("Tutup", self._hide_banner)])
            return None

    def _stop_and_save_recording(self) -> None:
        if self._recorder is not None:
            self._stop_recording(show_banner=True)

    def _open_folder(self, path: Path) -> None:
        try:
            if os.name == "nt":
                os.startfile(str(path.parent))  # type: ignore[attr-defined]
        except OSError as error:
            self._show_error(f"membuka folder rekaman ({error}).", [("Tutup", self._hide_banner)])

    # --- Transport -------------------------------------------------------------------
    def _play_pause(self) -> None:
        source = self._source
        if source is None:
            return
        try:
            if self._kind in VIDEO_KINDS:
                source.pause() if _flag(source, "is_playing") else source.play()
            elif self._kind == "live_camera_record":
                if self._recorder is not None and self._recorder.stats().is_recording:
                    if self._recorder.stats().is_paused:
                        source.resume()
                        self._recorder.resume()
                        self._force_pull = True
                    else:
                        source.freeze()
                        self._recorder.pause()
                else:
                    self._start_new_recording()
            elif self._kind == "live_camera":
                source.resume() if _flag(source, "is_frozen") else source.freeze()
                self._force_pull = True
        except Exception as error:  # noqa: BLE001
            self._show_error(f"kontrol pemutaran ({error}).", [("Tutup", self._hide_banner)])

    def _seek(self, frame_idx: int) -> None:
        if self._source is not None and self._kind in VIDEO_KINDS:
            try:
                self._source.seek(frame_idx)
                self._force_pull = True
            except Exception as error:  # noqa: BLE001
                self._show_error(f"pindah posisi video ({error}).", [("Tutup", self._hide_banner)])

    def _set_loop(self, enabled: bool) -> None:
        self._loop = enabled
        if self._source is not None and self._kind in VIDEO_KINDS:
            self._source.set_loop(enabled)

    # --- Pemrosesan --------------------------------------------------------------------
    def _mark_dirty(self) -> None:
        self._dirty = True

    def _process(self, frame: np.ndarray) -> tuple[np.ndarray, dict[str, Any]]:
        if self.inspector.mode == "pipeline":
            return self.engine.run(frame)
        method_id = self.inspector.single_method_id
        if method_id is None:
            return frame.copy(), {}
        output, metadata = self.engine.registry[method_id].apply(frame, self.inspector.single_params)
        return ensure_uint8_bgr(output), dict(metadata or {})

    def _snapshot_process_fn(self) -> Callable[[np.ndarray], np.ndarray]:
        """Salinan pengaturan saat ini untuk export, agar slider yang digeser tidak mengubah export berjalan."""
        registry = self.engine.registry
        if self.inspector.mode == "single":
            method_id = self.inspector.single_method_id
            if method_id is None:
                return lambda frame: frame.copy()
            processor, params = registry[method_id], self.inspector.single_params
            return lambda frame: ensure_uint8_bgr(processor.apply(frame, dict(params))[0])
        snapshot = PipelineEngine(registry)
        for step in self.engine.steps:
            copy = snapshot.add_step(step.method_id)
            for key, value in step.params.items():
                snapshot.update_step_param(copy.step_uid, key, value)
            snapshot.set_step_enabled(copy.step_uid, step.enabled)
        return lambda frame: snapshot.run(frame)[0]

    def _render(self) -> None:
        self._dirty = False
        raw = self._raw
        if raw is None:
            return
        start = time.perf_counter()
        try:
            output, metadata = self._process(raw)
            if self._process_error is not None:
                self._process_error = None
                self._hide_banner()
        except Exception as error:  # noqa: BLE001 - error metode ditampilkan, bukan crash
            output, metadata = raw, {}
            message = str(error) or error.__class__.__name__
            if self._process_error != message:
                self._process_error = message
                self._show_error(f"metode tidak bisa memproses frame ({message}).", [
                    ("Reset parameter", self.inspector.reset_parameters),
                ])
        self._last_ms = (time.perf_counter() - start) * 1000.0
        otsu = metadata.get("otsu_threshold")
        self._last_otsu = None if otsu is None else int(otsu)
        self.canvas.show_frames(raw, output)
        self.histogram.update_frames(raw, output, self._last_otsu)
        if self._kind == "live_camera_record" and self._recorder is not None:
            stats = self._recorder.stats()
            if stats.is_recording and not stats.is_paused:
                try:
                    self._recorder.submit_frame(output)
                except Exception as error:  # noqa: BLE001
                    self._stop_recording(show_banner=False)
                    self._show_error(f"merekam frame ({error}).", [("Tutup", self._hide_banner)])
        self._frames_rendered += 1

    # --- Simpan hasil -----------------------------------------------------------------
    def _save(self) -> None:
        source = self._source
        if source is None or self._export is not None or self._loading is not None:
            return
        if self._kind == "live_camera_record" and self._recorder is not None and self._recorder.stats().is_recording:
            self._stop_and_save_recording()
            return
        try:
            from src.io import exporter
        except ImportError:
            self._show_error("modul export belum tersedia.", [("Tutup", self._hide_banner)])
            return

        process_fn = self._snapshot_process_fn()
        is_video = self._kind in VIDEO_KINDS
        if is_video:
            path = filedialog.asksaveasfilename(
                title="Simpan video hasil", defaultextension=".mp4",
                filetypes=[("Video MP4", "*.mp4")], initialfile="hasil.mp4",
            )
        else:
            path = filedialog.asksaveasfilename(
                title="Simpan foto hasil", defaultextension=".png",
                filetypes=[("PNG", "*.png"), ("JPEG", "*.jpg *.jpeg")], initialfile="hasil.png",
            )
        if not path:
            return

        job: dict[str, Any] = {
            "path": path, "done": False, "error": None, "cancelled": False,
            "progress": (0, 0), "cancel": threading.Event(),
        }
        if self._kind == "photo":
            frame = source.original_full_bgr
        elif self._kind in CAMERA_KINDS:
            frame = None if self._raw is None else self._raw.copy()
        else:
            frame = None

        def on_progress(done: int, total: int) -> None:
            job["progress"] = (done, total)

        def worker() -> None:
            try:
                if is_video:
                    finished = exporter.export_video(
                        source.path, path, process_fn, on_progress=on_progress, cancel_event=job["cancel"]
                    )
                    job["cancelled"] = not finished
                else:
                    if frame is None:
                        raise ValueError("belum ada frame untuk disimpan")
                    exporter.export_image(path, process_fn(frame))
            except NotImplementedError:
                job["error"] = "fungsi export belum diimplementasikan."
            except Exception as error:  # noqa: BLE001 - termasuk MediaError
                job["error"] = str(error) or error.__class__.__name__
            job["done"] = True

        self._export = job
        self.top_bar.set_save_enabled(False)
        threading.Thread(target=worker, daemon=True).start()

    def _poll_export(self) -> None:
        job = self._export
        if job is None or not job["done"]:
            return
        self._export = None
        self.top_bar.set_save_enabled(self._source is not None)
        if job["error"]:
            self._show_error(f"menyimpan hasil ({job['error']}).", [("Coba lagi", self._save), ("Tutup", self._hide_banner)])
        elif job["cancelled"]:
            self.canvas.show_banner("Penyimpanan dibatalkan.", [("Tutup", self._hide_banner)], kind="info")
        else:
            self.canvas.show_banner(f"Tersimpan: {job['path']}", [("Tutup", self._hide_banner)], kind="info")

    def _escape(self) -> None:
        if self._export is not None:
            self._export["cancel"].set()
        else:
            self._hide_banner()

    # --- Loop utama ------------------------------------------------------------------
    def _tick(self) -> None:
        try:
            self._handle_drops()
            self._poll_loading()
            self._poll_export()
            self._pull_frame()
            if self._dirty and self._raw is not None:
                self._render()
            self._refresh_status()
        except Exception as error:  # noqa: BLE001 - jaga loop UI tetap hidup
            if self._source is not None:
                self._fail_source(f"sumber input berhenti ({error}).", retry=True)
            else:
                self._show_error(str(error), [("Tutup", self._hide_banner)])
        finally:
            self._tick_job = self.after(TICK_MS, self._tick)

    def _pull_frame(self) -> None:
        """Ambil frame hanya jika `info().current_frame` berubah (read_latest bisa mengulang frame lama)."""
        source = self._source
        if source is None or self._kind == "photo":
            return
        frozen = self._kind in CAMERA_KINDS and _flag(source, "is_frozen")
        key = source.info().current_frame
        if not self._force_pull and (frozen or key == self._frame_key):
            return
        frame = source.read_latest()
        if frame is not None:
            self._frame_key = key
            self._force_pull = False
            self._raw = frame
            self._dirty = True

    def _refresh_status(self) -> None:
        if self._loading is not None:
            return
        source = self._source
        if self._export is not None:
            done, total = self._export["progress"]
            self.status.set_state(f"Menyimpan {int(done * 100 / total)}%" if total else "Menyimpan")
        elif self._banner_error:
            self.status.set_state("Error")
        elif source is None:
            self.status.set_state("Siap")
        elif self._kind == "photo":
            self.status.set_state("Foto")
        elif self._kind in VIDEO_KINDS:
            self.status.set_state("Diputar" if _flag(source, "is_playing") else "Dijeda")
        elif self._kind == "live_camera_record":
            rec = self._recorder.stats() if self._recorder is not None else self._last_record_stats
            if rec is not None and rec.is_recording:
                self.status.set_state("Rekam dijeda" if rec.is_paused else "Merekam")
            else:
                self.status.set_state("Live")
        else:
            self.status.set_state("Dijeda" if _flag(source, "is_frozen") else "Live")

        if source is not None and self._kind in VIDEO_KINDS:
            info = source.info()
            self.canvas.update_video(_flag(source, "is_playing"), info.current_frame, info.total_frames, info.fps, self._loop)
        elif source is not None and self._kind == "live_camera_record":
            rec = self._recorder.stats() if self._recorder is not None else self._last_record_stats
            if rec is not None:
                self.canvas.update_record(rec.is_recording, rec.is_paused, rec.elapsed_seconds, rec.bytes_written)
        elif source is not None and self._kind == "live_camera":
            self.canvas.update_camera(_flag(source, "is_frozen"))

        now = time.perf_counter()
        if now >= self._metrics_due:
            self._metrics_due = now + 0.5
            elapsed = now - self._fps_window_start
            live = source is not None and self._kind != "photo"
            if live and elapsed >= 1.0:
                self._fps = self._frames_rendered / elapsed
                self._frames_rendered = 0
                self._fps_window_start = now
            resolution = None if self._raw is None else (self._raw.shape[1], self._raw.shape[0])
            self.status.set_metrics(
                resolution,
                self._last_ms if source is not None else None,
                self._fps if live else None,
                self._last_otsu if source is not None else None,
            )

    def _on_close(self) -> None:
        if self._export is not None:
            self._export["cancel"].set()
        self.after_cancel(self._tick_job)
        self._close_source()
        self.destroy()


def run_app() -> None:
    """Entry point desktop-ui."""
    app = MiawCitraApp()
    app.mainloop()
