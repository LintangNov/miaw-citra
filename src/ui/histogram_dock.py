"""Panel histogram Asli/Hasil di bawah kanvas."""

from __future__ import annotations

from types import ModuleType
from typing import Any

import customtkinter as ctk
import numpy as np

from src.ui import theme
from src.ui.icons import icon
from src.ui.viewport import ImageHolder
from src.ui.widgets import SegmentedPill


class HistogramDock(ctk.CTkFrame):
    """Dua kanvas histogram berdampingan dengan ringkasan Mean dan Std."""

    def __init__(self, master: Any) -> None:
        super().__init__(
            master, height=theme.HISTOGRAM_HEIGHT, fg_color=theme.BG_SURFACE,
            border_color=theme.BORDER_DIVIDER, border_width=1, corner_radius=theme.RADIUS,
        )
        self.grid_propagate(False)
        self.grid_columnconfigure((0, 1), weight=1, uniform="hist")
        self.grid_rowconfigure(2, weight=1)

        self._module: ModuleType | None = None
        self._frames: tuple[np.ndarray, np.ndarray, int | None] | None = None
        self._failed = False

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, columnspan=2, sticky="ew", padx=theme.PAD, pady=(theme.GAP, 4))
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(header, text="Histogram", anchor="w", **theme.label("bold")).grid(row=0, column=0, sticky="w")
        self._mode = SegmentedPill(
            header, [("grayscale", "Grayscale", None), ("rgb", "RGB", None)],
            command=lambda _v: self._rerender(), height=30, fill=False, segment_padding=14,
        )
        self._mode.grid(row=0, column=1, sticky="e")

        self._error_row = ctk.CTkFrame(self, fg_color="transparent")
        self._error_row.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(self._error_row, text="", image=icon("error"), width=20).grid(row=0, column=0, padx=(0, 6))
        self._error_text = ctk.CTkLabel(self._error_row, text="", anchor="w", **theme.label("body"))
        self._error_text.grid(row=0, column=1, sticky="w")
        retry = ctk.CTkButton(self._error_row, text="Coba lagi", width=96, command=self._retry, **theme.secondary_button())
        retry.grid(row=0, column=2)
        theme.make_focusable(retry)

        self._canvases: list[ImageHolder] = []
        self._stats: list[ctk.CTkLabel] = []
        for column, title in enumerate(("Asli", "Hasil")):
            cell = ctk.CTkFrame(self, fg_color="transparent")
            cell.grid(
                row=2, column=column, sticky="nsew", pady=(0, theme.GAP),
                padx=(theme.PAD, theme.GAP // 2) if column == 0 else (theme.GAP // 2, theme.PAD),
            )
            cell.grid_columnconfigure(0, weight=1)
            cell.grid_rowconfigure(1, weight=1)
            ctk.CTkLabel(cell, text=title, anchor="w", **theme.label("caption")).grid(row=0, column=0, sticky="w")
            stats = ctk.CTkLabel(cell, text="", anchor="e", **theme.label("mono"))
            stats.grid(row=0, column=0, sticky="e")
            canvas = ImageHolder(cell, fg_color=theme.BG_SURFACE, on_resize=self._rerender)
            canvas.grid(row=1, column=0, sticky="nsew")
            self._canvases.append(canvas)
            self._stats.append(stats)
        self.show_empty()

    def show_empty(self) -> None:
        """State Empty: sumbu datar dan teks "Menunggu input citra"."""
        self._frames = None
        for stats in self._stats:
            stats.configure(text="Mean --   Std --")
        self._rerender()

    def update_frames(self, before_bgr: np.ndarray, after_bgr: np.ndarray, otsu: int | None) -> None:
        self._frames = (before_bgr, after_bgr, otsu)
        self._rerender()

    def _load_module(self) -> ModuleType:
        if self._module is None:
            from src.analytics import histogram

            self._module = histogram
        return self._module

    def _rerender(self) -> None:
        if self._failed:
            return
        try:
            module = self._load_module()
            if self._frames is None:
                for canvas in self._canvases:
                    canvas.show_rgb(module.render_empty_histogram(*canvas.pixel_size(), theme="light"))
                return
            before, after, otsu = self._frames
            mode = self._mode.get() or "grayscale"
            for canvas, stats, (frame, threshold) in zip(self._canvases, self._stats, ((before, None), (after, otsu))):
                data = module.compute_histogram(frame, otsu_threshold=threshold)
                canvas.show_rgb(module.render_histogram_image(data, *canvas.pixel_size(), mode=mode, theme="light"))
                stats.configure(text=f"Mean {data.stats.mean:.1f}   Std {data.stats.std:.1f}")
        except ImportError:
            self._show_error("modul histogram belum tersedia.")
        except NotImplementedError:
            self._show_error("fungsi histogram belum diimplementasikan.")
        except Exception as error:  # noqa: BLE001 - ditampilkan ke pengguna
            self._show_error(f"histogram tidak bisa dirender ({error}).")

    def _show_error(self, message: str) -> None:
        self._failed = True
        self._error_text.configure(text=f"Gagal: {message}")
        self._error_row.grid(row=1, column=0, columnspan=2, sticky="ew", padx=theme.PAD, pady=(0, 4))
        for canvas in self._canvases:
            canvas.show_text("")

    def _retry(self) -> None:
        self._failed = False
        self._module = None
        self._error_row.grid_remove()
        self._rerender()
