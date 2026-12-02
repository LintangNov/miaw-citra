"""Ikon dari font bawaan Windows (Segoe Fluent Icons, fallback Segoe MDL2 Assets).

Glyph dirender sekali ke gambar kecil lalu di-cache, jadi tidak ada file ikon
yang diunduh dan tidak ada dependensi tambahan.
"""

from __future__ import annotations

import os
from functools import lru_cache

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageFont, ImageTk

from src.ui import theme

# Ikon hanya untuk hal yang dikenali semua umur: sumber input, simpan, putar/jeda,
# dan status error/info. Aksi lain cukup memakai teks (docs/DESIGN.md bagian 3).
GLYPHS: dict[str, str] = {
    "photo": "\ue91b",
    "video": "\ue714",
    "camera": "\ue722",
    "record": "\ue7c8",
    "live": "\ue93e",
    "save": "\ue896",
    "play": "\ue768",
    "pause": "\ue769",
    "error": "\ue783",
    "info": "\ue946",
}

_FONT_FILES = ("SegoeIcons.ttf", "segmdl2.ttf")
_RENDER_SCALE = 3


@lru_cache(maxsize=1)
def _font_path() -> str | None:
    fonts_dir = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    for name in _FONT_FILES:
        path = os.path.join(fonts_dir, name)
        if os.path.exists(path):
            return path
    return None


@lru_cache(maxsize=None)
def _render(glyph: str, color: str, size: int) -> Image.Image | None:
    path = _font_path()
    if path is None:
        return None
    pixels = size * _RENDER_SCALE
    font = ImageFont.truetype(path, pixels)
    image = Image.new("RGBA", (pixels, pixels), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    if draw.textbbox((0, 0), glyph, font=font) == (0, 0, 0, 0):
        return None
    draw.text((pixels / 2, pixels / 2), glyph, font=font, fill=color, anchor="mm")
    return image if image.getbbox() else None


@lru_cache(maxsize=None)
def photo(name: str, color: str, pixels: int) -> ImageTk.PhotoImage | None:
    """PhotoImage ukuran piksel layar, untuk digambar langsung di `tkinter.Canvas`."""
    glyph = GLYPHS.get(name)
    image = _render(glyph, color, theme.ICON_SIZE) if glyph else None
    if image is None:
        return None
    return ImageTk.PhotoImage(image.resize((pixels, pixels), Image.LANCZOS))


@lru_cache(maxsize=None)
def icon(name: str, color: str = theme.TEXT_PRIMARY, size: int = theme.ICON_SIZE) -> ctk.CTkImage | None:
    """CTkImage ikon `name`, atau `None` jika font ikon tidak tersedia."""
    glyph = GLYPHS.get(name)
    if glyph is None:
        return None
    image = _render(glyph, color, size)
    if image is None:
        return None
    return ctk.CTkImage(light_image=image, size=(size, size))
