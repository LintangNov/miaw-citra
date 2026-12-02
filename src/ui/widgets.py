"""Komponen UI bersama: animasi ringan, SegmentedPill beranimasi, dan baris parameter."""

from __future__ import annotations

import time
import tkinter as tk
import tkinter.font as tkfont
from collections.abc import Callable, Mapping, Sequence
from typing import Any

import customtkinter as ctk

from src.engine.base import ParamSpec
from src.ui import theme
from src.ui.icons import photo

# Label ramah untuk nilai pilihan dari image-engine. Nilai aslinya tidak diubah.
CHOICE_LABELS: dict[str, str] = {
    "linear": "Linear", "contrast_stretch": "Stretch", "standard": "Standard", "clahe": "CLAHE",
    "none": "None", "salt_pepper": "Salt & Pepper", "gaussian": "Gaussian", "median": "Median",
    "mean": "Mean", "unsharp_mask": "Unsharp Mask", "laplacian": "Laplacian", "canny": "Canny",
    "sobel": "Sobel", "prewitt": "Prewitt", "otsu": "Otsu", "manual": "Manual",
    "adaptive_gaussian": "Adaptive",
}


def choice_label(value: str) -> str:
    return CHOICE_LABELS.get(value, value.replace("_", " ").capitalize())


# --- Animasi ------------------------------------------------------------------------
def ease_out(t: float) -> float:
    return 1 - (1 - t) ** 3


class Animation:
    """Animasi berbasis `after()` (~60 fps). `on_step(progress)` menerima nilai 0..1 yang sudah di-ease."""

    def __init__(self, widget: Any, duration_ms: int, on_step: Callable[[float], None],
                 on_done: Callable[[], None] | None = None) -> None:
        self._widget, self._duration = widget, max(1, duration_ms) / 1000
        self._on_step, self._on_done = on_step, on_done
        self._start = time.perf_counter()
        self._job: str | None = None
        self._tick()

    def _tick(self) -> None:
        t = min(1.0, (time.perf_counter() - self._start) / self._duration)
        self._on_step(ease_out(t))
        if t < 1.0 and self._widget.winfo_exists():
            self._job = self._widget.after(16, self._tick)
        else:
            self._job = None
            if self._on_done is not None:
                self._on_done()

    def cancel(self) -> None:
        if self._job is not None:
            self._widget.after_cancel(self._job)
            self._job = None


def animate(widget: Any, duration_ms: int, on_step: Callable[[float], None],
            on_done: Callable[[], None] | None = None) -> Animation:
    return Animation(widget, duration_ms, on_step, on_done)


def scaling_of(widget: Any) -> float:
    return ctk.ScalingTracker.get_widget_scaling(widget)


