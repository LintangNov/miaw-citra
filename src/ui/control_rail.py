"""Panel kiri desktop-ui: mode Metode Tunggal dan Pipeline Builder.

Kontrol parameter dibuat otomatis dari `BaseProcessor.params_schema`, jadi metode
baru dari Anggota 1 dan 2 langsung punya slider/pilihan tanpa mengubah file ini.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any, Literal

import customtkinter as ctk

from src.engine.base import BaseProcessor, ParamSpec
from src.engine.pipeline import PipelineEngine
from src.ui import theme

OperationMode = Literal["single", "pipeline"]
MODE_LABELS: dict[str, OperationMode] = {"Metode Tunggal": "single", "Pipeline Builder": "pipeline"}
EMPTY_REGISTRY_MESSAGE = (
    "Belum ada metode terdaftar. Metode muncul otomatis setelah "
    "src/engine/enhancement.py dan src/engine/restoration_seg.py di-merge."
)
EMPTY_PIPELINE_MESSAGE = (
    "Pipeline kosong. Pilih metode lalu tekan Tambah Langkah. "
    "Selama kosong, hasil After sama dengan citra asli."
)

ParamChange = Callable[[str, Any], None]


def default_params(processor: BaseProcessor) -> dict[str, Any]:
    return {spec.key: spec.default for spec in processor.params_schema}


def _format_value(spec: ParamSpec, value: Any) -> str:
    if spec.kind == "float":
        decimals = 2 if (spec.step or 0.01) < 0.1 else 1
        return f"{float(value):.{decimals}f}"
    return str(value)


def build_param_controls(
    master: Any,
    schema: tuple[ParamSpec, ...],
    values: Mapping[str, Any],
    on_change: ParamChange,
) -> ctk.CTkFrame:
    """Membuat baris kontrol untuk setiap ParamSpec: slider (int/float), menu (choice), checkbox (bool)."""
    frame = ctk.CTkFrame(master, fg_color="transparent")
    frame.grid_columnconfigure(0, weight=1)

    if not schema:
        ctk.CTkLabel(frame, text="Metode ini tidak punya parameter.", **theme.label_style("muted")).grid(
            row=0, column=0, sticky="w"
        )
        return frame

    for row, spec in enumerate(schema):
        value = values.get(spec.key, spec.default)
        cell = ctk.CTkFrame(frame, fg_color="transparent")
        cell.grid(row=row, column=0, sticky="ew", pady=(0, theme.ROW_GAP))
        cell.grid_columnconfigure(0, weight=1)

        if spec.kind in ("int", "float"):
            _build_slider(cell, spec, value, on_change)
        elif spec.kind == "choice":
            ctk.CTkLabel(cell, text=spec.label, anchor="w", **theme.label_style("body")).grid(
                row=0, column=0, sticky="w"
            )
            menu = ctk.CTkOptionMenu(
                cell, values=list(spec.choices),
                command=lambda choice, key=spec.key: on_change(key, choice),
                **theme.option_menu_style(),
            )
            menu.set(str(value))
            menu.grid(row=1, column=0, sticky="ew", pady=(2, 0))
            theme.make_focusable(menu, activate=menu._open_dropdown_menu)
        else:
            var = ctk.BooleanVar(value=bool(value))
            checkbox = ctk.CTkCheckBox(
                cell, text=spec.label, variable=var,
                command=lambda key=spec.key, v=var: on_change(key, bool(v.get())),
                **theme.checkbox_style(),
            )
            checkbox.grid(row=0, column=0, sticky="w")
            theme.make_focusable(checkbox, activate=checkbox.toggle)
    return frame


def _build_slider(cell: ctk.CTkFrame, spec: ParamSpec, value: Any, on_change: ParamChange) -> None:
    lo = float(spec.min_val if spec.min_val is not None else 0)
    hi = float(spec.max_val if spec.max_val is not None else 100)
    step = float(spec.step) if spec.step else (1.0 if spec.kind == "int" else (hi - lo) / 100)
    steps = max(1, round((hi - lo) / step))

    def snap(raw: float) -> int | float:
        snapped = min(hi, max(lo, lo + round((raw - lo) / step) * step))
        return int(round(snapped)) if spec.kind == "int" else round(snapped, 4)

    ctk.CTkLabel(cell, text=spec.label, anchor="w", **theme.label_style("body")).grid(
        row=0, column=0, sticky="w"
    )
    readout = ctk.CTkLabel(cell, text=_format_value(spec, value), anchor="e", **theme.label_style("mono"))
    readout.grid(row=0, column=1, sticky="e")

    def on_slide(raw: float) -> None:
        snapped = snap(raw)
        readout.configure(text=_format_value(spec, snapped))
        on_change(spec.key, snapped)

    slider = ctk.CTkSlider(
        cell, from_=lo, to=hi, number_of_steps=steps, command=on_slide, **theme.slider_style()
    )
    slider.set(float(value))
    slider.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(2, 0))

    def keyboard_step(direction: int) -> None:
        target = snap(slider.get() + direction * step)
        slider.set(float(target))
        on_slide(float(target))

    theme.make_focusable(slider, activate=lambda: None, step=keyboard_step)


class ControlRail(ctk.CTkFrame):
    """Panel kiri 310px. Mengubah parameter memanggil `on_change()` agar app memproses ulang frame."""

    def __init__(
        self,
        master: Any,
        engine: PipelineEngine,
        on_change: Callable[[], None],
    ) -> None:
        super().__init__(master, width=theme.CONTROL_RAIL_WIDTH, **theme.panel_style())
        self.grid_propagate(False)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        self._engine = engine
        self._registry: Mapping[str, BaseProcessor] = engine.registry
        self._on_change = on_change
        self._name_to_id = {proc.display_name: method_id for method_id, proc in self._registry.items()}
        self._method_names = list(self._name_to_id) or ["Belum ada metode"]
        self._has_methods = bool(self._registry)

        self._mode: OperationMode = "single"
        self._single_id: str | None = next(iter(self._registry), None)
        self._single_params: dict[str, Any] = (
            default_params(self._registry[self._single_id]) if self._single_id else {}
        )

        ctk.CTkLabel(self, text="Mode Operasi", anchor="w", **theme.label_style("section")).grid(
            row=0, column=0, sticky="ew", padx=theme.PANEL_PAD, pady=(theme.PANEL_PAD, 4)
        )
        self._mode_switch = ctk.CTkSegmentedButton(
            self, values=list(MODE_LABELS), command=self._on_mode_switch, **theme.segmented_style()
        )
        self._mode_switch.set("Metode Tunggal")
        self._mode_switch.grid(row=1, column=0, sticky="ew", padx=theme.PANEL_PAD, pady=(0, theme.PANEL_PAD))
        for button in self._mode_switch._buttons_dict.values():
            theme.make_focusable(button)

        self._single_frame = self._build_single_frame()
        self._pipeline_frame = self._build_pipeline_frame()
        self._single_frame.grid(row=2, column=0, sticky="nsew", padx=1, pady=(0, 1))  # sisakan border 1px panel

    # --- API publik ---------------------------------------------------------------
    @property
    def mode(self) -> OperationMode:
        return self._mode

    @property
    def single_method_id(self) -> str | None:
        return self._single_id

    @property
    def single_params(self) -> dict[str, Any]:
        return dict(self._single_params)

    def reset_parameters(self) -> None:
        """Ctrl+R: kembalikan parameter metode aktif atau semua langkah pipeline ke default."""
        if self._mode == "single":
            if self._single_id:
                self._single_params = default_params(self._registry[self._single_id])
                self._render_single_params()
        else:
            for step in self._engine.steps:
                for key, value in default_params(self._registry[step.method_id]).items():
                    self._engine.update_step_param(step.step_uid, key, value)
            self._render_pipeline_steps()
        self._on_change()

    # --- Mode switch --------------------------------------------------------------
    def _on_mode_switch(self, label: str) -> None:
        self._mode = MODE_LABELS[label]
        if self._mode == "single":
            self._pipeline_frame.grid_remove()
            self._single_frame.grid(row=2, column=0, sticky="nsew", padx=1, pady=(0, 1))  # sisakan border 1px panel
        else:
            self._single_frame.grid_remove()
            self._pipeline_frame.grid(row=2, column=0, sticky="nsew", padx=1, pady=(0, 1))  # sisakan border 1px panel
        self._on_change()

    def _method_menu(self, master: Any, command: Callable[[str], None] | None) -> ctk.CTkOptionMenu:
        menu = ctk.CTkOptionMenu(master, values=self._method_names, command=command, **theme.option_menu_style())
        menu.set(self._method_names[0])
        if not self._has_methods:
            menu.configure(state="disabled")
        theme.make_focusable(menu, activate=menu._open_dropdown_menu)
        return menu

    # --- Metode Tunggal -----------------------------------------------------------
    def _build_single_frame(self) -> ctk.CTkFrame:
        frame = ctk.CTkFrame(self, fg_color="transparent")
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(3, weight=1)

        ctk.CTkLabel(frame, text="Metode", anchor="w", **theme.label_style("body")).grid(
            row=0, column=0, sticky="w", padx=theme.PANEL_PAD
        )
        self._single_menu = self._method_menu(frame, self._on_single_method)
        self._single_menu.grid(row=1, column=0, sticky="ew", padx=theme.PANEL_PAD, pady=(2, 4))
        self._single_category = ctk.CTkLabel(frame, text="", anchor="w", **theme.label_style("muted"))
        self._single_category.grid(row=2, column=0, sticky="w", padx=theme.PANEL_PAD, pady=(0, theme.ROW_GAP))

        self._single_params_box = ctk.CTkScrollableFrame(
            frame, fg_color="transparent", scrollbar_button_color=theme.BORDER_DIVIDER,
            scrollbar_button_hover_color=theme.BORDER_CONTROL,
        )
        self._single_params_box.grid(row=3, column=0, sticky="nsew", padx=(4, 4))
        self._single_params_box.grid_columnconfigure(0, weight=1)

        reset = ctk.CTkButton(
            frame, text="Reset Parameter", command=self.reset_parameters, **theme.secondary_button_style()
        )
        reset.grid(row=4, column=0, sticky="ew", padx=theme.PANEL_PAD, pady=theme.PANEL_PAD)
        theme.make_focusable(reset)
        if not self._has_methods:
            reset.configure(state="disabled")

        self._render_single_params()
        return frame

    def _on_single_method(self, display_name: str) -> None:
        self._single_id = self._name_to_id[display_name]
        self._single_params = default_params(self._registry[self._single_id])
        self._render_single_params()
        self._on_change()

    def _on_single_param(self, key: str, value: Any) -> None:
        self._single_params[key] = value
        self._on_change()

    def _render_single_params(self) -> None:
        for child in self._single_params_box.winfo_children():
            child.destroy()
        if not self._single_id:
            self._single_category.configure(text="")
            ctk.CTkLabel(
                self._single_params_box, text=EMPTY_REGISTRY_MESSAGE, wraplength=250,
                justify="left", anchor="w", **theme.label_style("muted"),
            ).grid(row=0, column=0, sticky="w", padx=8)
            return
        processor = self._registry[self._single_id]
        self._single_category.configure(text=f"Kategori: {processor.category}")
        build_param_controls(
            self._single_params_box, processor.params_schema, self._single_params, self._on_single_param
        ).grid(row=0, column=0, sticky="ew", padx=8)

    # --- Pipeline Builder ---------------------------------------------------------
    def _build_pipeline_frame(self) -> ctk.CTkFrame:
        frame = ctk.CTkFrame(self, fg_color="transparent")
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(2, weight=1)

        add_row = ctk.CTkFrame(frame, fg_color="transparent")
        add_row.grid(row=0, column=0, sticky="ew", padx=theme.PANEL_PAD)
        add_row.grid_columnconfigure(0, weight=1)
        self._pipeline_menu = self._method_menu(add_row, None)
        self._pipeline_menu.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        add_button = ctk.CTkButton(
            add_row, text="Tambah Langkah", width=120, command=self._add_step, **theme.primary_button_style()
        )
        add_button.grid(row=0, column=1)
        theme.make_focusable(add_button)
        if not self._has_methods:
            theme.set_primary_enabled(add_button, False)

        ctk.CTkLabel(frame, text="Urutan Langkah", anchor="w", **theme.label_style("section")).grid(
            row=1, column=0, sticky="w", padx=theme.PANEL_PAD, pady=(theme.PANEL_PAD, 4)
        )
        self._steps_box = ctk.CTkScrollableFrame(
            frame, fg_color="transparent", scrollbar_button_color=theme.BORDER_DIVIDER,
            scrollbar_button_hover_color=theme.BORDER_CONTROL,
        )
        self._steps_box.grid(row=2, column=0, sticky="nsew", padx=(4, 4))
        self._steps_box.grid_columnconfigure(0, weight=1)

        self._clear_button = ctk.CTkButton(
            frame, text="Kosongkan Pipeline", command=self._clear_steps, **theme.secondary_button_style()
        )
        self._clear_button.grid(row=3, column=0, sticky="ew", padx=theme.PANEL_PAD, pady=theme.PANEL_PAD)
        theme.make_focusable(self._clear_button)

        self._render_pipeline_steps()
        return frame

    def _add_step(self) -> None:
        method_id = self._name_to_id.get(self._pipeline_menu.get())
        if method_id is None:
            return
        self._engine.add_step(method_id)
        self._render_pipeline_steps()
        self._on_change()

    def _clear_steps(self) -> None:
        self._engine.clear()
        self._render_pipeline_steps()
        self._on_change()

    def _structural(self, action: Callable[[], None]) -> None:
        action()
        self._render_pipeline_steps()
        self._on_change()

    def _render_pipeline_steps(self) -> None:
        for child in self._steps_box.winfo_children():
            child.destroy()
        steps = self._engine.steps
        self._clear_button.configure(state="normal" if steps else "disabled")
        if not steps:
            message = EMPTY_PIPELINE_MESSAGE if self._has_methods else EMPTY_REGISTRY_MESSAGE
            ctk.CTkLabel(
                self._steps_box, text=message, wraplength=250, justify="left", anchor="w",
                **theme.label_style("muted"),
            ).grid(row=0, column=0, sticky="w", padx=8)
            return
        for index, step in enumerate(steps):
            self._build_step_card(index, len(steps), step).grid(
                row=index, column=0, sticky="ew", padx=4, pady=(0, theme.ROW_GAP)
            )

    def _build_step_card(self, index: int, total: int, step: Any) -> ctk.CTkFrame:
        processor = self._registry[step.method_id]
        card = ctk.CTkFrame(
            self._steps_box, fg_color=theme.BG_SUBTLE, border_color=theme.BORDER_DIVIDER,
            border_width=1, corner_radius=theme.RADIUS_BUTTON,
        )
        card.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(card, text=f"{index + 1}.", **theme.label_style("mono")).grid(
            row=0, column=0, padx=(10, 4), pady=(8, 4)
        )
        name_color = theme.TEXT_PRIMARY if step.enabled else theme.TEXT_DISABLED
        ctk.CTkLabel(
            card, text=processor.display_name, anchor="w", text_color=name_color, font=theme.font_section()
        ).grid(row=0, column=1, sticky="w", pady=(8, 4))

        enabled_var = ctk.BooleanVar(value=step.enabled)
        toggle = ctk.CTkCheckBox(
            card, text="Aktif", variable=enabled_var, width=60,
            command=lambda uid=step.step_uid, v=enabled_var: self._structural(
                lambda: self._engine.set_step_enabled(uid, bool(v.get()))
            ),
            **theme.checkbox_style(),
        )
        toggle.grid(row=0, column=2, padx=(4, 10), pady=(8, 4))
        theme.make_focusable(toggle, activate=toggle.toggle)

        actions = ctk.CTkFrame(card, fg_color="transparent")
        actions.grid(row=1, column=0, columnspan=3, sticky="ew", padx=10, pady=(0, 6))
        buttons = [
            ("Naik", lambda uid=step.step_uid: self._engine.move_step(uid, -1), index > 0),
            ("Turun", lambda uid=step.step_uid: self._engine.move_step(uid, 1), index < total - 1),
            ("Hapus", lambda uid=step.step_uid: self._engine.remove_step(uid), True),
        ]
        for column, (text, action, enabled) in enumerate(buttons):
            style = theme.secondary_button_style()
            style["height"] = 28
            button = ctk.CTkButton(
                actions, text=text, width=70, command=lambda a=action: self._structural(a), **style
            )
            button.grid(row=0, column=column, padx=(0, 6))
            if not enabled:
                button.configure(state="disabled")
            theme.make_focusable(button)

        def on_param(key: str, value: Any, uid: str = step.step_uid) -> None:
            self._engine.update_step_param(uid, key, value)
            self._on_change()

        build_param_controls(card, processor.params_schema, step.params, on_param).grid(
            row=2, column=0, columnspan=3, sticky="ew", padx=10, pady=(0, 4)
        )
        return card
