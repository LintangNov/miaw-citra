"""Token warna, font, dan gaya widget untuk desktop-ui.

Nilai hex mengikuti tabel token di `docs/DESIGN.md` bagian 2. File UI lain
mengambil warna dari konstanta di sini, bukan menulis hex sendiri.
"""

from __future__ import annotations

import tkinter.font as tkfont
from collections.abc import Callable
from typing import Any

import customtkinter as ctk

# --- Token warna (docs/DESIGN.md bagian 2) ------------------------------------
BG_WINDOW = "#f4f5f7"
BG_SURFACE = "#ffffff"
BG_TRACK = "#eceef1"
BG_HOVER = "#e6e9ed"
BG_SELECTED = "#eaeef4"
BORDER_DIVIDER = "#e3e6ea"
BORDER_CONTROL = "#848a93"
TEXT_PRIMARY = "#2a2f37"
TEXT_SECONDARY = "#454b55"
TEXT_MUTED = "#5f6671"
TEXT_DISABLED = "#a3a8b0"
ACTION_PRIMARY_BG = "#44546a"
ACTION_PRIMARY_HOVER = "#55667e"
ACTION_PRIMARY_FG = "#ffffff"
BORDER_FOCUS = ACTION_PRIMARY_BG

# --- Ukuran (docs/DESIGN.md bagian 3 dan 4) ----------------------------------
PAD = 12
GAP = 8
RADIUS = 10
RADIUS_CONTROL = 8
CONTROL_HEIGHT = 32
ICON_SIZE = 16
TOP_BAR_HEIGHT = 56
STATUS_BAR_HEIGHT = 28
SIDEBAR_WIDTH = 264
SIDEBAR_MIN_WIDTH = 220
SIDEBAR_MAX_WIDTH = 420
INSPECTOR_WIDTH = 300
INSPECTOR_MIN_WIDTH = 260
INSPECTOR_MAX_WIDTH = 480
CENTER_MIN_WIDTH = 420
HISTOGRAM_HEIGHT = 200
STACK_BREAKPOINT = 720  # lebar tengah (px logis) di bawah ini: Asli/Hasil ditumpuk

_font_cache: dict[str, ctk.CTkFont] = {}


def _ui_family() -> str:
    """`Segoe UI Variable Text` di Windows 11, `Segoe UI` di Windows 10."""
    families = set(tkfont.families())
    return "Segoe UI Variable Text" if "Segoe UI Variable Text" in families else "Segoe UI"


def _font(key: str, size: int, weight: str = "normal", mono: bool = False) -> ctk.CTkFont:
    if key not in _font_cache:
        family = "Consolas" if mono else _ui_family()
        _font_cache[key] = ctk.CTkFont(family=family, size=size, weight=weight)
    return _font_cache[key]


def font_title() -> ctk.CTkFont:
    return _font("title", 14, "bold")


def font_body() -> ctk.CTkFont:
    return _font("body", 13)


def font_body_bold() -> ctk.CTkFont:
    return _font("body_bold", 13, "bold")


def font_caption() -> ctk.CTkFont:
    return _font("caption", 12)


def font_mono() -> ctk.CTkFont:
    return _font("mono", 12, mono=True)


def apply_theme() -> None:
    """Mengunci CustomTkinter ke light mode. Dipanggil sekali sebelum window dibuat."""
    ctk.set_appearance_mode("light")


# --- Gaya widget ----------------------------------------------------------------
def primary_button() -> dict[str, Any]:
    return {
        "height": CONTROL_HEIGHT, "corner_radius": RADIUS_CONTROL, "border_width": 0,
        "fg_color": ACTION_PRIMARY_BG, "hover_color": ACTION_PRIMARY_HOVER,
        "text_color": ACTION_PRIMARY_FG, "text_color_disabled": TEXT_DISABLED,
        "border_color": BORDER_FOCUS, "font": font_body(),
    }


def secondary_button() -> dict[str, Any]:
    return {
        "height": CONTROL_HEIGHT, "corner_radius": RADIUS_CONTROL, "border_width": 1,
        "fg_color": BG_SURFACE, "hover_color": BG_HOVER, "border_color": BORDER_CONTROL,
        "text_color": TEXT_PRIMARY, "text_color_disabled": TEXT_DISABLED, "font": font_body(),
    }


def small_button() -> dict[str, Any]:
    """Tombol teks kecil berbingkai untuk aksi sekunder (Reset, Hapus layer, Ganti)."""
    style = secondary_button()
    style.update(height=28, font=font_caption())
    return style


def set_primary_enabled(button: ctk.CTkButton, enabled: bool) -> None:
    """CTkButton tidak mengubah isian saat disabled, jadi gaya nonaktif ditulis eksplisit."""
    if enabled:
        button.configure(state="normal", fg_color=ACTION_PRIMARY_BG, border_width=0)
    else:
        button.configure(state="disabled", fg_color=BG_TRACK, border_width=0)