def rounded_rect(canvas: tk.Canvas, x1: float, y1: float, x2: float, y2: float, r: float, **kwargs: Any) -> int:
    """Persegi panjang membulat sebagai poligon halus."""
    r = max(0.0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    points = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
              x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return canvas.create_polygon(points, smooth=True, splinesteps=24, **kwargs)


# --- SegmentedPill --------------------------------------------------------------------
class SegmentedPill(tk.Canvas):
    """Segmented control: track abu-abu, seleksi putih yang bergeser halus (160ms).

    `options` berisi `(value, label, icon_name | None)`. `fill=True` mengikuti lebar
    yang diberikan layout; selain itu lebar mengikuti isi.
    """

    def __init__(
        self,
        master: Any,
        options: Sequence[tuple[str, str, str | None]],
        command: Callable[[str], None] | None = None,
        value: str | None = None,
        bg: str = theme.BG_SURFACE,
        height: int = theme.CONTROL_HEIGHT,
        fill: bool = True,
        equal_width: bool = True,
        fire_on_reselect: bool = False,
        allow_none: bool = False,
        segment_padding: int = 18,
    ) -> None:
        self._scale = scaling_of(master)
        super().__init__(master, height=round(height * self._scale), bg=bg, highlightthickness=0,
                         bd=0, takefocus=1, cursor="hand2")
        self._items = list(options)
        self._command = command
        self._fill, self._equal = fill, equal_width
        self._fire_on_reselect = fire_on_reselect
        self._padding = segment_padding
        self._font = tkfont.Font(family=theme.font_body().cget("family"), size=-round(13 * self._scale))
        self._value = value if value is not None or allow_none else self._items[0][0]
        self._hover: int | None = None
        self._indicator_x: tuple[float, float] | None = None
        self._anim: Animation | None = None
        self._focused = False
        self._spans: list[tuple[float, float]] = []

        # Lebar bawaan tk.Canvas (~378px) akan mendorong layout, jadi selalu ditetapkan.
        natural = round(self._natural_width() * self._scale)
        self.configure(width=natural if not fill else min(natural, round(120 * self._scale)))
        self.bind("<Configure>", lambda _e: self._redraw(snap=True))
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", lambda _e: self._set_hover(None))
        self.bind("<ButtonRelease-1>", self._on_click)
        self.bind("<Left>", lambda _e: self._step(-1))
        self.bind("<Right>", lambda _e: self._step(1))
        self.bind("<FocusIn>", lambda _e: self._set_focus(True))
        self.bind("<FocusOut>", lambda _e: self._set_focus(False))

    # --- API -----------------------------------------------------------------------
    def get(self) -> str | None:
        return self._value

    def set(self, value: str | None, animated: bool = True) -> None:
        """Menandai segmen terpilih tanpa memanggil `command`."""
        self._value = value
        self._move_indicator(animated)

    # --- Geometri ----------------------------------------------------------------------
    def _natural_width(self) -> float:
        return sum(self._segment_width(label, icon) for _v, label, icon in self._items) + 6

    def _segment_width(self, label: str, icon: str | None) -> float:
        text = self._font.measure(label) / self._scale
        return text + 2 * self._padding + (22 if icon else 0)

    def _layout(self) -> None:
        total = self.winfo_width() / self._scale
        inner = max(1.0, total - 6)
        natural = [self._segment_width(label, icon) for _v, label, icon in self._items]
        if self._equal:
            widths = [inner / len(natural)] * len(natural)
        else:
            extra = max(0.0, inner - sum(natural)) / len(natural)
            widths = [w + extra for w in natural]
        x, self._spans = 3.0, []
        for width in widths:
            self._spans.append((x, x + width))
            x += width

    def _index(self, value: str | None) -> int | None:
        return next((i for i, opt in enumerate(self._items) if opt[0] == value), None)

    # --- Gambar ----------------------------------------------------------------------------
    def _redraw(self, snap: bool = False) -> None:
        if self.winfo_width() <= 1:
            return
        self._layout()
        if snap or self._indicator_x is None:
            index = self._index(self._value)
            self._indicator_x = self._spans[index] if index is not None else None
        self._paint()

    def _paint(self) -> None:
        s = self._scale
        self.delete("all")
        width, height = self.winfo_width(), self.winfo_height()
        rounded_rect(self, 0, 0, width - 1, height - 1, theme.RADIUS_CONTROL * s, fill=theme.BG_TRACK,
                     outline=theme.BORDER_FOCUS if self._focused and theme._keyboard_navigation else theme.BG_TRACK,
                     width=2 if self._focused and theme._keyboard_navigation else 1)
        if self._hover is not None and self._items[self._hover][0] != self._value:
            x1, x2 = self._spans[self._hover]
            rounded_rect(self, x1 * s, 3 * s, x2 * s, height - 3 * s, (theme.RADIUS_CONTROL - 2) * s,
                         fill=theme.BG_HOVER, outline="")
        if self._indicator_x is not None:
            x1, x2 = self._indicator_x
            rounded_rect(self, x1 * s, 3 * s, x2 * s, height - 3 * s, (theme.RADIUS_CONTROL - 2) * s,
                         fill=theme.BG_SURFACE, outline=theme.BORDER_DIVIDER)
        for index, (value, label, icon_name) in enumerate(self._items):
            x1, x2 = self._spans[index]
            selected = value == self._value
            color = theme.TEXT_PRIMARY if selected else theme.TEXT_MUTED
            center = (x1 + x2) / 2 * s
            text_w = self._font.measure(label)
            if icon_name:
                image = photo(icon_name, color, round(theme.ICON_SIZE * s))
                start = center - (text_w + 22 * s) / 2
                if image is not None:
                    self.create_image(start + 8 * s, height / 2, image=image)
                self.create_text(start + 22 * s, height / 2, text=label, anchor="w", fill=color, font=self._font)
            else:
                self.create_text(center, height / 2, text=label, fill=color, font=self._font)

    # --- Interaksi -------------------------------------------------------------------------
    def _move_indicator(self, animated: bool) -> None:
        if not self._spans:
            return
        index = self._index(self._value)
        target = self._spans[index] if index is not None else None
        if self._anim is not None:
            self._anim.cancel()
        start = self._indicator_x
        if not animated or start is None or target is None:
            self._indicator_x = target
            self._paint()
            return

        def step(p: float) -> None:
            self._indicator_x = (start[0] + (target[0] - start[0]) * p, start[1] + (target[1] - start[1]) * p)
            self._paint()

        self._anim = animate(self, 160, step)

    def _segment_at(self, x_px: float) -> int | None:
        x = x_px / self._scale
        return next((i for i, (a, b) in enumerate(self._spans) if a <= x <= b), None)

    def _on_motion(self, event: Any) -> None:
        self._set_hover(self._segment_at(event.x))

    def _set_hover(self, index: int | None) -> None:
        if index != self._hover:
            self._hover = index
            self._paint()

    def _choose(self, index: int) -> None:
        value = self._items[index][0]
        changed = value != self._value
        self.set(value)
        if self._command is not None and (changed or self._fire_on_reselect):
            self._command(value)

    def _on_click(self, event: Any) -> None:
        index = self._segment_at(event.x)
        if index is not None:
            self._choose(index)

    def _step(self, direction: int) -> str:
        current = self._index(self._value)
        index = 0 if current is None else (current + direction) % len(self._items)
        self._choose(index)
        return "break"

    def _set_focus(self, focused: bool) -> None:
        self._focused = focused
        self._paint()


# --- Pegangan geser panel (Sash) ------------------------------------------------------
class SplitSash(ctk.CTkFrame):
    """Pemisah vertikal selebar 5px dengan garis 1px untuk mengubah lebar sidebar."""

    def __init__(
        self,
        master: Any,
        on_start: Callable[[], None],
        on_drag: Callable[[float], None],
        on_reset: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(master, width=5, corner_radius=0, fg_color=theme.BG_WINDOW, cursor="sb_h_double_arrow")
        self.grid_propagate(False)
        self._on_start = on_start
        self._on_drag = on_drag
        self._on_reset = on_reset
        self._start_x: float | None = None
        self._scale = scaling_of(self)
        self._line = ctk.CTkFrame(self, width=1, corner_radius=0, fg_color=theme.BORDER_DIVIDER, cursor="sb_h_double_arrow")
        self._line.place(relx=0.5, rely=0, relheight=1, anchor="n")

        for widget in (self, self._line):
            widget.bind("<Enter>", lambda _e: self._set_visual(hover=True), add="+")
            widget.bind("<Leave>", lambda _e: self._set_visual(hover=False), add="+")
            widget.bind("<ButtonPress-1>", self._press, add="+")
            widget.bind("<B1-Motion>", self._motion, add="+")
            widget.bind("<ButtonRelease-1>", self._release, add="+")
            if on_reset is not None:
                widget.bind("<Double-Button-1>", lambda _e: on_reset(), add="+")

    def _set_visual(self, *, hover: bool) -> None:
        if self._start_x is not None:
            self._line.configure(fg_color=theme.ACTION_PRIMARY_BG)
        else:
            self._line.configure(fg_color=theme.BORDER_CONTROL if hover else theme.BORDER_DIVIDER)

    def _press(self, event: Any) -> None:
        self._scale = scaling_of(self)
        self._start_x = float(event.x_root)
        self._on_start()
        self._set_visual(hover=True)

    def _motion(self, event: Any) -> None:
        if self._start_x is None:
            return
        delta = (float(event.x_root) - self._start_x) / max(0.5, self._scale)
        self._on_drag(delta)

    def _release(self, _event: Any) -> None:
        self._start_x = None
        self._set_visual(hover=False)


# --- Baris parameter ------------------------------------------------------------------
ParamChange = Callable[[str, Any], None]


class ParamForm(ctk.CTkFrame):
    """Kumpulan baris parameter yang bisa diperbarui nilainya di tempat saat Reset."""

    def __init__(self, master: Any) -> None:
        super().__init__(master, fg_color="transparent")
        self.grid_columnconfigure(0, weight=1)
        self._setters: dict[str, Callable[[Any], None]] = {}

    def register_setter(self, key: str, setter: Callable[[Any], None]) -> None:
        self._setters[key] = setter

    def set_values(self, values: Mapping[str, Any]) -> None:
        for key, setter in self._setters.items():
            if key in values:
                setter(values[key])


def _format(spec: ParamSpec, value: Any) -> str:
    return f"{float(value):.2f}" if spec.kind == "float" else str(int(value))


def _slider_row(
    master: Any,
    spec: ParamSpec,
    value: Any,
    on_change: ParamChange,
) -> tuple[ctk.CTkFrame, Callable[[Any], None]]:
    """Baris 1: label + kotak nilai yang bisa diketik. Baris 2: slider penuh."""
    lo = float(spec.min_val if spec.min_val is not None else 0)
    hi = float(spec.max_val if spec.max_val is not None else 100)
    step = float(spec.step) if spec.step else (1.0 if spec.kind == "int" else (hi - lo) / 100)

    def snap(raw: float) -> int | float:
        snapped = min(hi, max(lo, lo + round((raw - lo) / step) * step))
        return int(round(snapped)) if spec.kind == "int" else round(snapped, 4)

    row = ctk.CTkFrame(master, fg_color="transparent")
    row.grid_columnconfigure(0, weight=1)
    ctk.CTkLabel(row, text=spec.label, anchor="w", **theme.label("body")).grid(row=0, column=0, sticky="w")
    box = ctk.CTkEntry(row, width=64, justify="right", **theme.entry())
    box.grid(row=0, column=1, sticky="e")
    bar = ctk.CTkSlider(row, from_=lo, to=hi, number_of_steps=max(1, round((hi - lo) / step)), **theme.slider())
    bar.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(6, 0))

    def show(current: int | float) -> None:
        box.delete(0, "end")
        box.insert(0, _format(spec, current))

    def set_silent(raw: Any) -> None:
        current = snap(float(raw))
        bar.set(float(current))
        show(current)

    def apply(raw: float) -> None:
        current = snap(raw)
        bar.set(float(current))
        show(current)
        on_change(spec.key, current)

    def from_box(_event: Any = None) -> str:
        try:
            apply(float(box.get().replace(",", ".")))
        except ValueError:
            show(snap(bar.get()))
        return "break"

    bar.configure(command=apply)
    box.bind("<Return>", from_box)
    box.bind("<FocusOut>", from_box, add="+")
    set_silent(value)
    theme.make_focusable(bar, activate=lambda: None, step=lambda d: apply(bar.get() + d * step))
    return row, set_silent


def build_param_rows(
    master: Any,
    schema: Sequence[ParamSpec],
    values: Mapping[str, Any],
    on_change: ParamChange,
) -> ParamForm:
    """Kontrol untuk setiap ParamSpec: slider, pill (<= 3 pilihan), menu, atau switch."""
    frame = ParamForm(master)
    if not schema:
        ctk.CTkLabel(frame, text="Metode ini tidak punya pengaturan.", **theme.label("muted")).grid(
            row=0, column=0, sticky="w"
        )
        return frame

    for index, spec in enumerate(schema):
        value = values.get(spec.key, spec.default)
        pady = (0, 16)
        if spec.kind in ("int", "float"):
            row, setter = _slider_row(frame, spec, value, on_change)
            row.grid(row=index, column=0, sticky="ew", pady=pady)
            frame.register_setter(spec.key, setter)
        elif spec.kind == "choice":
            cell = ctk.CTkFrame(frame, fg_color="transparent")
            cell.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(cell, text=spec.label, anchor="w", **theme.label("body")).grid(row=0, column=0, sticky="w")
            if len(spec.choices) <= 3:
                control: Any = SegmentedPill(
                    cell, [(c, choice_label(c), None) for c in spec.choices], value=str(value),
                    equal_width=False, segment_padding=10,
                    command=lambda choice, key=spec.key: on_change(key, choice),
                )
                frame.register_setter(spec.key, lambda v, p=control: p.set(str(v), animated=True))
            else:
                names = {choice_label(c): c for c in spec.choices}
                control = ctk.CTkOptionMenu(
                    cell, values=list(names), command=lambda name, key=spec.key, n=names: on_change(key, n[name]),
                    **theme.option_menu(),
                )
                control.set(choice_label(str(value)))
                theme.make_focusable(control, activate=control._open_dropdown_menu)
                frame.register_setter(spec.key, lambda v, m=control: m.set(choice_label(str(v))))
            control.grid(row=1, column=0, sticky="ew", pady=(6, 0))
            cell.grid(row=index, column=0, sticky="ew", pady=pady)
        else:
            var = ctk.BooleanVar(value=bool(value))
            toggle = ctk.CTkSwitch(
                frame, text=spec.label, variable=var,
                command=lambda key=spec.key, v=var: on_change(key, bool(v.get())), **theme.switch(),
            )
            toggle.grid(row=index, column=0, sticky="w", pady=pady)
            theme.make_focusable(toggle, activate=toggle.toggle)
            frame.register_setter(spec.key, lambda v, bv=var: bv.set(bool(v)))
    return frame
