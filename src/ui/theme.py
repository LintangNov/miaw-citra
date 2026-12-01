"""Token warna, font, dan helper gaya untuk desktop-ui (light mode saja).

Nilai hex mengikuti tabel token di `docs/DESIGN.md` bagian 2. File UI lain
mengambil warna dari konstanta di sini, bukan menulis hex sendiri. Warna kurva
histogram diambil dari `HISTOGRAM_PALETTE` di `src/analytics/histogram.py`.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import customtkinter as ctk

# --- Token warna (docs/DESIGN.md bagian 2) ------------------------------------
BG_CANVAS = "#f3f5f7"
BG_SURFACE = "#ffffff"
BG_SUBTLE = "#eef2f5"
BG_SELECTED = "#e1e8ee"
BG_ACCENT_SUBTLE = "#d6e8f5"
BG_ACCENT_SUBTLE_HOVER = "#c5def0"
SLIDER_PROGRESS = "#9cc6e2"
BORDER_DIVIDER = "#d5dde4"
BORDER_CONTROL = "#8494a1"
BORDER_FOCUS = "#0f6495"
TEXT_PRIMARY = "#081c2a"
TEXT_SECONDARY = "#134767"
TEXT_MUTED = "#4b5d6b"
TEXT_DISABLED = "#6b7b88"
ACTION_PRIMARY_BG = "#0f6495"
ACTION_PRIMARY_FG = "#ffffff"
ACTION_PRIMARY_HOVER = "#134767"
ACCENT_SIGNAL = "#b45309"
STATUS_ERROR = "#b91c1c"
STATUS_ERROR_BG = "#fdf2f2"

# --- Tipografi dan spacing (docs/DESIGN.md bagian 3) ---------------------------
UI_FONT_FAMILY = "Segoe UI"
MONO_FONT_FAMILY = "Consolas"

OUTER_PAD = 12
REGION_GAP = 10
PANEL_PAD = 12
ROW_GAP = 8
RADIUS_PANEL = 8
RADIUS_BUTTON = 6
RADIUS_BADGE = 4
CONTROL_HEIGHT = 32

CONTROL_RAIL_WIDTH = 310
HISTOGRAM_DOCK_HEIGHT = 210

_font_cache: dict[str, ctk.CTkFont] = {}


def _font(key: str, family: str, size: int, weight: str = "normal") -> ctk.CTkFont:
    """Membuat CTkFont sekali (setelah root window ada) lalu memakai ulang."""
    if key not in _font_cache:
        _font_cache[key] = ctk.CTkFont(family=family, size=size, weight=weight)
    return _font_cache[key]


def font_title() -> ctk.CTkFont:
    return _font("title", UI_FONT_FAMILY, 15, "bold")


def font_section() -> ctk.CTkFont:
    return _font("section", UI_FONT_FAMILY, 13, "bold")


def font_body() -> ctk.CTkFont:
    return _font("body", UI_FONT_FAMILY, 12)


def font_mono() -> ctk.CTkFont:
    return _font("mono", MONO_FONT_FAMILY, 11)


def apply_theme() -> None:
    """Mengunci CustomTkinter ke light mode. Dipanggil sekali sebelum window dibuat."""
    ctk.set_appearance_mode("light")


def histogram_palette() -> dict[str, str]:
    """Mengambil palet kanvas histogram light dari modul analytics (satu sumber warna).

    Melempar `ImportError` jika `src/analytics/histogram.py` belum tersedia.
    """
    from src.analytics.histogram import HISTOGRAM_PALETTE

    return HISTOGRAM_PALETTE["light"]


# --- Gaya widget siap pakai ---------------------------------------------------
def primary_button_style() -> dict[str, Any]:
    """Tombol aksi utama: satu per area (Simpan Hasil, Tambah Langkah)."""
    return {
        "height": CONTROL_HEIGHT,
        "fg_color": ACTION_PRIMARY_BG,
        "hover_color": ACTION_PRIMARY_HOVER,
        "text_color": ACTION_PRIMARY_FG,
        "text_color_disabled": BG_SELECTED,
        "corner_radius": RADIUS_BUTTON,
        "border_width": 0,
        "border_color": BORDER_FOCUS,
        "font": font_body(),
    }


def set_primary_enabled(button: ctk.CTkButton, enabled: bool) -> None:
    """CTkButton tidak mengubah isian saat disabled, jadi tombol utama diberi gaya nonaktif eksplisit."""
    if enabled:
        button.configure(state="normal", fg_color=ACTION_PRIMARY_BG, border_width=0)
    else:
        button.configure(
            state="disabled", fg_color=BG_SUBTLE, border_width=1, border_color=BORDER_DIVIDER,
            text_color_disabled=TEXT_DISABLED,
        )


def secondary_button_style() -> dict[str, Any]:
    """Tombol standar desktop: putih, outline abu-abu 1px."""
    return {
        "height": CONTROL_HEIGHT,
        "fg_color": BG_SURFACE,
        "hover_color": BG_SUBTLE,
        "text_color": TEXT_PRIMARY,
        "text_color_disabled": TEXT_DISABLED,
        "corner_radius": RADIUS_BUTTON,
        "border_width": 1,
        "border_color": BORDER_CONTROL,
        "font": font_body(),
    }


def selected_button_style() -> dict[str, Any]:
    """Tombol sekunder dalam keadaan terpilih (sumber input aktif)."""
    style = secondary_button_style()
    style.update(
        fg_color=BG_SELECTED,
        hover_color=BG_SELECTED,
        border_color=ACTION_PRIMARY_BG,
        text_color=TEXT_PRIMARY,
    )
    return style


def option_menu_style() -> dict[str, Any]:
    return {
        "height": CONTROL_HEIGHT,
        "fg_color": BG_SURFACE,
        "button_color": BG_SUBTLE,
        "button_hover_color": BG_SELECTED,
        "text_color": TEXT_PRIMARY,
        "text_color_disabled": TEXT_DISABLED,
        "dropdown_fg_color": BG_SURFACE,
        "dropdown_hover_color": BG_SUBTLE,
        "dropdown_text_color": TEXT_PRIMARY,
        "corner_radius": RADIUS_BUTTON,
        "font": font_body(),
        "dropdown_font": font_body(),
    }


def segmented_style() -> dict[str, Any]:
    return {
        "height": CONTROL_HEIGHT,
        "fg_color": BORDER_CONTROL,
        # Segmen terpilih memakai biru muda + teks gelap (13.82:1). Biru tua + teks gelap gagal AA.
        "selected_color": BG_ACCENT_SUBTLE,
        "selected_hover_color": BG_ACCENT_SUBTLE_HOVER,
        "unselected_color": BG_SURFACE,
        "unselected_hover_color": BG_SUBTLE,
        "text_color": TEXT_PRIMARY,
        "text_color_disabled": TEXT_DISABLED,
        "corner_radius": RADIUS_BUTTON,
        "border_width": 1,
        "font": font_body(),
    }


def slider_style() -> dict[str, Any]:
    return {
        "height": 16,
        "fg_color": BORDER_DIVIDER,
        "progress_color": SLIDER_PROGRESS,
        "button_color": ACTION_PRIMARY_BG,
        "button_hover_color": ACTION_PRIMARY_HOVER,
        "border_color": BORDER_FOCUS,
        "border_width": 0,
    }


def checkbox_style() -> dict[str, Any]:
    return {
        "checkbox_width": 18,
        "checkbox_height": 18,
        "fg_color": ACTION_PRIMARY_BG,
        "hover_color": ACTION_PRIMARY_HOVER,
        "border_color": BORDER_CONTROL,
        "border_width": 1,
        "checkmark_color": ACTION_PRIMARY_FG,
        "text_color": TEXT_PRIMARY,
        "text_color_disabled": TEXT_DISABLED,
        "corner_radius": RADIUS_BADGE,
        "font": font_body(),
    }


def panel_style() -> dict[str, Any]:
    return {
        "fg_color": BG_SURFACE,
        "border_color": BORDER_DIVIDER,
        "border_width": 1,
        "corner_radius": RADIUS_PANEL,
    }


def label_style(kind: str = "body") -> dict[str, Any]:
    """Gaya label teks: `body`, `muted`, `section`, `title`, atau `mono`."""
    styles: dict[str, dict[str, Any]] = {
        "body": {"text_color": TEXT_PRIMARY, "font": font_body()},
        "muted": {"text_color": TEXT_MUTED, "font": font_body()},
        "section": {"text_color": TEXT_SECONDARY, "font": font_section()},
        "title": {"text_color": TEXT_PRIMARY, "font": font_title()},
        "mono": {"text_color": TEXT_MUTED, "font": font_mono()},
    }
    return dict(styles[kind])


# --- Aksesibilitas keyboard (R-32, R-39) ---------------------------------------
def make_focusable(
    widget: Any,
    activate: Callable[[], None] | None = None,
    step: Callable[[int], None] | None = None,
) -> None:
    """Membuat widget CustomTkinter bisa dijangkau `Tab` dengan cincin fokus 2px `border.focus`.

    - `activate`: dipanggil saat `Enter` atau `Space` ditekan (default `widget.invoke()`).
    - `step`: dipanggil dengan `-1` / `+1` saat panah kiri/kanan ditekan (untuk slider).
    CustomTkinter sudah otomatis memakai `cursor="hand2"` pada widget yang aktif.
    """
    target = getattr(widget, "_canvas", widget)
    target.configure(takefocus=1)

    try:
        widget.cget("border_color")
        uses_border = True
    except (ValueError, AttributeError):
        uses_border = False
    saved: dict[str, Any] = {}

    def on_focus_in(_event: Any) -> None:
        # Simpan gaya saat fokus masuk, karena gaya bisa berubah setelah widget dibuat.
        if uses_border:
            saved.update(border_width=widget.cget("border_width"), border_color=widget.cget("border_color"))
            widget.configure(border_width=2, border_color=BORDER_FOCUS)
        else:
            saved.update(button_color=widget.cget("button_color"))
            widget.configure(button_color=BORDER_FOCUS)

    def on_focus_out(_event: Any) -> None:
        if saved and widget.winfo_exists():
            widget.configure(**saved)
            saved.clear()

    def is_enabled() -> bool:
        try:
            return widget.cget("state") != "disabled"
        except ValueError:
            return True

    def on_activate(_event: Any) -> str:
        if is_enabled():
            if activate is not None:
                activate()
            elif hasattr(widget, "invoke"):
                widget.invoke()
        return "break"

    target.bind("<FocusIn>", on_focus_in, add="+")
    target.bind("<FocusOut>", on_focus_out, add="+")
    target.bind("<Return>", on_activate, add="+")
    target.bind("<space>", on_activate, add="+")

    if step is not None:
        def on_left(_event: Any) -> str:
            if is_enabled():
                step(-1)
            return "break"

        def on_right(_event: Any) -> str:
            if is_enabled():
                step(1)
            return "break"

        target.bind("<Left>", on_left, add="+")
        target.bind("<Right>", on_right, add="+")
