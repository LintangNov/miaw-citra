"""Top bar, kanvas Asli/Hasil (drop zone, banner, transport), dan status bar."""

from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont
from collections.abc import Callable, Sequence
from typing import Any, Literal

import customtkinter as ctk
import cv2
import numpy as np
from PIL import Image

from src.ui import theme
from src.ui.camera_devices import camera_labels, load_camera_names_async
from src.ui.icons import icon
from src.ui.widgets import SegmentedPill, rounded_rect, scaling_of

InputKind = Literal["photo", "video_file", "live_camera", "live_camera_record"]
TransportKind = Literal["video", "camera", "record"]

SOURCES: list[tuple[str, str, str]] = [
    ("photo", "Foto", "photo"),
    ("video_file", "Video", "video"),
    ("live_camera", "Kamera", "camera"),
    ("live_camera_record", "Rekam Kamera", "record"),
]
DROP_TEXT: dict[str, tuple[str, str, str]] = {
    "photo": ("Tambahkan foto", "Pilih foto", "atau seret file foto ke sini"),
    "video_file": ("Tambahkan video", "Pilih video", "atau seret file video ke sini"),
    "live_camera": ("Kamera belum menyala", "Nyalakan kamera", "Pilih kamera di bilah atas bila ada lebih dari satu"),
    "live_camera_record": (
        "Rekam kamera otomatis",
        "Mulai rekam",
        r"Menerapkan metode langsung dan otomatis menyimpan MP4 ke folder Videos\miaw-citra",
    ),
}


# --- Helper gambar ---------------------------------------------------------------
def fit_size(src_w: int, src_h: int, box_w: int, box_h: int) -> tuple[int, int]:
    if src_w <= 0 or src_h <= 0 or box_w <= 1 or box_h <= 1:
        return 0, 0
    scale = min(box_w / src_w, box_h / src_h)
    return max(1, int(src_w * scale)), max(1, int(src_h * scale))


def rgb_to_ctk_image(rgb: np.ndarray, widget: Any, box_w: int, box_h: int) -> ctk.CTkImage | None:
    height, width = rgb.shape[:2]
    target_w, target_h = fit_size(width, height, box_w, box_h)
    if target_w == 0:
        return None
    interpolation = cv2.INTER_AREA if target_w < width else cv2.INTER_LINEAR
    resized = cv2.resize(rgb, (target_w, target_h), interpolation=interpolation)
    scaling = widget._get_widget_scaling()
    return ctk.CTkImage(
        light_image=Image.fromarray(resized),
        size=(max(1, round(target_w / scaling)), max(1, round(target_h / scaling))),
    )


def bgr_to_rgb(frame_bgr: np.ndarray) -> np.ndarray:
    if frame_bgr.ndim == 2:
        return cv2.cvtColor(frame_bgr, cv2.COLOR_GRAY2RGB)
    return cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)


def format_time(seconds: float) -> str:
    seconds = max(0, int(seconds))
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


