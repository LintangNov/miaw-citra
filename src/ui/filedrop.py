"""Drag-and-drop file dari Windows Explorer ke window, tanpa dependensi tambahan.

Memakai `DragAcceptFiles` dan pesan `WM_DROPFILES` lewat `ctypes`, dengan mengganti
window procedure jendela utama. Path yang dijatuhkan dimasukkan ke antrean dan
diproses di loop `after()` aplikasi, jadi tidak ada akses widget dari dalam hook.
Di luar Windows, `enable_file_drop` tidak melakukan apa-apa.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from typing import Any

WM_DROPFILES = 0x0233
GWLP_WNDPROC = -4

_hooks: dict[int, Any] = {}  # menjaga referensi callback ctypes agar tidak di-garbage-collect


def enable_file_drop(root: Any, on_drop: Callable[[list[str]], None]) -> bool:
    """Mengaktifkan drop file pada window `root`. Mengembalikan False jika tidak didukung."""
    if sys.platform != "win32":
        return False
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    shell32 = ctypes.windll.shell32
    LRESULT = ctypes.c_ssize_t
    WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

    user32.CallWindowProcW.restype = LRESULT
    user32.CallWindowProcW.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    set_long = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
    set_long.restype = ctypes.c_void_p
    set_long.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
    shell32.DragQueryFileW.argtypes = [ctypes.c_void_p, wintypes.UINT, ctypes.c_wchar_p, wintypes.UINT]
    shell32.DragQueryFileW.restype = wintypes.UINT
    shell32.DragFinish.argtypes = [ctypes.c_void_p]
    shell32.DragAcceptFiles.argtypes = [wintypes.HWND, wintypes.BOOL]

    root.update_idletasks()
    hwnd = int(root.wm_frame(), 16)
    old_proc: list[int] = [0]

    def window_proc(h: int, msg: int, wparam: int, lparam: int) -> int:
        if msg == WM_DROPFILES:
            handle = ctypes.c_void_p(wparam)
            count = shell32.DragQueryFileW(handle, 0xFFFFFFFF, None, 0)
            paths: list[str] = []
            for index in range(count):
                length = shell32.DragQueryFileW(handle, index, None, 0)
                buffer = ctypes.create_unicode_buffer(length + 1)
                shell32.DragQueryFileW(handle, index, buffer, length + 1)
                paths.append(buffer.value)
            shell32.DragFinish(handle)
            if paths:
                on_drop(paths)
            return 0
        return user32.CallWindowProcW(old_proc[0], h, msg, wparam, lparam)

    callback = WNDPROC(window_proc)
    _hooks[hwnd] = callback
    old_proc[0] = set_long(hwnd, GWLP_WNDPROC, ctypes.cast(callback, ctypes.c_void_p))
    shell32.DragAcceptFiles(hwnd, True)
    return True
