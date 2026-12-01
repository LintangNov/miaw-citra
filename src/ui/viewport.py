"""Area tengah desktop-ui: bilah sumber input, panel Before/After, banner, dan transport video."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any, Literal

import customtkinter as ctk
import cv2
import numpy as np
from PIL import Image

from src.ui import theme

InputKind = Literal["photo", "video_file", "live_camera", "live_video"]
TransportKind = Literal["video", "camera"]
Status = Literal["EMPTY", "LOADING", "FOTO", "LIVE", "PLAYING", "PAUSED", "EXPORT", "ERROR"]

EMPTY_MESSAGE = (
    "Pilih sumber input di bilah atas: unggah foto, unggah video, atau aktifkan live kamera."
)


# --- Helper gambar -------------------------------------------------------------
def fit_size(src_w: int, src_h: int, box_w: int, box_h: int) -> tuple[int, int]:
    """Ukuran terbesar yang muat di dalam kotak dengan rasio aspek sumber terjaga."""
    if src_w <= 0 or src_h <= 0 or box_w <= 1 or box_h <= 1:
        return 0, 0
    scale = min(box_w / src_w, box_h / src_h)
    return max(1, int(src_w * scale)), max(1, int(src_h * scale))


def rgb_to_ctk_image(rgb: np.ndarray, widget: Any, box_w: int, box_h: int) -> ctk.CTkImage | None:
    """Mengubah array RGB uint8 menjadi CTkImage yang pas di kotak `box_w x box_h` piksel layar."""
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
    """Kotak tampilan gambar. Label diletakkan dengan `place` agar ukuran gambar tidak mendorong layout."""

    def __init__(
        self,
        master: Any,
        fg_color: str = theme.BG_SUBTLE,
        on_resize: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(master, fg_color=fg_color, corner_radius=theme.RADIUS_BADGE)
        # Teks dan gambar memakai label terpisah: CTkLabel tidak bisa melepas gambar
        # dengan `image=None`, jadi label gambar cukup disembunyikan.
        self._text_label = ctk.CTkLabel(self, text="", **theme.label_style("muted"))
        self._image_label = ctk.CTkLabel(self, text="")
        self._text_label.place(relx=0.5, rely=0.5, anchor="center")
        self._image: ctk.CTkImage | None = None
        self._rgb: np.ndarray | None = None
        self._resize_job: str | None = None
        self._resize_callback = on_resize
        self.bind("<Configure>", self._on_resize, add="+")

    def pixel_size(self) -> tuple[int, int]:
        """Ukuran area gambar dalam piksel layar."""
        return max(1, self.winfo_width() - 4), max(1, self.winfo_height() - 4)

    def show_text(self, text: str) -> None:
        self._rgb = None
        self._image_label.place_forget()
        self._text_label.configure(text=text)
        self._text_label.place(relx=0.5, rely=0.5, anchor="center")

    def show_rgb(self, rgb: np.ndarray) -> None:
        self._rgb = rgb
        self._render()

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
        self._resize_job = self.after(60, self._render_after_resize)

    def _render_after_resize(self) -> None:
        self._resize_job = None
        if self._resize_callback is not None:
            self._resize_callback()
        else:
            self._render()


# --- Bilah sumber input ----------------------------------------------------------
class InputHeader(ctk.CTkFrame):
    """Bilah atas: judul, 4 tombol sumber input, pilihan kamera, status, dan tombol Simpan Hasil."""

    def __init__(
        self,
        master: Any,
        on_select_input: Callable[[InputKind], None],
        on_save: Callable[[], None],
    ) -> None:
        super().__init__(master, **theme.panel_style())
        self._on_select_input = on_select_input

        title = ctk.CTkLabel(self, text="miaw-citra", **theme.label_style("title"))
        title.grid(row=0, column=0, padx=(theme.PANEL_PAD, 20), pady=theme.PANEL_PAD)

        source_label = ctk.CTkLabel(self, text="Sumber:", **theme.label_style("muted"))
        source_label.grid(row=0, column=1, padx=(0, theme.ROW_GAP))

        self._input_buttons: dict[InputKind, ctk.CTkButton] = {}
        labels: list[tuple[InputKind, str]] = [
            ("photo", "Unggah Foto"),
            ("video_file", "Unggah Video"),
            ("live_camera", "Live Kamera"),
            ("live_video", "Live Video"),
        ]
        for index, (kind, text) in enumerate(labels):
            button = ctk.CTkButton(
                self,
                text=text,
                width=112,
                command=lambda k=kind: self._on_select_input(k),
                **theme.secondary_button_style(),
            )
            button.grid(row=0, column=2 + index, padx=(0, 6))
            theme.make_focusable(button)
            self._input_buttons[kind] = button

        self.camera_menu = ctk.CTkOptionMenu(
            self,
            values=["Kamera 0", "Kamera 1", "Kamera 2", "Kamera 3"],
            width=104,
            **theme.option_menu_style(),
        )
        self.camera_menu.grid(row=0, column=6, padx=(0, theme.ROW_GAP))
        theme.make_focusable(self.camera_menu, activate=self.camera_menu._open_dropdown_menu)

        self.grid_columnconfigure(7, weight=1)

        status_box = ctk.CTkFrame(self, fg_color="transparent")
        status_box.grid(row=0, column=8, padx=theme.ROW_GAP)
        self._status_dot = ctk.CTkFrame(
            status_box, width=10, height=10, corner_radius=5, fg_color=theme.BORDER_CONTROL
        )
        self._status_dot.grid(row=0, column=0, padx=(0, 6))
        self._status_label = ctk.CTkLabel(
            status_box, text="EMPTY", width=96, anchor="w", **theme.label_style("mono")
        )
        self._status_label.grid(row=0, column=1)

        self.save_button = ctk.CTkButton(
            self, text="Simpan Hasil", width=120, command=on_save, **theme.primary_button_style()
        )
        self.save_button.grid(row=0, column=9, padx=(0, theme.PANEL_PAD))
        theme.make_focusable(self.save_button)
        theme.set_primary_enabled(self.save_button, False)

    @property
    def camera_index(self) -> int:
        return int(self.camera_menu.get().split()[-1])

    def set_active_input(self, kind: InputKind | None) -> None:
        for button_kind, button in self._input_buttons.items():
            style = (
                theme.selected_button_style()
                if button_kind == kind
                else theme.secondary_button_style()
            )
            style.pop("font", None)
            style.pop("height", None)
            button.configure(**style)

    def set_status(self, status: Status, detail: str = "") -> None:
        """Menampilkan status teks + titik warna. Status tidak hanya dibedakan lewat warna."""
        dot_color = {
            "LIVE": theme.ACCENT_SIGNAL,
            "PLAYING": theme.ACCENT_SIGNAL,
            "EXPORT": theme.ACCENT_SIGNAL,
            "ERROR": theme.STATUS_ERROR,
        }.get(status, theme.BORDER_CONTROL)
        text_color = theme.STATUS_ERROR if status == "ERROR" else theme.TEXT_MUTED
        self._status_dot.configure(fg_color=dot_color)
        self._status_label.configure(text=f"{status} {detail}".strip(), text_color=text_color)

    def set_save_enabled(self, enabled: bool) -> None:
        theme.set_primary_enabled(self.save_button, enabled)


# --- Panggung viewport ------------------------------------------------------------
class ViewportStage(ctk.CTkFrame):
    """Banner pesan, dua panel Before/After, empty state, dan bar transport video/kamera."""

    def __init__(
        self,
        master: Any,
        on_select_input: Callable[[InputKind], None],
        on_play_pause: Callable[[], None],
        on_seek: Callable[[int], None],
        on_loop: Callable[[bool], None],
    ) -> None:
        super().__init__(master, fg_color="transparent")
        self._on_seek = on_seek
        self._seek_dragging = False
        self._total_frames = 0
        self._fps = 0.0

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # Banner pesan (error atau info), disembunyikan default.
        self._banner = ctk.CTkFrame(
            self, fg_color=theme.STATUS_ERROR_BG, border_color=theme.STATUS_ERROR,
            border_width=1, corner_radius=theme.RADIUS_BUTTON,
        )
        self._banner.grid_columnconfigure(0, weight=1)
        self._banner_label = ctk.CTkLabel(
            self._banner, text="", anchor="w", justify="left", wraplength=640,
            **theme.label_style("body"),
        )
        self._banner_label.grid(row=0, column=0, sticky="w", padx=theme.PANEL_PAD, pady=theme.ROW_GAP)
        self._banner_actions = ctk.CTkFrame(self._banner, fg_color="transparent")
        self._banner_actions.grid(row=0, column=1, padx=(0, theme.ROW_GAP), pady=theme.ROW_GAP)

        # Panel Before/After.
        panels = ctk.CTkFrame(self, fg_color="transparent")
        panels.grid(row=1, column=0, sticky="nsew")
        panels.grid_columnconfigure((0, 1), weight=1, uniform="viewport")
        panels.grid_rowconfigure(0, weight=1)
        self._before = self._build_panel(panels, "Citra Asli (Before)", column=0)
        self._after = self._build_panel(panels, "Hasil Olahan (After)", column=1)

        # Empty state di tengah kedua panel.
        self._empty = ctk.CTkFrame(panels, **theme.panel_style())
        empty_text = ctk.CTkLabel(
            self._empty, text=EMPTY_MESSAGE, wraplength=380, justify="center",
            **theme.label_style("body"),
        )
        empty_text.grid(row=0, column=0, columnspan=3, padx=20, pady=(18, 12))
        quick_actions: list[tuple[str, InputKind]] = [
            ("Pilih Foto", "photo"),
            ("Pilih Video", "video_file"),
            ("Buka Kamera", "live_camera"),
        ]
        for index, (text, kind) in enumerate(quick_actions):
            button = ctk.CTkButton(
                self._empty, text=text, width=110,
                command=lambda k=kind: on_select_input(k),
                **(theme.primary_button_style() if index == 0 else theme.secondary_button_style()),
            )
            button.grid(row=1, column=index, padx=(20 if index == 0 else 4, 20 if index == 2 else 4), pady=(0, 18))
            theme.make_focusable(button)

        # Bar transport.
        self._transport = ctk.CTkFrame(self, **theme.panel_style())
        self._transport.grid_columnconfigure(1, weight=1)
        self._play_button = ctk.CTkButton(
            self._transport, text="Jeda", width=96, command=on_play_pause,
            **theme.secondary_button_style(),
        )
        self._play_button.grid(row=0, column=0, padx=theme.PANEL_PAD, pady=theme.ROW_GAP)
        theme.make_focusable(self._play_button)

        self._seek = ctk.CTkSlider(
            self._transport, from_=0, to=1, number_of_steps=1,
            command=self._on_seek_drag, **theme.slider_style(),
        )
        self._seek.grid(row=0, column=1, sticky="ew", padx=theme.ROW_GAP)
        self._seek._canvas.bind("<ButtonPress-1>", self._on_seek_press, add="+")
        self._seek._canvas.bind("<ButtonRelease-1>", self._on_seek_release, add="+")
        theme.make_focusable(self._seek, activate=lambda: None, step=self._seek_step)

        self._time_label = ctk.CTkLabel(
            self._transport, text="00:00 / 00:00", width=104, **theme.label_style("mono")
        )
        self._time_label.grid(row=0, column=2, padx=theme.ROW_GAP)

        self._loop_var = ctk.BooleanVar(value=False)
        self._loop_check = ctk.CTkCheckBox(
            self._transport, text="Ulangi", variable=self._loop_var,
            command=lambda: on_loop(bool(self._loop_var.get())), **theme.checkbox_style(),
        )
        self._loop_check.grid(row=0, column=3, padx=(theme.ROW_GAP, theme.PANEL_PAD))
        theme.make_focusable(self._loop_check, activate=self._loop_check.toggle)

        self.show_empty()

    def _build_panel(self, master: Any, title: str, column: int) -> ImageHolder:
        panel = ctk.CTkFrame(master, **theme.panel_style())
        panel.grid(
            row=0, column=column, sticky="nsew",
            padx=(0, theme.REGION_GAP // 2) if column == 0 else (theme.REGION_GAP // 2, 0),
        )
        panel.grid_columnconfigure(0, weight=1)
        panel.grid_rowconfigure(1, weight=1)
        header = ctk.CTkLabel(panel, text=title, anchor="w", **theme.label_style("section"))
        header.grid(row=0, column=0, sticky="ew", padx=theme.PANEL_PAD, pady=(theme.ROW_GAP, 4))
        holder = ImageHolder(panel)
        holder.grid(row=1, column=0, sticky="nsew", padx=theme.ROW_GAP, pady=(0, theme.ROW_GAP))
        return holder

    # --- State tampilan ---------------------------------------------------------
    def show_empty(self) -> None:
        self._before.show_text("Belum ada citra")
        self._after.show_text("Belum ada citra")
        self._empty.place(relx=0.5, rely=0.5, anchor="center")
        self._empty.lift()
        self.configure_transport(None)

    def show_loading(self, message: str) -> None:
        self._empty.place_forget()
        self._before.show_text(message)
        self._after.show_text(message)

    def show_frames(self, before_bgr: np.ndarray, after_bgr: np.ndarray) -> None:
        self._empty.place_forget()
        self._before.show_rgb(bgr_to_rgb(before_bgr))
        self._after.show_rgb(bgr_to_rgb(after_bgr))

    def show_banner(
        self,
        message: str,
        actions: Sequence[tuple[str, Callable[[], None]]],
        kind: Literal["error", "info"] = "error",
    ) -> None:
        """Banner inline. Error selalu diawali "Gagal:" agar tidak hanya bergantung pada warna."""
        if kind == "error":
            self._banner.configure(fg_color=theme.STATUS_ERROR_BG, border_color=theme.STATUS_ERROR)
            self._banner_label.configure(text=f"Gagal: {message}", text_color=theme.STATUS_ERROR)
        else:
            self._banner.configure(fg_color=theme.BG_SURFACE, border_color=theme.BORDER_DIVIDER)
            self._banner_label.configure(text=message, text_color=theme.TEXT_PRIMARY)
        for child in self._banner_actions.winfo_children():
            child.destroy()
        for index, (text, callback) in enumerate(actions):
            button = ctk.CTkButton(
                self._banner_actions, text=text, width=110, command=callback,
                **theme.secondary_button_style(),
            )
            button.grid(row=0, column=index, padx=(0 if index == 0 else 6, 0))
            theme.make_focusable(button)
        self._banner.grid(row=0, column=0, sticky="ew", pady=(0, theme.REGION_GAP))

    def hide_banner(self) -> None:
        self._banner.grid_remove()

    # --- Transport ---------------------------------------------------------------
    def configure_transport(self, kind: TransportKind | None) -> None:
        if kind is None:
            self._transport.grid_remove()
            return
        if kind == "camera":
            self._seek.grid_remove()
            self._time_label.grid_remove()
            self._loop_check.grid_remove()
        else:
            self._seek.grid()
            self._time_label.grid()
            self._loop_check.grid()
        self._transport.grid(row=2, column=0, sticky="ew", pady=(theme.REGION_GAP, 0))

    def update_video_transport(
        self, playing: bool, current_frame: int, total_frames: int, fps: float, loop: bool
    ) -> None:
        self._play_button.configure(text="Jeda" if playing else "Putar")
        self._total_frames = max(0, total_frames)
        self._fps = fps
        if total_frames > 1:
            if self._seek.cget("to") != total_frames - 1:
                self._seek.configure(to=total_frames - 1, number_of_steps=total_frames - 1)
            if not self._seek_dragging:
                self._seek.set(min(current_frame, total_frames - 1))
        if fps > 0:
            self._time_label.configure(
                text=f"{format_time(current_frame / fps)} / {format_time(total_frames / fps)}"
            )
        if bool(self._loop_var.get()) != loop:
            self._loop_var.set(loop)

    def update_camera_transport(self, frozen: bool) -> None:
        self._play_button.configure(text="Lanjutkan" if frozen else "Bekukan")

    def _on_seek_press(self, _event: Any) -> None:
        self._seek_dragging = True

    def _on_seek_drag(self, _value: float) -> None:
        if not self._seek_dragging:
            self._on_seek(int(round(self._seek.get())))

    def _on_seek_release(self, _event: Any) -> None:
        self._seek_dragging = False
        self._on_seek(int(round(self._seek.get())))

    def _seek_step(self, direction: int) -> None:
        """Panah kiri/kanan menggeser 1 detik video."""
        if self._total_frames <= 1:
            return
        jump = max(1, int(round(self._fps))) if self._fps > 0 else 1
        target = min(max(0, int(self._seek.get()) + direction * jump), self._total_frames - 1)
        self._seek.set(target)
        self._on_seek(target)