def option_menu() -> dict[str, Any]:
    return {
        "height": CONTROL_HEIGHT, "corner_radius": RADIUS_CONTROL,
        "fg_color": BG_TRACK, "button_color": BG_TRACK, "button_hover_color": BG_HOVER,
        "text_color": TEXT_PRIMARY, "text_color_disabled": TEXT_DISABLED,
        "dropdown_fg_color": BG_SURFACE, "dropdown_hover_color": BG_HOVER,
        "dropdown_text_color": TEXT_PRIMARY, "font": font_body(), "dropdown_font": font_body(),
    }


def slider() -> dict[str, Any]:
    return {
        "height": 16, "border_width": 0, "border_color": BORDER_FOCUS,
        "fg_color": BG_TRACK, "progress_color": BORDER_CONTROL,
        "button_color": ACTION_PRIMARY_BG, "button_hover_color": ACTION_PRIMARY_HOVER,
    }


def switch() -> dict[str, Any]:
    return {
        "switch_width": 34, "switch_height": 18, "border_width": 0, "border_color": BORDER_FOCUS,
        "fg_color": BORDER_CONTROL, "progress_color": ACTION_PRIMARY_BG,
        "button_color": BG_SURFACE, "button_hover_color": BG_SURFACE,
        "text_color": TEXT_PRIMARY, "text_color_disabled": TEXT_DISABLED, "font": font_body(),
    }


def entry() -> dict[str, Any]:
    return {
        "height": 28, "corner_radius": RADIUS_CONTROL, "border_width": 1,
        "border_color": BORDER_CONTROL, "fg_color": BG_SURFACE, "text_color": TEXT_PRIMARY,
        "font": font_mono(),
    }


def label(kind: str = "body") -> dict[str, Any]:
    """Gaya teks: `body`, `bold`, `title`, `muted`, `caption`, atau `mono`."""
    styles = {
        "body": (TEXT_PRIMARY, font_body),
        "bold": (TEXT_PRIMARY, font_body_bold),
        "title": (TEXT_PRIMARY, font_title),
        "muted": (TEXT_MUTED, font_body),
        "caption": (TEXT_MUTED, font_caption),
        "mono": (TEXT_MUTED, font_mono),
    }
    color, font = styles[kind]
    return {"text_color": color, "font": font()}


def divider(master: Any, vertical: bool = False) -> ctk.CTkFrame:
    if vertical:
        return ctk.CTkFrame(master, width=1, corner_radius=0, fg_color=BORDER_DIVIDER)
    return ctk.CTkFrame(master, height=1, corner_radius=0, fg_color=BORDER_DIVIDER)


# --- Aksesibilitas keyboard ------------------------------------------------------
_keyboard_navigation = False


def install_focus_tracking(root: Any) -> None:
    """Cincin fokus hanya tampil setelah `Tab`; klik mouse menyembunyikannya lagi."""

    def on_key(_event: Any) -> None:
        global _keyboard_navigation
        _keyboard_navigation = True

    def on_mouse(_event: Any) -> None:
        global _keyboard_navigation
        _keyboard_navigation = False

    root.bind_all("<KeyPress-Tab>", on_key, add="+")
    root.bind_all("<Shift-Tab>", on_key, add="+")
    root.bind_all("<ButtonPress>", on_mouse, add="+")


def make_focusable(
    widget: Any,
    activate: Callable[[], None] | None = None,
    step: Callable[[int], None] | None = None,
) -> None:
    """Membuat widget bisa dijangkau `Tab` dengan cincin fokus 2px.

    `activate` dipanggil saat `Enter`/`Space` (default `widget.invoke()`), `step`
    dipanggil dengan -1/+1 untuk panah kiri/kanan.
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
        if not _keyboard_navigation or saved:
            return
        if uses_border:
            saved.update(border_width=widget.cget("border_width"), border_color=widget.cget("border_color"))
            widget.configure(border_width=2, border_color=BORDER_FOCUS)
        else:
            saved.update(fg_color=widget.cget("fg_color"))
            widget.configure(fg_color=BG_HOVER)

    def on_focus_out(_event: Any) -> None:
        if saved and widget.winfo_exists():
            widget.configure(**saved)
            saved.clear()

    def enabled() -> bool:
        try:
            return widget.cget("state") != "disabled"
        except ValueError:
            return True

    def on_activate(_event: Any) -> str:
        if enabled():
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
        target.bind("<Left>", lambda _e: (step(-1) if enabled() else None) or "break", add="+")
        target.bind("<Right>", lambda _e: (step(1) if enabled() else None) or "break", add="+")