class ImageHolder(ctk.CTkFrame):
    """Kotak gambar. Label diletakkan dengan `place` agar ukuran gambar tidak mendorong layout.

    Teks dan gambar memakai label terpisah karena CTkLabel tidak bisa melepas gambar
    lewat `image=None`. Kotak ini juga bisa menampilkan drop zone.
    """

    def __init__(self, master: Any, fg_color: str = theme.BG_WINDOW, on_resize: Callable[[], None] | None = None) -> None:
        super().__init__(master, fg_color=fg_color, corner_radius=theme.RADIUS_CONTROL)
        self._bg = fg_color
        self._text_label = ctk.CTkLabel(self, text="", **theme.label("muted"))
        self._image_label = ctk.CTkLabel(self, text="")
        self._text_label.place(relx=0.5, rely=0.5, anchor="center")
        self._image: ctk.CTkImage | None = None
        self._rgb: np.ndarray | None = None
        self._resize_job: str | None = None
        self._resize_callback = on_resize
        self._drop: dict[str, Any] | None = None
        self._drop_canvas: tk.Canvas | None = None
        self._drop_button: ctk.CTkButton | None = None
        self.bind("<Configure>", self._on_resize, add="+")

    def pixel_size(self) -> tuple[int, int]:
        return max(1, self.winfo_width() - 4), max(1, self.winfo_height() - 4)

    def show_text(self, text: str) -> None:
        self.hide_dropzone()
        self._rgb = None
        self._image_label.place_forget()
        self._text_label.configure(text=text)
        self._text_label.place(relx=0.5, rely=0.5, anchor="center")

    def show_rgb(self, rgb: np.ndarray) -> None:
        self.hide_dropzone()
        self._rgb = rgb
        self._render()

    def show_dropzone(self, title: str, button_text: str, caption: str, on_click: Callable[[], None]) -> None:
        """Area kosong bergaris putus-putus dengan tombol utama dan teks seret file."""
        self._rgb = None
        self._image_label.place_forget()
        self._text_label.place_forget()
        self._drop = {"title": title, "caption": caption}
        if self._drop_canvas is None:
            self._drop_canvas = tk.Canvas(self, bg=self._bg, highlightthickness=0, bd=0)
            self._drop_canvas.bind("<Configure>", lambda _e: self._paint_dropzone())
            self._drop_button = ctk.CTkButton(self, text=button_text, width=140, **theme.primary_button())
            theme.make_focusable(self._drop_button)
        self._drop_button.configure(text=button_text, command=on_click)
        self._drop_canvas.place(relx=0, rely=0, relwidth=1, relheight=1)
        self._drop_button.place(relx=0.5, rely=0.5, anchor="center")
        self._drop_button.lift()
        self._paint_dropzone()

    def hide_dropzone(self) -> None:
        self._drop = None
        if self._drop_canvas is not None:
            self._drop_canvas.place_forget()
            self._drop_button.place_forget()

    def _paint_dropzone(self) -> None:
        canvas, drop = self._drop_canvas, self._drop
        if canvas is None or drop is None:
            return
        s = scaling_of(self)
        width, height = canvas.winfo_width(), canvas.winfo_height()
        canvas.delete("all")
        inset = 10 * s
        rounded_rect(canvas, inset, inset, width - inset, height - inset, theme.RADIUS * s,
                     fill=theme.BG_SURFACE, outline=theme.BORDER_CONTROL, dash=(6, 4), width=1)
        family = theme.font_body().cget("family")
        title_font = tkfont.Font(family=family, size=-round(14 * s), weight="bold")
        caption_font = tkfont.Font(family=family, size=-round(12 * s))
        wrap = max(80, width - 60 * s)
        canvas.create_text(width / 2, height / 2 - 42 * s, text=drop["title"], fill=theme.TEXT_PRIMARY,
                           font=title_font, width=wrap, justify="center")
        canvas.create_text(width / 2, height / 2 + 40 * s, text=drop["caption"], fill=theme.TEXT_MUTED,
                           font=caption_font, width=wrap, justify="center")

    def _render(self) -> None:
        if self._rgb is None:
            return
        image = rgb_to_ctk_image(self._rgb, self, *self.pixel_size())
        if image is None:
            return
        self._image_label.configure(image=image)
        self._image = image
        self._text_label.place_forget()
        self._image_label.place(relx=0.5, rely=0.5, anchor="center")

    def _on_resize(self, _event: Any) -> None:
        if self._resize_job is not None:
            self.after_cancel(self._resize_job)
        self._resize_job = self.after(60, self._after_resize)

    def _after_resize(self) -> None:
        self._resize_job = None
        if self._resize_callback is not None:
            self._resize_callback()
        else:
            self._render()


