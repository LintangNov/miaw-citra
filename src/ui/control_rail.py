"""Kartu metode (kiri) dan Inspector dengan Layer yang bisa di-drag (kanan).

Kontrol parameter dibuat dari `BaseProcessor.params_schema`, jadi metode baru
otomatis punya kontrol tanpa mengubah file ini.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Mapping
from typing import Any, Literal

import customtkinter as ctk

from src.engine.base import BaseProcessor
from src.engine.pipeline import PipelineEngine
from src.ui import theme
from src.ui.widgets import Animation, SegmentedPill, animate, build_param_rows, scaling_of

Mode = Literal["single", "pipeline"]
GROUPS: list[tuple[str, set[str] | None]] = [
    ("Perbaikan", {"enhancement"}),
    ("Restorasi", {"restoration", "convolution"}),
    ("Segmentasi", {"segmentation"}),
    ("Lainnya", None),
]
NO_METHODS = "Belum ada metode terdaftar di image-engine."
LAYER_HEIGHT = 40


def default_params(processor: BaseProcessor) -> dict[str, Any]:
    return {spec.key: spec.default for spec in processor.params_schema}


def _bind_click(widgets: list[Any], callback: Callable[[], None]) -> None:
    for widget in widgets:
        widget.bind("<Button-1>", lambda _e: callback(), add="+")
        try:
            widget.configure(cursor="hand2")
        except (ValueError, TypeError, tk.TclError):
            pass


# --- Kartu metode ----------------------------------------------------------------------
class MethodCard(ctk.CTkFrame):
    """Kartu klik dengan nama metode yang dibungkus ke dua baris bila panjang."""

    def __init__(self, master: Any, text: str, on_click: Callable[[], None]) -> None:
        super().__init__(master, height=58, corner_radius=theme.RADIUS, fg_color=theme.BG_SURFACE,
                         border_width=1, border_color=theme.BORDER_DIVIDER)
        self.grid_propagate(False)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._selected = False
        self._label = ctk.CTkLabel(self, text=text, anchor="w", justify="left", wraplength=92, **theme.label("body"))
        self._label.grid(row=0, column=0, sticky="w", padx=10)
        _bind_click([self, self._label, self._canvas], on_click)
        for widget in (self, self._label):
            widget.bind("<Enter>", lambda _e: self._hover(True), add="+")
            widget.bind("<Leave>", lambda _e: self._hover(False), add="+")
        theme.make_focusable(self, activate=on_click)

    def _hover(self, inside: bool) -> None:
        if not self._selected:
            self.configure(fg_color=theme.BG_HOVER if inside else theme.BG_SURFACE)

    def set_selected(self, selected: bool) -> None:
        self._selected = selected
        self.configure(
            fg_color=theme.BG_SELECTED if selected else theme.BG_SURFACE,
            border_color=theme.ACTION_PRIMARY_BG if selected else theme.BORDER_DIVIDER,
        )
        self._label.configure(font=theme.font_body_bold() if selected else theme.font_body())


class MethodSidebar(ctk.CTkFrame):
    """8 metode sebagai kartu 2 kolom, dikelompokkan per kategori."""

    def __init__(self, master: Any, registry: Mapping[str, BaseProcessor], on_pick: Callable[[str], None]) -> None:
        super().__init__(master, width=theme.SIDEBAR_WIDTH, corner_radius=0, fg_color=theme.BG_SURFACE)
        self.grid_propagate(False)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        self._cards: dict[str, MethodCard] = {}

        ctk.CTkLabel(self, text="Metode", anchor="w", **theme.label("title")).grid(
            row=0, column=0, sticky="ew", padx=theme.PAD, pady=(theme.PAD, 0)
        )
        self._hint = ctk.CTkLabel(self, text="", anchor="w", justify="left", wraplength=230, **theme.label("caption"))
        self._hint.grid(row=1, column=0, sticky="ew", padx=theme.PAD, pady=(2, 4))

        area = ctk.CTkScrollableFrame(
            self, fg_color="transparent", corner_radius=0,
            scrollbar_button_color=theme.BG_SURFACE, scrollbar_button_hover_color=theme.BG_TRACK,
        )
        area.grid(row=2, column=0, sticky="nsew", padx=(theme.PAD - 4, 0), pady=(0, theme.GAP))
        area.grid_columnconfigure((0, 1), weight=1, uniform="card")

        if not registry:
            ctk.CTkLabel(area, text=NO_METHODS, wraplength=210, justify="left", **theme.label("muted")).grid(
                row=0, column=0, columnspan=2, sticky="w", padx=4
            )
            return

        row, placed = 0, set()
        for title, categories in GROUPS:
            members = [
                (mid, proc) for mid, proc in registry.items()
                if mid not in placed and (categories is None or proc.category.lower() in categories)
            ]
            if not members:
                continue
            ctk.CTkLabel(area, text=title, anchor="w", **theme.label("caption")).grid(
                row=row, column=0, columnspan=2, sticky="w", padx=4, pady=(12 if row else 4, 6)
            )
            row += 1
            for position, (method_id, processor) in enumerate(members):
                placed.add(method_id)
                card = MethodCard(area, processor.display_name, lambda m=method_id: on_pick(m))
                card.grid(row=row + position // 2, column=position % 2, sticky="ew", padx=(4, 4), pady=(0, 8))
                self._cards[method_id] = card
            row += (len(members) + 1) // 2
        self.set_mode("single")

    def set_mode(self, mode: Mode) -> None:
        self._hint.configure(
            text="Klik kartu untuk memakai metode." if mode == "single" else "Klik kartu untuk menambah layer."
        )

    def set_selected(self, method_id: str | None) -> None:
        for mid, card in self._cards.items():
            card.set_selected(mid == method_id)


# --- Layer -----------------------------------------------------------------------------
class GripHandle(tk.Canvas):
    """Enam titik kecil: tanda umum bahwa baris bisa diseret."""

    def __init__(self, master: Any, bg: str) -> None:
        scale = scaling_of(master)
        super().__init__(master, width=round(14 * scale), height=round(20 * scale), bg=bg,
                         highlightthickness=0, bd=0, cursor="fleur")
        r = 1.6 * scale
        for col in (4, 10):
            for row in (5, 10, 15):
                x, y = col * scale, row * scale
                self.create_oval(x - r, y - r, x + r, y + r, fill=theme.BORDER_CONTROL, outline="")


class LayerList(ctk.CTkFrame):
    """Daftar layer yang bisa diurutkan dengan drag (beranimasi) atau Alt+Up/Alt+Down.

    Urutan dari atas ke bawah = urutan penerapan.
    """

    def __init__(
        self,
        master: Any,
        engine: PipelineEngine,
        registry: Mapping[str, BaseProcessor],
        selected: str | None,
        on_select: Callable[[str], None],
        on_reorder: Callable[[list[str]], None],
        on_toggle: Callable[[str, bool], None],
    ) -> None:
        steps = engine.steps
        super().__init__(master, fg_color="transparent", height=len(steps) * LAYER_HEIGHT)
        self._scale = scaling_of(self)
        self._order = [s.step_uid for s in steps]
        self._rows: dict[str, ctk.CTkFrame] = {}
        self._y: dict[str, float] = {}
        self._anims: dict[str, Animation] = {}
        self._on_reorder = on_reorder
        self._drag: dict[str, Any] | None = None

        for index, step in enumerate(steps):
            is_selected = step.step_uid == selected
            bg = theme.BG_SELECTED if is_selected else theme.BG_SURFACE
            row = ctk.CTkFrame(self, height=LAYER_HEIGHT - 4, corner_radius=theme.RADIUS_CONTROL, fg_color=bg,
                               border_width=1,
                               border_color=theme.ACTION_PRIMARY_BG if is_selected else theme.BORDER_DIVIDER)
            row.grid_propagate(False)
            row.grid_columnconfigure(2, weight=1)
            row.grid_rowconfigure(0, weight=1)
            grip = GripHandle(row, bg)
            grip.grid(row=0, column=0, padx=(8, 4))
            number = ctk.CTkLabel(row, text=str(index + 1), width=16, **theme.label("mono"))
            number.grid(row=0, column=1, padx=(0, 6))
            name = ctk.CTkLabel(
                row, text=registry[step.method_id].display_name, anchor="w",
                text_color=theme.TEXT_PRIMARY if step.enabled else theme.TEXT_DISABLED,
                font=theme.font_body_bold() if is_selected else theme.font_body(),
            )
            name.grid(row=0, column=2, sticky="ew")
            var = ctk.BooleanVar(value=step.enabled)
            toggle = ctk.CTkSwitch(row, text="", width=40, variable=var,
                                   command=lambda uid=step.step_uid, v=var: on_toggle(uid, bool(v.get())),
                                   **theme.switch())
            toggle.grid(row=0, column=3, padx=(4, 6))
            theme.make_focusable(toggle, activate=toggle.toggle)
            theme.make_focusable(row, activate=lambda uid=step.step_uid: on_select(uid))

            for widget in (row._canvas, grip, number, name):
                widget.bind("<ButtonPress-1>", lambda e, uid=step.step_uid: self._press(uid, e), add="+")
                widget.bind("<B1-Motion>", lambda e, uid=step.step_uid: self._motion(uid, e), add="+")
                widget.bind("<ButtonRelease-1>", lambda e, uid=step.step_uid: self._release(uid, on_select), add="+")
                try:
                    widget.configure(cursor="fleur")
                except (ValueError, TypeError, tk.TclError):
                    pass
            self._rows[step.step_uid] = row
            self._y[step.step_uid] = index * LAYER_HEIGHT
            row.place(x=0, y=self._y[step.step_uid], relwidth=1.0)

    # --- Drag ----------------------------------------------------------------------------
    def _press(self, uid: str, event: Any) -> None:
        self._drag = {"uid": uid, "start": event.y_root, "origin": self._y[uid], "active": False}

    def _motion(self, uid: str, event: Any) -> None:
        drag = self._drag
        if drag is None or drag["uid"] != uid:
            return
        delta = (event.y_root - drag["start"]) / self._scale
        if not drag["active"] and abs(delta) < 4:  # ambang kecil agar klik biasa tidak jadi drag
            return
        if not drag["active"]:
            drag["active"] = True
            self._rows[uid].lift()
            self._rows[uid].configure(border_color=theme.ACTION_PRIMARY_BG)
        top = (len(self._order) - 1) * LAYER_HEIGHT
        self.drag_to(uid, min(max(drag["origin"] + delta, 0.0), float(top)))

    def drag_to(self, uid: str, y: float) -> None:
        """Posisikan baris yang diseret di `y` (px logis) dan geser baris lain ke slotnya."""
        self._set_y(uid, y)
        target = int(round(y / LAYER_HEIGHT))
        if self._order.index(uid) != target:
            self._order.remove(uid)
            self._order.insert(target, uid)
            for index, other in enumerate(self._order):
                if other != uid:
                    self._slide(other, index * LAYER_HEIGHT, 120)

    def _release(self, uid: str, on_select: Callable[[str], None]) -> None:
        drag, self._drag = self._drag, None
        if drag is None or not drag["active"]:
            on_select(uid)
            return
        self.drop(uid)

    def drop(self, uid: str) -> None:
        order = list(self._order)
        self._slide(uid, order.index(uid) * LAYER_HEIGHT, 140, lambda: self._on_reorder(order))

    # --- Posisi --------------------------------------------------------------------------
    def _set_y(self, uid: str, y: float) -> None:
        self._y[uid] = y
        self._rows[uid].place_configure(y=y)  # place() CustomTkinter sudah menerapkan skala DPI

    def _slide(self, uid: str, target: float, duration: int, done: Callable[[], None] | None = None) -> None:
        if uid in self._anims:
            self._anims[uid].cancel()
        start = self._y[uid]
        self._anims[uid] = animate(self, duration, lambda p: self._set_y(uid, start + (target - start) * p), done)


# --- Inspector ---------------------------------------------------------------------------
class Inspector(ctk.CTkFrame):
    """Panel kanan: Satu metode / Pipeline, layer, dan pengaturan."""

    def __init__(
        self,
        master: Any,
        engine: PipelineEngine,
        on_change: Callable[[], None],
        on_selection: Callable[[str | None], None],
    ) -> None:
        super().__init__(master, width=theme.INSPECTOR_WIDTH, corner_radius=0, fg_color=theme.BG_SURFACE)
        self.grid_propagate(False)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        self._engine = engine
        self._registry: Mapping[str, BaseProcessor] = engine.registry
        self._on_change = on_change
        self._on_selection = on_selection
        self._mode: Mode = "single"
        self._single_id: str | None = next(iter(self._registry), None)
        self._single_params: dict[str, Any] = (
            default_params(self._registry[self._single_id]) if self._single_id else {}
        )
        self._selected_step: str | None = None
        self.layer_list: LayerList | None = None

        self._mode_pill = SegmentedPill(
            self, [("single", "Satu metode", None), ("pipeline", "Pipeline", None)], command=self._set_mode,
        )
        self._mode_pill.grid(row=0, column=0, sticky="ew", padx=theme.PAD, pady=theme.PAD)
        theme.divider(self).grid(row=1, column=0, sticky="new")
        self._body = ctk.CTkScrollableFrame(
            self, fg_color="transparent", corner_radius=0,
            scrollbar_button_color=theme.BG_SURFACE, scrollbar_button_hover_color=theme.BG_TRACK,
        )
        self._body.grid_columnconfigure(0, weight=1)
        self._body.grid(row=2, column=0, sticky="nsew", padx=(4, 0))
        self._render()

    # --- API untuk app ---------------------------------------------------------------
    @property
    def mode(self) -> Mode:
        return self._mode

    @property
    def single_method_id(self) -> str | None:
        return self._single_id

    @property
    def single_params(self) -> dict[str, Any]:
        return dict(self._single_params)

    def active_method_id(self) -> str | None:
        if self._mode == "single":
            return self._single_id
        step = self._find_step(self._selected_step)
        return step.method_id if step else None

    def pick_method(self, method_id: str) -> None:
        """Klik kartu: pakai metode (Satu metode) atau tambah layer (Pipeline)."""
        if self._mode == "single":
            if method_id != self._single_id:
                self._single_id = method_id
                self._single_params = default_params(self._registry[method_id])
        else:
            self._selected_step = self._engine.add_step(method_id).step_uid
        self._changed()

    def set_mode(self, mode: Mode) -> None:
        self._set_mode(mode)

    def reset_parameters(self) -> None:
        """Ctrl+R: kembalikan pengaturan metode atau layer aktif ke default."""
        if self._mode == "single":
            if self._single_id:
                self._single_params = default_params(self._registry[self._single_id])
        else:
            step = self._find_step(self._selected_step)
            if step is not None:
                for key, value in default_params(self._registry[step.method_id]).items():
                    self._engine.update_step_param(step.step_uid, key, value)
        self._changed()

    def move_selected(self, direction: int) -> None:
        """Alt+Up / Alt+Down: geser layer terpilih (alternatif keyboard untuk drag)."""
        if self._mode == "pipeline" and self._find_step(self._selected_step) is not None:
            self._engine.move_step(self._selected_step, direction)
            self._changed()

    # --- Internal ------------------------------------------------------------------------
    def _find_step(self, uid: str | None) -> Any:
        return next((s for s in self._engine.steps if s.step_uid == uid), None)

    def _changed(self) -> None:
        self._render()
        self._on_selection(self.active_method_id())
        self._on_change()

    def _set_mode(self, mode: str) -> None:
        self._mode = "pipeline" if mode == "pipeline" else "single"
        self._mode_pill.set(self._mode)
        if self._mode == "pipeline" and not self._engine.steps and self._single_id:
            # Metode yang sedang dipakai menjadi layer pertama.
            step = self._engine.add_step(self._single_id)
            for key, value in self._single_params.items():
                self._engine.update_step_param(step.step_uid, key, value)
        if self._mode == "pipeline" and self._find_step(self._selected_step) is None:
            steps = self._engine.steps
            self._selected_step = steps[-1].step_uid if steps else None
        self._changed()

    def _render(self) -> None:
        for child in self._body.winfo_children():
            child.destroy()
        self.layer_list = None
        if not self._registry:
            ctk.CTkLabel(self._body, text=NO_METHODS, wraplength=250, justify="left", **theme.label("muted")).grid(
                row=0, column=0, sticky="w", padx=8, pady=theme.PAD
            )
            return
        row = self._render_layers(0) if self._mode == "pipeline" else 0
        self._render_settings(row)

    def _render_layers(self, row: int) -> int:
        steps = self._engine.steps
        header = ctk.CTkFrame(self._body, fg_color="transparent")
        header.grid(row=row, column=0, sticky="ew", padx=(8, 12), pady=(theme.PAD, 0))
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(header, text="Layer", anchor="w", **theme.label("title")).grid(row=0, column=0, sticky="w")
        if steps:
            clear = ctk.CTkButton(header, text="Kosongkan", width=84, command=self._clear, **theme.small_button())
            clear.grid(row=0, column=1, sticky="e")
            theme.make_focusable(clear)
        hint = ("Diterapkan dari atas ke bawah. Seret untuk mengubah urutan." if steps
                else "Belum ada layer. Klik kartu metode di kiri untuk menambah.")
        ctk.CTkLabel(self._body, text=hint, anchor="w", justify="left", wraplength=260, **theme.label("caption")).grid(
            row=row + 1, column=0, sticky="ew", padx=(8, 12), pady=(2, theme.GAP)
        )
        row += 2
        if steps:
            self.layer_list = LayerList(
                self._body, self._engine, self._registry, self._selected_step,
                on_select=self._select_layer, on_reorder=self._reorder, on_toggle=self._toggle,
            )
            self.layer_list.grid(row=row, column=0, sticky="ew", padx=(8, 12))
            row += 1
        theme.divider(self._body).grid(row=row, column=0, sticky="ew", padx=(8, 12), pady=(theme.GAP, 0))
        return row + 1

    def _render_settings(self, row: int) -> None:
        if self._mode == "single":
            method_id, params = self._single_id, self._single_params
            title = self._registry[method_id].display_name if method_id else ""

            def on_param(key: str, value: Any) -> None:
                self._single_params[key] = value
                self._on_change()
        else:
            step = self._find_step(self._selected_step)
            if step is None:
                return
            method_id, params = step.method_id, step.params
            index = next(i for i, s in enumerate(self._engine.steps) if s.step_uid == step.step_uid)
            title = f"Layer {index + 1}: {self._registry[method_id].display_name}"

            def on_param(key: str, value: Any, uid: str = step.step_uid) -> None:
                self._engine.update_step_param(uid, key, value)
                self._on_change()

        if method_id is None:
            return
        # Judul punya baris sendiri dan dibungkus, jadi tidak pernah menimpa tombol.
        ctk.CTkLabel(self._body, text=title, anchor="w", justify="left", wraplength=260, **theme.label("title")).grid(
            row=row, column=0, sticky="ew", padx=(8, 12), pady=(theme.PAD, 6)
        )
        actions = ctk.CTkFrame(self._body, fg_color="transparent")
        actions.grid(row=row + 1, column=0, sticky="w", padx=(8, 12), pady=(0, theme.PAD))
        buttons: list[tuple[str, Callable[[], None]]] = [("Reset", self.reset_parameters)]
        if self._mode == "pipeline":
            buttons.append(("Hapus layer", lambda: self._remove(self._selected_step)))
        for column, (text, callback) in enumerate(buttons):
            button = ctk.CTkButton(actions, text=text, width=72, command=callback, **theme.small_button())
            button.grid(row=0, column=column, padx=(0, 6))
            theme.make_focusable(button)
        build_param_rows(self._body, self._registry[method_id].params_schema, params, on_param).grid(
            row=row + 2, column=0, sticky="ew", padx=(8, 12)
        )

    def _select_layer(self, uid: str) -> None:
        if uid != self._selected_step:
            self._selected_step = uid
            self._render()
            self._on_selection(self.active_method_id())

    def _reorder(self, order: list[str]) -> None:
        """Terapkan urutan hasil drag ke PipelineEngine lewat move_step."""
        for target, uid in enumerate(order):
            current = next(i for i, s in enumerate(self._engine.steps) if s.step_uid == uid)
            for _ in range(current - target):
                self._engine.move_step(uid, -1)
        self._changed()

    def _toggle(self, uid: str, enabled: bool) -> None:
        self._engine.set_step_enabled(uid, enabled)
        self._changed()

    def _remove(self, uid: str | None) -> None:
        if uid is None:
            return
        self._engine.remove_step(uid)
        steps = self._engine.steps
        self._selected_step = steps[-1].step_uid if steps else None
        self._changed()

    def _clear(self) -> None:
        self._engine.clear()
        self._selected_step = None
        self._changed()
