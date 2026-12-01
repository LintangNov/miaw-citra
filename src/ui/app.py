"""Window utama miaw-citra: menyatukan media-io, image-engine, histogram, dan panel UI.

Semua akses widget terjadi di main thread. Thread latar (buka sumber, export) hanya
menulis ke dict status yang dibaca loop `after()`.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from tkinter import filedialog
from typing import Any

import customtkinter as ctk
import numpy as np

from src.engine.base import ensure_uint8_bgr
from src.engine.pipeline import PipelineEngine
from src.ui import theme
from src.ui.control_rail import ControlRail
from src.ui.histogram_dock import HistogramDock
from src.ui.viewport import InputHeader, InputKind, ViewportStage

TICK_MS = 16
PHOTO_TYPES = [("Gambar", "*.jpg *.jpeg *.png *.bmp *.webp")]
VIDEO_TYPES = [("Video", "*.mp4 *.avi *.mkv *.mov")]
LOADING_TEXT = {
    "photo": "Memuat foto...",
    "video_file": "Memuat video...",
    "live_video": "Memuat video...",
}
VIDEO_KINDS = ("video_file", "live_video")


def _flag(source: Any, name: str) -> bool:
    """Membaca status sumber yang bisa berupa property (`is_playing`) atau method (`is_frozen()`)."""
    value = getattr(source, name)
    return bool(value() if callable(value) else value)


class MiawCitraApp(ctk.CTk):
    """Window utama 1280x800 (minimum 1024x680)."""

    def __init__(self) -> None:
        theme.apply_theme()
        super().__init__(fg_color=theme.BG_CANVAS)
        self.title("miaw-citra")
        self.minsize(1024, 680)
        self._fit_window(1280, 800)

        self.engine = PipelineEngine()
        self._source: Any = None
        self._kind: InputKind | None = None
        self._last_request: tuple[InputKind, str | None] | None = None
        self._loading: dict[str, Any] | None = None
        self._export: dict[str, Any] | None = None
        self._loop = False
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
        self._metrics_due = 0.0

        self._build_layout()
        self._bind_shortcuts()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._tick_job = self.after(TICK_MS, self._tick)

    # --- Layout -------------------------------------------------------------------
    def _fit_window(self, width: int, height: int) -> None:
        """Buka 1280x800. Jika layar (setelah scaling DPI) lebih kecil, buka maximized agar tidak terpotong."""
        scaling = self._get_window_scaling()
        screen_w = self.winfo_screenwidth() / scaling
        screen_h = self.winfo_screenheight() / scaling
        if width + 40 > screen_w or height + 80 > screen_h:
            self.geometry(f"{min(width, int(screen_w))}x{min(height, int(screen_h) - 80)}+0+0")
            self.after(0, lambda: self.state("zoomed"))
        else:
            self.geometry(f"{width}x{height}")

    def _build_layout(self) -> None:
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(1, weight=1)
        pad, gap = theme.OUTER_PAD, theme.REGION_GAP

        self.header = InputHeader(self, on_select_input=self._select_input, on_save=self._save)
        self.header.grid(row=0, column=0, columnspan=2, sticky="ew", padx=pad, pady=(pad, gap))

        self.rail = ControlRail(self, engine=self.engine, on_change=self._mark_dirty)
        self.rail.grid(row=1, column=0, rowspan=2, sticky="nsew", padx=(pad, gap), pady=(0, pad))

        self.stage = ViewportStage(
            self,
            on_select_input=self._select_input,
            on_play_pause=self._play_pause,
            on_seek=self._seek,
            on_loop=self._set_loop,
        )
        self.stage.grid(row=1, column=1, sticky="nsew", padx=(0, pad), pady=(0, gap))

        self.dock = HistogramDock(self)
        self.dock.grid(row=2, column=1, sticky="ew", padx=(0, pad), pady=(0, pad))

    def _bind_shortcuts(self) -> None:
        self.bind("<space>", lambda _e: self._play_pause())
        self.bind("<Control-o>", lambda _e: self._shortcut_open())
        self.bind("<Control-O>", lambda _e: self._shortcut_open())
        self.bind("<Control-s>", lambda _e: self._save())
        self.bind("<Control-S>", lambda _e: self._save())
        self.bind("<Control-r>", lambda _e: self.rail.reset_parameters())
        self.bind("<Control-R>", lambda _e: self.rail.reset_parameters())
        self.bind("<Escape>", lambda _e: self._escape())

    # --- Sumber input ---------------------------------------------------------------
    def _select_input(self, kind: InputKind) -> None:
        if self._export is not None:
            self.stage.show_banner(
                "Export masih berjalan. Tunggu sampai selesai atau tekan Esc untuk membatalkan.",
                [], kind="info",
            )
            return
        path: str | None = None
        if kind == "photo":
            path = filedialog.askopenfilename(title="Pilih foto", filetypes=PHOTO_TYPES) or None
            if path is None:
                return
        elif kind in VIDEO_KINDS:
            path = filedialog.askopenfilename(title="Pilih video", filetypes=VIDEO_TYPES) or None
            if path is None:
                return
        self._open_source(kind, path)

    def _shortcut_open(self) -> None:
        self._select_input(self._kind if self._kind in VIDEO_KINDS else "photo")

    def _open_source(self, kind: InputKind, path: str | None) -> None:
        self._last_request = (kind, path)
        try:
            from src.io import sources
        except ImportError:
            self._fail_source(
                "Modul media-io belum tersedia (src/io/sources.py belum di-merge).", retry=True
            )
            return

        if kind == "photo":
            new_source = sources.PhotoSource(path)
            message = LOADING_TEXT[kind]
        elif kind in VIDEO_KINDS:
            new_source = sources.VideoSource(path, live=(kind == "live_video"))
            message = LOADING_TEXT[kind]
        else:
            index = self.header.camera_index
            new_source = sources.CameraSource(index)
            message = f"Membuka kamera {index}..."

        old_source, self._source = self._source, None
        self._kind = kind
        self._raw = None
        self._banner_error = False
        self.header.set_active_input(kind)
        self.header.set_save_enabled(False)
        self.header.set_status("LOADING")
        self.stage.hide_banner()
        self.stage.configure_transport(None)
        self.stage.show_loading(message)
        self.dock.show_empty()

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
                job["error"] = "Kelas sumber input belum diimplementasikan di src/io/sources.py."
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
        self.header.set_save_enabled(True)
        self._frames_rendered = 0
        self._frame_key = None
        self._force_pull = True
        self._fps_window_start = time.perf_counter()
        if kind == "photo":
            self.stage.configure_transport(None)
            self._raw = self._source.read_latest()
            self._dirty = self._raw is not None
        elif kind in VIDEO_KINDS:
            self._loop = kind == "live_video"
            self._source.set_loop(self._loop)
            self.stage.configure_transport("video")
        else:
            self.stage.configure_transport("camera")

    def _fail_source(self, message: str, retry: bool) -> None:
        """Error sumber: lepas sumber, tampilkan banner dengan aksi pemulihan."""
        self._close_source()
        self.header.set_save_enabled(False)
        self.stage.configure_transport(None)
        self.stage.show_loading("Tidak ada citra")
        self.dock.show_empty()
        self.dock.set_metrics(None, None, None)
        actions: list[tuple[str, Callable[[], None]]] = []
        if retry and self._last_request is not None:
            actions.append(("Coba Lagi", lambda: self._open_source(*self._last_request)))
        actions.append(("Pilih Sumber Lain", self._reset_to_empty))
        self._show_error(message, actions)

    def _show_error(self, message: str, actions: list[tuple[str, Callable[[], None]]]) -> None:
        self._banner_error = True
        self.header.set_status("ERROR")
        self.stage.show_banner(message, actions, kind="error")

    def _hide_banner(self) -> None:
        self._banner_error = False
        self.stage.hide_banner()

    def _reset_to_empty(self) -> None:
        self._close_source()
        self._kind = None
        self._hide_banner()
        self.header.set_active_input(None)
        self.header.set_save_enabled(False)
        self.header.set_status("EMPTY")
        self.stage.show_empty()
        self.dock.show_empty()
        self.dock.set_metrics(None, None, None)

    def _close_source(self) -> None:
        source, self._source = self._source, None
        self._raw = None
        if source is not None:
            try:
                source.close()
            except Exception:  # noqa: BLE001 - penutupan tetap dilanjutkan
                pass

    # --- Transport --------------------------------------------------------------------
    def _play_pause(self) -> None:
        source = self._source
        if source is None:
            return
        try:
            if self._kind in VIDEO_KINDS:
                source.pause() if _flag(source, "is_playing") else source.play()
            elif self._kind == "live_camera":
                source.resume() if _flag(source, "is_frozen") else source.freeze()
                self._force_pull = True
        except Exception as error:  # noqa: BLE001
            self._show_error(f"Kontrol pemutaran gagal: {error}", [("Tutup", self._hide_banner)])

    def _seek(self, frame_idx: int) -> None:
        if self._source is not None and self._kind in VIDEO_KINDS:
            try:
                self._source.seek(frame_idx)
                self._force_pull = True
            except Exception as error:  # noqa: BLE001
                self._show_error(f"Seek video gagal: {error}", [("Tutup", self._hide_banner)])

    def _set_loop(self, enabled: bool) -> None:
        self._loop = enabled
        if self._source is not None and self._kind in VIDEO_KINDS:
            self._source.set_loop(enabled)

    # --- Pemrosesan -------------------------------------------------------------------
    def _mark_dirty(self) -> None:
        self._dirty = True

    def _process(self, frame: np.ndarray) -> tuple[np.ndarray, dict[str, Any]]:
        if self.rail.mode == "pipeline":
            return self.engine.run(frame)
        method_id = self.rail.single_method_id
        if method_id is None:
            return frame.copy(), {}
        output, metadata = self.engine.registry[method_id].apply(frame, self.rail.single_params)
        return ensure_uint8_bgr(output), dict(metadata or {})

    def _snapshot_process_fn(self) -> Callable[[np.ndarray], np.ndarray]:
        """Salinan pengaturan saat ini untuk export, agar slider yang digeser tidak mengubah export berjalan."""
        registry = self.engine.registry
        if self.rail.mode == "single":
            method_id = self.rail.single_method_id
            if method_id is None:
                return lambda frame: frame.copy()
            processor, params = registry[method_id], self.rail.single_params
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
                self._show_error(
                    f"Metode gagal memproses frame: {message}",
                    [("Reset Parameter", self.rail.reset_parameters)],
                )
        self._last_ms = (time.perf_counter() - start) * 1000.0
        otsu = metadata.get("otsu_threshold")
        self.stage.show_frames(raw, output)
        self.dock.update_frames(raw, output, None if otsu is None else int(otsu))
        self._frames_rendered += 1

    # --- Simpan hasil -------------------------------------------------------------------
    def _save(self) -> None:
        source = self._source
        if source is None or self._export is not None or self._loading is not None:
            return
        try:
            from src.io import exporter
        except ImportError:
            self._show_error(
                "Modul export belum tersedia (src/io/exporter.py belum di-merge).",
                [("Tutup", self._hide_banner)],
            )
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
        elif self._kind == "live_camera":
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
                        raise ValueError("Belum ada frame untuk disimpan.")
                    exporter.export_image(path, process_fn(frame))
            except NotImplementedError:
                job["error"] = "Fungsi export belum diimplementasikan di src/io/exporter.py."
            except Exception as error:  # noqa: BLE001 - termasuk MediaError
                job["error"] = str(error) or error.__class__.__name__
            job["done"] = True

        self._export = job
        self.header.set_save_enabled(False)
        threading.Thread(target=worker, daemon=True).start()

    def _poll_export(self) -> None:
        job = self._export
        if job is None or not job["done"]:
            return
        self._export = None
        self.header.set_save_enabled(self._source is not None)
        if job["error"]:
            self._show_error(
                f"Simpan hasil gagal: {job['error']}",
                [("Coba Lagi", self._save), ("Tutup", self._hide_banner)],
            )
        elif job["cancelled"]:
            self.stage.show_banner("Export dibatalkan.", [("Tutup", self._hide_banner)], kind="info")
        else:
            self.stage.show_banner(
                f"Hasil tersimpan: {job['path']}", [("Tutup", self._hide_banner)], kind="info"
            )

    def _escape(self) -> None:
        if self._export is not None:
            self._export["cancel"].set()
        else:
            self._hide_banner()

    # --- Loop utama -------------------------------------------------------------------
    def _tick(self) -> None:
        try:
            self._poll_loading()
            self._poll_export()
            self._pull_frame()
            if self._dirty and self._raw is not None:
                self._render()
            self._refresh_status()
        except Exception as error:  # noqa: BLE001 - jaga loop UI tetap hidup
            if self._source is not None:
                self._fail_source(f"Sumber input berhenti: {error}", retry=True)
            else:
                self._show_error(str(error), [("Tutup", self._hide_banner)])
        finally:
            self._tick_job = self.after(TICK_MS, self._tick)

    def _pull_frame(self) -> None:
        """Ambil frame hanya jika `info().current_frame` berubah (read_latest bisa mengulang frame lama)."""
        source = self._source
        if source is None or self._kind == "photo":
            return
        frozen = self._kind == "live_camera" and _flag(source, "is_frozen")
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
            percent = f"{int(done * 100 / total)}%" if total else ""
            self.header.set_status("EXPORT", percent)
        elif self._banner_error:
            self.header.set_status("ERROR")
        elif source is None:
            self.header.set_status("EMPTY")
        elif self._kind == "photo":
            self.header.set_status("FOTO")
        elif self._kind in VIDEO_KINDS:
            self.header.set_status("PLAYING" if _flag(source, "is_playing") else "PAUSED")
        else:
            self.header.set_status("PAUSED" if _flag(source, "is_frozen") else "LIVE")

        if source is not None and self._kind in VIDEO_KINDS:
            info = source.info()
            self.stage.update_video_transport(
                _flag(source, "is_playing"), info.current_frame, info.total_frames, info.fps, self._loop
            )
        elif source is not None and self._kind == "live_camera":
            self.stage.update_camera_transport(_flag(source, "is_frozen"))

        now = time.perf_counter()
        if now >= self._metrics_due:
            self._metrics_due = now + 0.5
            elapsed = now - self._fps_window_start
            if source is not None and self._kind != "photo" and elapsed >= 1.0:
                self._fps = self._frames_rendered / elapsed
                self._frames_rendered = 0
                self._fps_window_start = now
            fps = self._fps if (source is not None and self._kind != "photo") else None
            resolution = None if self._raw is None else (self._raw.shape[1], self._raw.shape[0])
            self.dock.set_metrics(fps, resolution, self._last_ms if source is not None else None)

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
