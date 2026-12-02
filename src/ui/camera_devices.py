"""Nama perangkat kamera dari Windows (DirectShow), tanpa dependensi tambahan.

`CameraSource` membuka kamera dengan `cv2.VideoCapture(i, cv2.CAP_DSHOW)`. OpenCV
memberi indeks sesuai urutan kategori DirectShow "Video Input Device", jadi daftar
nama di sini memakai urutan yang sama: nama ke-i adalah kamera indeks i.

Enumerasi memakai COM lewat `ctypes`:
ICreateDevEnum -> IEnumMoniker -> IMoniker.BindToStorage -> IPropertyBag("FriendlyName").
"""

from __future__ import annotations

import ctypes
import sys
import threading
from collections.abc import Callable
from ctypes import POINTER, byref, c_long, c_ubyte, c_uint, c_uint16, c_uint32, c_ulong, c_ushort, c_void_p, c_wchar_p

MAX_LABEL = 28

_CLSID_SYSTEM_DEVICE_ENUM = "{62BE5D10-60EB-11d0-BD3B-00A0C911CE86}"
_IID_ICREATE_DEV_ENUM = "{29840822-5B84-11D0-BD3B-00A0C911CE86}"
_CLSID_VIDEO_INPUT_CATEGORY = "{860BB310-5D01-11d0-BD3B-00A0C911CE86}"
_IID_IPROPERTY_BAG = "{55272A00-42CB-11CE-8135-00AA004BB851}"
_CLSCTX_INPROC_SERVER = 1
_COINIT_APARTMENTTHREADED = 2
_VT_BSTR = 8


class _GUID(ctypes.Structure):
    _fields_ = [("Data1", c_uint32), ("Data2", c_uint16), ("Data3", c_uint16), ("Data4", c_ubyte * 8)]


class _VARIANT(ctypes.Structure):
    _fields_ = [("vt", c_ushort), ("r1", c_ushort), ("r2", c_ushort), ("r3", c_ushort),
                ("value", c_void_p), ("extra", c_void_p)]


def _method(obj: c_void_p, index: int, *argtypes: object) -> Callable[..., int]:
    """Memanggil method COM ke-`index` dari vtable objek `obj`."""
    vtable = ctypes.cast(obj, POINTER(POINTER(c_void_p))).contents
    prototype = ctypes.WINFUNCTYPE(c_long, c_void_p, *argtypes)
    function = prototype(vtable[index])
    return lambda *args: function(obj, *args)


def _release(obj: c_void_p) -> None:
    if obj:
        vtable = ctypes.cast(obj, POINTER(POINTER(c_void_p))).contents
        ctypes.WINFUNCTYPE(c_ulong, c_void_p)(vtable[2])(obj)


def list_camera_names() -> list[str] | None:
    """Nama kamera sesuai urutan indeks OpenCV CAP_DSHOW.

    Mengembalikan `None` jika tidak didukung (bukan Windows atau COM gagal),
    dan list kosong jika Windows tidak menemukan kamera.
    """
    if sys.platform != "win32":
        return None
    ole32 = ctypes.windll.ole32
    oleaut32 = ctypes.windll.oleaut32
    ole32.CoInitializeEx.argtypes = [c_void_p, c_uint32]
    ole32.CoCreateInstance.argtypes = [POINTER(_GUID), c_void_p, c_uint32, POINTER(_GUID), POINTER(c_void_p)]
    ole32.CLSIDFromString.argtypes = [c_wchar_p, POINTER(_GUID)]

    def guid(text: str) -> _GUID:
        value = _GUID()
        ole32.CLSIDFromString(text, byref(value))
        return value

    initialized = ole32.CoInitializeEx(None, _COINIT_APARTMENTTHREADED) in (0, 1)
    dev_enum, enum = c_void_p(), c_void_p()
    names: list[str] = []
    try:
        clsid, iid = guid(_CLSID_SYSTEM_DEVICE_ENUM), guid(_IID_ICREATE_DEV_ENUM)
        if ole32.CoCreateInstance(byref(clsid), None, _CLSCTX_INPROC_SERVER, byref(iid), byref(dev_enum)) != 0:
            return None
        category = guid(_CLSID_VIDEO_INPUT_CATEGORY)
        create_enum = _method(dev_enum, 3, POINTER(_GUID), POINTER(c_void_p), c_uint)
        if create_enum(byref(category), byref(enum), 0) != 0 or not enum:
            return []  # S_FALSE: kategori kosong, tidak ada kamera

        bag_iid = guid(_IID_IPROPERTY_BAG)
        next_item = _method(enum, 3, c_ulong, POINTER(c_void_p), POINTER(c_ulong))
        while True:
            moniker, fetched = c_void_p(), c_ulong()
            if next_item(1, byref(moniker), byref(fetched)) != 0 or not moniker:
                break
            name = f"Kamera {len(names)}"
            bag = c_void_p()
            try:
                bind = _method(moniker, 9, c_void_p, c_void_p, POINTER(_GUID), POINTER(c_void_p))
                if bind(None, None, byref(bag_iid), byref(bag)) == 0 and bag:
                    variant = _VARIANT()
                    read = _method(bag, 3, c_wchar_p, POINTER(_VARIANT), c_void_p)
                    if read("FriendlyName", byref(variant), None) == 0 and variant.vt == _VT_BSTR and variant.value:
                        name = ctypes.wstring_at(variant.value).strip() or name
                    oleaut32.VariantClear(byref(variant))
            finally:
                _release(bag)
                _release(moniker)
            names.append(name)
        return names
    except OSError:
        return None
    finally:
        _release(enum)
        _release(dev_enum)
        if initialized:
            ole32.CoUninitialize()


def camera_labels(names: list[str] | None) -> list[str]:
    """Label menu: nama perangkat, diberi nomor jika kembar, dipendekkan jika terlalu panjang."""
    if names is None:
        return [f"Kamera {i}" for i in range(4)]
    labels: list[str] = []
    for name in names:
        short = name if len(name) <= MAX_LABEL else name[: MAX_LABEL - 3].rstrip() + "..."
        label, count = short, 2
        while label in labels:
            label = f"{short} ({count})"
            count += 1
        labels.append(label)
    return labels


def load_camera_names_async(callback: Callable[[list[str] | None], None]) -> None:
    """Enumerasi di thread latar. `callback` dipanggil dari thread itu, jadi pemanggil
    harus meneruskan hasilnya ke main thread Tk (misalnya lewat antrean + `after`)."""

    def worker() -> None:
        try:
            result = list_camera_names()
        except Exception:  # noqa: BLE001 - enumerasi gagal: UI memakai label cadangan
            result = None
        callback(result)

    threading.Thread(target=worker, daemon=True, name="camera-devices").start()