# --- Top bar -----------------------------------------------------------------------
class TopBar(ctk.CTkFrame):
    """Kiri: pill sumber + menu kamera saat Kamera aktif. Kanan: Simpan hasil."""

    def __init__(self, master: Any, on_select_input: Callable[[InputKind], None],
                 on_camera_change: Callable[[], None], on_save: Callable[[], None]) -> None:
        super().__init__(master, height=theme.TOP_BAR_HEIGHT, corner_radius=0, fg_color=theme.BG_SURFACE)
        self.grid_propagate(False)
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(2, weight=1)

        self.sources = SegmentedPill(
            self, SOURCES, command=lambda kind: on_select_input(kind),  # type: ignore[arg-type]
            value="photo", fill=False, equal_width=False, segment_padding=18, height=36,
        )
        self.sources.grid(row=0, column=0, padx=(theme.PAD, theme.GAP))

        # Nama perangkat asli dari Windows (seperti pemilih kamera di aplikasi video call).
        self._on_camera_change = on_camera_change
        self._camera_labels: list[str] = []
        self._camera_result: list[list[str] | None] = []
        self._camera_loading = False
        self.camera_menu = ctk.CTkOptionMenu(
            self, values=["Mencari kamera..."], width=210, dynamic_resizing=False,
            command=self._camera_selected, **theme.option_menu(),
        )
        theme.make_focusable(self.camera_menu, activate=self.camera_menu._open_dropdown_menu)

        self.save_button = ctk.CTkButton(
            self, text="Simpan hasil", image=icon("save", theme.ACTION_PRIMARY_FG), compound="left",
            width=136, command=on_save, **theme.primary_button(),
        )
        self.save_button.grid(row=0, column=3, padx=theme.PAD)
        theme.make_focusable(self.save_button)
        self.set_save_enabled(False)

    @property
    def camera_index(self) -> int:
        """Indeks OpenCV kamera terpilih (urutan sama dengan daftar nama DirectShow)."""
        label = self.camera_menu.get()
        return self._camera_labels.index(label) if label in self._camera_labels else 0

    @property
    def camera_name(self) -> str:
        label = self.camera_menu.get()
        return label if label in self._camera_labels else "kamera"

    @property
    def has_camera(self) -> bool:
        return bool(self._camera_labels)

    @property
    def camera_loading(self) -> bool:
        return self._camera_loading

    def refresh_cameras(self) -> None:
        """Muat ulang daftar kamera di thread latar (perangkat bisa dicolok atau dicabut)."""
        if self._camera_loading:
            return
        self._camera_loading = True
        if not self._camera_labels:
            self.camera_menu.configure(values=["Mencari kamera..."], state="disabled")
            self.camera_menu.set("Mencari kamera...")
        load_camera_names_async(self._camera_result.append)
        self.after(50, self._poll_cameras)

    def _poll_cameras(self) -> None:
        if not self._camera_result:
            self.after(50, self._poll_cameras)
            return
        names = self._camera_result.pop()
        self._camera_result.clear()
        self._camera_loading = False
        previous = self.camera_menu.get()
        self._camera_labels = camera_labels(names)
        if not self._camera_labels:
            self.camera_menu.configure(values=["Tidak ada kamera"], state="disabled")
            self.camera_menu.set("Tidak ada kamera")
            return
        self.camera_menu.configure(values=self._camera_labels, state="normal")
        self.camera_menu.set(previous if previous in self._camera_labels else self._camera_labels[0])

    def _camera_selected(self, _label: str) -> None:
        self._on_camera_change()

    def set_active_input(self, kind: InputKind) -> None:
        self.sources.set(kind)
        if kind in ("live_camera", "live_camera_record"):
            if not self.camera_menu.winfo_ismapped():
                self.refresh_cameras()
            self.camera_menu.grid(row=0, column=1)
        else:
            self.camera_menu.grid_remove()

    def set_save_enabled(self, enabled: bool) -> None:
        theme.set_primary_enabled(self.save_button, enabled)
        self.save_button.configure(image=icon("save", theme.ACTION_PRIMARY_FG if enabled else theme.TEXT_DISABLED))


