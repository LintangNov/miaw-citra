"""Dock bawah desktop-ui: histogram Before/After, toggle Grayscale/RGB, Otsu T, dan metrik nyata."""

from __future__ import annotations

from types import ModuleType
from typing import Any

import customtkinter as ctk
import numpy as np

from src.ui import theme
from src.ui.viewport import ImageHolder

MODE_LABELS = {"Grayscale": "grayscale", "RGB": "rgb"}


def _format_number(value: float | None, digits: int = 1) -> str:
    return "--" if value is None else f"{value:.{digits}f}"


class HistogramDock(ctk.CTkFrame):
    """Dua kanvas histogram berdampingan dengan statistik Mean dan Std Dev di bawahnya."""

    def __init__(self, master: Any) -> None:
        super().__init__(master, height=theme.HISTOGRAM_DOCK_HEIGHT, **theme.panel_style())
        self.grid_propagate(False)
        self.grid_columnconfigure((0, 1), weight=1, uniform="hist")
        self.grid_rowconfigure(2, weight=1)

        self._module: ModuleType | None = None
        self._frames: tuple[np.ndarray, np.ndarray, int | None] | None = None
        self._failed = False

        # Header dock.
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, columnspan=2, sticky="ew", padx=theme.PANEL_PAD, pady=(theme.ROW_GAP, 4))
        header.grid_columnconfigure(3, weight=1)

        ctk.CTkLabel(header, text="Histogram", **theme.label_style("section")).grid(
            row=0, column=0, padx=(0, theme.PANEL_PAD)
        )
        self._mode = ctk.CTkSegmentedButton(
            header, values=list(MODE_LABELS), width=170,
            command=lambda _value: self._rerender(), **theme.segmented_style(),
        )
        self._mode.set("Grayscale")
        self._mode.grid(row=0, column=1, padx=(0, theme.PANEL_PAD))
        for button in self._mode._buttons_dict.values():
            theme.make_focusable(button)

        self._otsu_label = ctk.CTkLabel(
            header, text="", text_color=theme.ACCENT_SIGNAL, font=theme.font_mono()
        )
        self._otsu_label.grid(row=0, column=2)

        self._metrics_label = ctk.CTkLabel(header, text="", **theme.label_style("mono"))
        self._metrics_label.grid(row=0, column=4, sticky="e")
        self.set_metrics(None, None, None)

        # Baris error (disembunyikan default).
        self._error_row = ctk.CTkFrame(
            self, fg_color=theme.STATUS_ERROR_BG, border_color=theme.STATUS_ERROR,
            border_width=1, corner_radius=theme.RADIUS_BUTTON,
        )
        self._error_row.grid_columnconfigure(0, weight=1)
        self._error_label = ctk.CTkLabel(
            self._error_row, text="", anchor="w", text_color=theme.STATUS_ERROR, font=theme.font_body(),
        )
        self._error_label.grid(row=0, column=0, sticky="w", padx=theme.PANEL_PAD, pady=6)
        retry = ctk.CTkButton(
            self._error_row, text="Coba Lagi", width=96, command=self._retry,
            **theme.secondary_button_style(),
        )
        retry.grid(row=0, column=1, padx=(0, 6), pady=6)
        theme.make_focusable(retry)

        # Dua kanvas histogram.
        self._canvases: list[ImageHolder] = []
        self._stats_labels: list[ctk.CTkLabel] = []
        for column, title in enumerate(("Histogram Before", "Histogram After")):
            cell = ctk.CTkFrame(self, fg_color="transparent")
            cell.grid(
                row=2, column=column, sticky="nsew",
                padx=(theme.PANEL_PAD, theme.REGION_GAP // 2) if column == 0 else (theme.REGION_GAP // 2, theme.PANEL_PAD),
                pady=(0, theme.ROW_GAP),
            )
            cell.grid_columnconfigure(0, weight=1)
            cell.grid_rowconfigure(1, weight=1)
            ctk.CTkLabel(cell, text=title, anchor="w", **theme.label_style("muted")).grid(
                row=0, column=0, sticky="w"
            )
            stats = ctk.CTkLabel(cell, text="", anchor="e", **theme.label_style("mono"))
            stats.grid(row=0, column=0, sticky="e")
            canvas = ImageHolder(cell, fg_color=theme.BG_SURFACE, on_resize=self._rerender)
            canvas.grid(row=1, column=0, sticky="nsew")
            self._canvases.append(canvas)
            self._stats_labels.append(stats)

        self.show_empty()

    # --- API publik ---------------------------------------------------------------
    def show_empty(self) -> None:
        """State Empty: sumbu datar dan teks "Menunggu input citra"."""
        self._frames = None
        self._otsu_label.configure(text="")
        for stats in self._stats_labels:
            stats.configure(text="Mean: --  Std Dev: --")
        self._rerender()

    def update_frames(self, before_bgr: np.ndarray, after_bgr: np.ndarray, otsu: int | None) -> None:
        self._frames = (before_bgr, after_bgr, otsu)
        self._otsu_label.configure(text="" if otsu is None else f"Ambang Otsu T: {otsu}")
        self._rerender()

    def set_metrics(
        self,
        fps: float | None,
        resolution: tuple[int, int] | None,
        process_ms: float | None,
    ) -> None:
        """Hanya menampilkan nilai terukur. Tanpa data, nilai ditampilkan `--`."""
        res_text = "--" if resolution is None else f"{resolution[0]}x{resolution[1]}"
        self._metrics_label.configure(
            text=f"FPS: {_format_number(fps)}   Resolusi: {res_text}   Waktu Proses: {_format_number(process_ms)} ms"
        )

    # --- Render -------------------------------------------------------------------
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
            mode = MODE_LABELS[self._mode.get()]
            if self._frames is None:
                for canvas in self._canvases:
                    width, height = canvas.pixel_size()
                    canvas.show_rgb(module.render_empty_histogram(width, height, theme="light"))
                return

            before, after, otsu = self._frames
            pairs = ((before, None), (after, otsu))
            for canvas, stats_label, (frame, threshold) in zip(self._canvases, self._stats_labels, pairs):
                data = module.compute_histogram(frame, otsu_threshold=threshold)
                width, height = canvas.pixel_size()
                canvas.show_rgb(
                    module.render_histogram_image(data, width, height, mode=mode, theme="light")
                )
                stats_label.configure(
                    text=f"Mean: {data.stats.mean:.1f}  Std Dev: {data.stats.std:.1f}"
                )
        except ImportError:
            self._show_error(
                "Modul histogram belum tersedia (src/analytics/histogram.py belum di-merge)."
            )
        except NotImplementedError:
            self._show_error("Fungsi histogram belum diimplementasikan di src/analytics/histogram.py.")
        except Exception as error:  # noqa: BLE001 - error render ditampilkan ke pengguna
            self._show_error(f"Render histogram gagal: {error}")

    def _show_error(self, message: str) -> None:
        self._failed = True
        self._error_label.configure(text=f"Gagal: {message}")
        self._error_row.grid(row=1, column=0, columnspan=2, sticky="ew", padx=theme.PANEL_PAD, pady=(0, 4))
        for canvas in self._canvases:
            canvas.show_text("Histogram tidak bisa ditampilkan")

    def _retry(self) -> None:
        self._failed = False
        self._module = None
        self._error_row.grid_remove()
        self._rerender()