# --- Kanvas ---------------------------------------------------------------------------
class CanvasArea(ctk.CTkFrame):
    """Banner, panel Asli/Hasil (responsive), drop zone, dan bar transport."""

    def __init__(
        self,
        master: Any,
        on_add_media: Callable[[], None],
        on_replace: Callable[[], None],
        on_play_pause: Callable[[], None],
        on_seek: Callable[[int], None],
        on_loop: Callable[[bool], None],
        on_stop_record: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(master, corner_radius=0, fg_color=theme.BG_WINDOW)
        self._on_add_media = on_add_media
        self._on_seek = on_seek
        self._on_loop = on_loop
        self._on_stop_record = on_stop_record
        self._seek_dragging = False
        self._total_frames = 0
        self._fps = 0.0
        self._loop = False
        self._stacked: bool | None = None
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # Banner pesan.
        self._banner = ctk.CTkFrame(self, fg_color=theme.BG_SURFACE, border_color=theme.TEXT_PRIMARY,
                                    border_width=1, corner_radius=theme.RADIUS)
        self._banner.grid_columnconfigure(1, weight=1)
        self._banner_icon = ctk.CTkLabel(self._banner, text="", width=20)
        self._banner_icon.grid(row=0, column=0, padx=(theme.PAD, 6), pady=theme.GAP)
        self._banner_text = ctk.CTkLabel(self._banner, text="", anchor="w", justify="left", wraplength=420,
                                         **theme.label("body"))
        self._banner_text.grid(row=0, column=1, sticky="w", pady=theme.GAP)
        self._banner_actions = ctk.CTkFrame(self._banner, fg_color="transparent")
        self._banner_actions.grid(row=0, column=2, padx=theme.GAP, pady=6)
        self._banner.bind("<Configure>", self._on_banner_resize, add="+")

        # Panel Asli dan Hasil.
        self._panels = ctk.CTkFrame(self, fg_color="transparent")
        self._panels.grid(row=1, column=0, sticky="nsew")
        self._before_panel, self._before, before_header = self._panel("Asli")
        self._after_panel, self._after, _ = self._panel("Hasil")
        self._replace = ctk.CTkButton(before_header, text="Ganti", width=64, command=on_replace, **theme.small_button())
        theme.make_focusable(self._replace)
        self._panels.bind("<Configure>", self._on_panels_resize, add="+")

        # Transport.
        self._transport = ctk.CTkFrame(self, fg_color="transparent")
        self._transport.grid_columnconfigure(1, weight=1)
        style = theme.secondary_button()
        style.update(width=116)
        self._play = ctk.CTkButton(self._transport, text="Putar", image=icon("play"), compound="left",
                                   command=on_play_pause, **style)
        self._play.grid(row=0, column=0, padx=(0, theme.GAP))
        theme.make_focusable(self._play)
        self._seek = ctk.CTkSlider(self._transport, from_=0, to=1, number_of_steps=1, command=self._on_drag,
                                   **theme.slider())
        self._seek.grid(row=0, column=1, sticky="ew", padx=theme.GAP)
        self._seek._canvas.bind("<ButtonPress-1>", lambda _e: self._set_dragging(True), add="+")
        self._seek._canvas.bind("<ButtonRelease-1>", lambda _e: self._release(), add="+")
        theme.make_focusable(self._seek, activate=lambda: None, step=self._seek_step)
        self._time = ctk.CTkLabel(self._transport, text="00:00 / 00:00", width=104, **theme.label("mono"))
        self._time.grid(row=0, column=2, padx=theme.GAP)
        loop_style = theme.secondary_button()
        loop_style.update(width=88)
        self._loop_button = ctk.CTkButton(self._transport, text="Ulangi", command=lambda: self._on_loop(not self._loop),
                                          **loop_style)
        self._loop_button.grid(row=0, column=3)
        theme.make_focusable(self._loop_button)

        self._record_info = ctk.CTkLabel(self._transport, text="", anchor="w", **theme.label("mono"))
        self._record_info.grid(row=0, column=1, sticky="w", padx=theme.GAP)
        self._stop_record_btn = ctk.CTkButton(
            self._transport,
            text="Berhenti & Simpan",
            width=140,
            command=lambda: self._on_stop_record() if self._on_stop_record is not None else None,
            **theme.primary_button(),
        )
        self._stop_record_btn.grid(row=0, column=3)
        theme.make_focusable(self._stop_record_btn)

    def _panel(self, title: str) -> tuple[ctk.CTkFrame, ImageHolder, ctk.CTkFrame]:
        panel = ctk.CTkFrame(self._panels, fg_color=theme.BG_SURFACE, border_color=theme.BORDER_DIVIDER,
                             border_width=1, corner_radius=theme.RADIUS)
        panel.grid_columnconfigure(0, weight=1)
        panel.grid_rowconfigure(1, weight=1)
        header = ctk.CTkFrame(panel, fg_color="transparent", height=30)
        header.grid(row=0, column=0, sticky="ew", padx=theme.PAD, pady=(theme.GAP, 4))
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(header, text=title, anchor="w", **theme.label("bold")).grid(row=0, column=0, sticky="w")
        holder = ImageHolder(panel)
        holder.grid(row=1, column=0, sticky="nsew", padx=theme.GAP, pady=(0, theme.GAP))
        return panel, holder, header

    # --- Responsive ------------------------------------------------------------------------
    def _on_banner_resize(self, event: Any) -> None:
        logical_w = event.width / scaling_of(self)
        actions_w = self._banner_actions.winfo_width() / scaling_of(self)
        wrap = max(160, round(logical_w - actions_w - 72))
        self._banner_text.configure(wraplength=wrap)

    def _on_panels_resize(self, event: Any) -> None:
        stacked = event.width / scaling_of(self) < theme.STACK_BREAKPOINT
        if stacked == self._stacked:
            return
        self._stacked = stacked
        gap = theme.GAP // 2
        for index in range(2):
            self._panels.grid_columnconfigure(index, weight=0, uniform="")
            self._panels.grid_rowconfigure(index, weight=0, uniform="")
        if stacked:
            self._panels.grid_columnconfigure(0, weight=1)
            self._panels.grid_rowconfigure((0, 1), weight=1, uniform="panel")
            self._before_panel.grid(row=0, column=0, sticky="nsew", padx=0, pady=(0, gap))
            self._after_panel.grid(row=1, column=0, sticky="nsew", padx=0, pady=(gap, 0))
        else:
            self._panels.grid_rowconfigure(0, weight=1)
            self._panels.grid_columnconfigure((0, 1), weight=1, uniform="panel")
            self._before_panel.grid(row=0, column=0, sticky="nsew", padx=(0, gap), pady=0)
            self._after_panel.grid(row=0, column=1, sticky="nsew", padx=(gap, 0), pady=0)

    # --- State -------------------------------------------------------------------------
    def show_empty(self, kind: InputKind) -> None:
        title, button, caption = DROP_TEXT[kind]
        self._before.show_dropzone(title, button, caption, self._on_add_media)
        self._after.show_text("Hasil muncul di sini.")
        self._replace.grid_remove()
        self.configure_transport(None)

    def show_loading(self, message: str) -> None:
        self._before.show_text(message)
        self._after.show_text(message)
        self._replace.grid_remove()

    def show_frames(self, before_bgr: np.ndarray, after_bgr: np.ndarray) -> None:
        self._before.show_rgb(bgr_to_rgb(before_bgr))
        self._after.show_rgb(bgr_to_rgb(after_bgr))

    def set_replace_label(self, text: str | None) -> None:
        """Tombol di header Asli: `Ganti` untuk file, `Matikan` untuk kamera, None untuk sembunyi."""
        if text is None:
            self._replace.grid_remove()
        else:
            self._replace.configure(text=text)
            self._replace.grid(row=0, column=1, sticky="e")

    def show_banner(self, message: str, actions: Sequence[tuple[str, Callable[[], None]]],
                    kind: Literal["error", "info"] = "error") -> None:
        """Error diawali "Gagal:" dan ikon error, jadi tidak bergantung pada warna."""
        is_error = kind == "error"
        self._banner.configure(border_color=theme.TEXT_PRIMARY if is_error else theme.BORDER_DIVIDER)
        self._banner_icon.configure(image=icon("error" if is_error else "info"))
        self._banner_text.configure(text=f"Gagal: {message}" if is_error else message)
        for child in self._banner_actions.winfo_children():
            child.destroy()
        for index, (text, callback) in enumerate(actions):
            button = ctk.CTkButton(self._banner_actions, text=text, width=96, command=callback, **theme.small_button())
            button.grid(row=0, column=index, padx=(0 if index == 0 else 6, 0))
            theme.make_focusable(button)
        self._banner.grid(row=0, column=0, sticky="ew", pady=(0, theme.GAP))

    def hide_banner(self) -> None:
        self._banner.grid_remove()

    # --- Transport ---------------------------------------------------------------------
    def configure_transport(self, kind: TransportKind | None) -> None:
        if kind is None:
            self._transport.grid_remove()
            return
        for widget in (self._seek, self._time, self._loop_button, self._record_info, self._stop_record_btn):
            widget.grid_remove()
        if kind == "video":
            self._seek.grid()
            self._time.grid()
            self._loop_button.grid()
        elif kind == "record":
            self._record_info.grid()
            self._stop_record_btn.grid()
        self._transport.grid(row=2, column=0, sticky="ew", pady=(theme.GAP, 0))

    def update_video(self, playing: bool, current: int, total: int, fps: float, loop: bool) -> None:
        self._play.configure(text="Jeda" if playing else "Putar", image=icon("pause" if playing else "play"))
        self._total_frames, self._fps = max(0, total), fps
        if total > 1:
            if self._seek.cget("to") != total - 1:
                self._seek.configure(to=total - 1, number_of_steps=total - 1)
            if not self._seek_dragging:
                self._seek.set(min(current, total - 1))
        if fps > 0:
            self._time.configure(text=f"{format_time(current / fps)} / {format_time(total / fps)}")
        if loop != self._loop:
            self._loop = loop
            self._loop_button.configure(
                fg_color=theme.BG_SELECTED if loop else theme.BG_SURFACE,
                border_color=theme.ACTION_PRIMARY_BG if loop else theme.BORDER_CONTROL,
                font=theme.font_body_bold() if loop else theme.font_body(),
            )

    def update_camera(self, frozen: bool) -> None:
        self._play.configure(text="Lanjutkan" if frozen else "Bekukan", image=icon("play" if frozen else "pause"))

    def update_record(self, active: bool, paused: bool, elapsed_seconds: float, bytes_written: int) -> None:
        size_mb = bytes_written / (1024 * 1024)
        if active:
            self._play.configure(
                text="Lanjut rekam" if paused else "Jeda rekam",
                image=icon("play" if paused else "pause"),
            )
            status_word = "Dijeda " if paused else "Merekam"
            self._record_info.configure(text=f"{status_word}  {format_time(elapsed_seconds)}  |  {size_mb:.1f} MB")
            theme.set_primary_enabled(self._stop_record_btn, True)
        else:
            self._play.configure(text="Rekam lagi", image=icon("record"))
            self._record_info.configure(text=f"Selesai  {format_time(elapsed_seconds)}  |  {size_mb:.1f} MB")
            theme.set_primary_enabled(self._stop_record_btn, False)

    def _set_dragging(self, value: bool) -> None:
        self._seek_dragging = value

    def _on_drag(self, _value: float) -> None:
        if not self._seek_dragging:
            self._on_seek(int(round(self._seek.get())))

    def _release(self) -> None:
        self._seek_dragging = False
        self._on_seek(int(round(self._seek.get())))

    def _seek_step(self, direction: int) -> None:
        if self._total_frames <= 1:
            return
        jump = max(1, int(round(self._fps))) if self._fps > 0 else 1
        target = min(max(0, int(self._seek.get()) + direction * jump), self._total_frames - 1)
        self._seek.set(target)
        self._on_seek(target)


# --- Status bar -------------------------------------------------------------------------
class StatusBar(ctk.CTkFrame):
    """Baris bawah: status teks dan angka terukur. `--` saat belum ada media."""

    def __init__(self, master: Any) -> None:
        super().__init__(master, height=theme.STATUS_BAR_HEIGHT, corner_radius=0, fg_color=theme.BG_SURFACE)
        self.grid_propagate(False)
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)
        self._state = ctk.CTkLabel(self, text="Siap", anchor="w", text_color=theme.TEXT_PRIMARY,
                                   font=theme.font_caption())
        self._state.grid(row=0, column=0, padx=(theme.PAD, theme.PAD))
        self._metrics = ctk.CTkLabel(self, text="", anchor="w", **theme.label("mono"))
        self._metrics.grid(row=0, column=1, sticky="w")
        self.set_metrics(None, None, None, None)

    def set_state(self, text: str) -> None:
        self._state.configure(text=text)

    def set_metrics(self, resolution: tuple[int, int] | None, process_ms: float | None,
                    fps: float | None, otsu: int | None) -> None:
        parts = [
            "--" if resolution is None else f"{resolution[0]} x {resolution[1]}",
            "-- ms" if process_ms is None else f"{process_ms:.1f} ms",
            "-- FPS" if fps is None else f"{fps:.0f} FPS",
        ]
        if otsu is not None:
            parts.append(f"Otsu T {otsu}")
        self._metrics.configure(text="      ".join(parts))
