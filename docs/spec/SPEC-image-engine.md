# Spec: Image Engine (8 Methods + Chained Pipeline) - V1

Module ID: `image-engine`
Lokasi Kode: `src/engine/`

## Objective

Menyediakan mesin pemrosesan citra yang bersih, modular, dan bebas dependensi UI untuk menjalankan 8 metode pengolahan citra standar secara tunggal maupun dirangkai secara berurutan (*method chaining*) melalui `PipelineEngine`.

## Interface Contract (`src/engine/base.py`)

Setiap metode wajib mengimplementasikan kontrak seragam agar UI dan Pipeline Builder dapat membangun kontrol slider dan mengeksekusi langkah secara dinamis.

```python
from dataclasses import dataclass, field
from typing import Any, Protocol
import numpy as np


@dataclass(frozen=True)
class ParamSpec:
    """Definisi parameter tunggal untuk satu metode pengolahan citra."""

    key: str
    label: str
    kind: str                 # "int" | "float" | "choice" | "bool"
    default: int | float | str | bool
    min_val: float | None = None
    max_val: float | None = None
    step: float | None = None
    choices: tuple[str, ...] = ()


@dataclass
class PipelineStep:
    """Satu langkah terurut di dalam PipelineEngine."""

    step_uid: str
    method_id: str
    params: dict[str, Any] = field(default_factory=dict)
    enabled: bool = True


class BaseProcessor(Protocol):
    method_id: str
    display_name: str
    category: str             # "Enhancement" | "Restoration" | "Convolution" | "Segmentation"
    params_schema: tuple[ParamSpec, ...]

    def apply(self, frame_bgr: np.ndarray, params: dict[str, Any]) -> tuple[np.ndarray, dict[str, Any]]:
        """Memproses frame BGR uint8 dan mengembalikan (output_bgr_uint8, metadata)."""
        ...
```

## Spesifikasi 8 Metode Final

Semua metode menerima `frame_bgr: np.ndarray` (`uint8`, shape `(H, W, 3)`) dan wajib mengembalikan `output_bgr: np.ndarray` (`uint8`, shape `(H, W, 3)`) agar output langkah ke-$i$ selalu valid menjadi input langkah ke-$(i+1)$ di dalam pipeline.

### 1. `brightness_contrast` (Brightness & Contrast Stretching)
- **Kategori:** `Enhancement`
- **Mekanisme:**
  - Mode `linear`: $g(x,y) = \text{clip}(\alpha \cdot f(x,y) + \beta, 0, 255)$.
  - Mode `contrast_stretch` (Min-Max Stretching): memetakan $[r_{\min}, r_{\max}]$ ke $[0, 255]$ pada channel luminansi/intensitas.
- **Parameter:**
  - `mode`: choice (`"linear"`, `"contrast_stretch"`), default `"linear"`
  - `brightness`: int (`-100` s.d. `100`, step `1`), default `0`
  - `contrast`: float (`0.2` s.d. `3.0`, step `0.05`), default `1.0`

### 2. `negative` (Citra Negatif)
- **Kategori:** `Enhancement`
- **Mekanisme:** Membalik nilai piksel $s = 255 - r$.
- **Parameter:**
  - `blend`: float (`0.0` s.d. `1.0`, step `0.05`), default `1.0` (1.0 = negatif penuh, atau interpolasi halus jika digeser).
  - `grayscale_first`: bool, default `False` (opsional mengubah ke grayscale 3-channel sebelum dibalik).

### 3. `gamma` (Transformasi Gamma / Power-Law)
- **Kategori:** `Enhancement`
- **Mekanisme:** Menggunakan Look-Up Table (LUT) 256 elemen untuk $s = 255 \cdot (r / 255)^{\gamma}$ agar eksekusi real-time pada video/kamera tetap cepat.
- **Parameter:**
  - `gamma`: float (`0.1` s.d. `3.5`, step `0.05`), default `1.0`

### 4. `hist_equalization` (Histogram Equalization & CLAHE)
- **Kategori:** `Enhancement`
- **Mekanisme:**
  - Mode `standard`: Konversi BGR ke YCrCb, lakukan `cv2.equalizeHist` pada channel Y (luminansi), lalu konversi kembali ke BGR agar hue warna tidak rusak.
  - Mode `clahe`: Gunakan `cv2.createCLAHE` pada channel Y.
- **Parameter:**
  - `mode`: choice (`"standard"`, `"clahe"`), default `"standard"`
  - `clip_limit`: float (`1.0` s.d. `8.0`, step `0.5`), default `2.0` (dipakai pada mode `clahe`)
  - `tile_size`: int (`4` s.d. `16`, step `2`), default `8` (dipakai pada mode `clahe`)

### 5. `noise_filter` (Spatial Noise Filtering)
- **Kategori:** `Restoration`
- **Mekanisme:** Mendukung simulasi noise opsional (untuk demo di kelas) diikuti filter spasial untuk pembersihan derau.
  - Noise simulasi (`"none"`, `"salt_pepper"`, `"gaussian"`).
  - Filter pembersih: `"median"` (`cv2.medianBlur`), `"gaussian"` (`cv2.GaussianBlur`), `"mean"` (`cv2.blur`).
- **Parameter:**
  - `add_noise`: choice (`"none"`, `"salt_pepper"`, `"gaussian"`), default `"none"`
  - `noise_amount`: float (`0.0` s.d. `0.2`, step `0.01`), default `0.03`
  - `filter_type`: choice (`"median"`, `"gaussian"`, `"mean"`), default `"median"`
  - `kernel_size`: int (`3` s.d. `15`, step `2`, wajib ganjil), default `5`

### 6. `sharpening` (Image Sharpening / Convolution)
- **Kategori:** `Convolution`
- **Mekanisme:**
  - Mode `unsharp_mask`: $g = \text{clip}(f + k \cdot (f - \text{GaussianBlur}(f)), 0, 255)$.
  - Mode `laplacian`: Konvolusi kernel sharpening 3x3 (`[[0,-1,0],[-1,5,-1],[0,-1,0]]`) dicampur sesuai bobot kekuatan.
- **Parameter:**
  - `mode`: choice (`"unsharp_mask"`, `"laplacian"`), default `"unsharp_mask"`
  - `strength`: float (`0.0` s.d. `3.0`, step `0.1`), default `1.0`
  - `radius`: int (`3` s.d. `11`, step `2`, wajib ganjil), default `3`

### 7. `edge_detection` (Pendeteksian Tepi)
- **Kategori:** `Segmentation`
- **Mekanisme:** Konversi ke grayscale lalu terapkan operator deteksi tepi, hasilnya dikembalikan sebagai BGR 3-channel (`cv2.cvtColor(..., cv2.COLOR_GRAY2BGR)`):
  - `canny`: `cv2.Canny(gray, low_thresh, high_thresh)`
  - `sobel`: magnitudo gradien Sobel X dan Y dinormalisasi ke `0..255`
  - `prewitt`: konvolusi kernel Prewitt X dan Y, magnitudo dinormalisasi ke `0..255`
- **Parameter:**
  - `operator`: choice (`"canny"`, `"sobel"`, `"prewitt"`), default `"canny"`
  - `low_thresh`: int (`10` s.d. `200`, step `5`), default `50` (Canny)
  - `high_thresh`: int (`50` s.d. `300`, step `5`), default `150` (Canny)
  - `ksize`: int (`3` s.d. `7`, step `2`), default `3` (Sobel)

### 8. `thresholding` (Pengambangan Manual & Otsu)
- **Kategori:** `Segmentation`
- **Mekanisme:** Konversi ke grayscale, terapkan pengambangan biner `0` atau `255` (atau `binary_inv`), lalu kembalikan dalam format BGR 3-channel serta catat `otsu_threshold` di `metadata` agar dapat digambar sebagai garis vertikal di modul `histogram`.
- **Parameter:**
  - `mode`: choice (`"otsu"`, `"manual"`, `"adaptive_gaussian"`), default `"otsu"`
  - `threshold`: int (`0` s.d. `255`, step `1`), default `127` (dipakai pada mode `"manual"`)
  - `invert`: bool, default `False`

### Detail Implementasi Metode 5-8 (T-2.1)

- `restoration_seg.get_processors()` menyediakan instance keempat metode untuk discovery registry yang sudah tersedia.
- Parameter yang tidak diberikan memakai default pada `ParamSpec`. Nama parameter asing, tipe tidak sesuai, angka non-finite, nilai di luar rentang, dan ukuran kernel genap ditolak dengan `ValueError`. `step` float adalah interval kontrol UI; nilai float di dalam rentang tetap diterima. Canny mensyaratkan `low_thresh <= high_thresh`.
- Frame grayscale dinormalisasi menjadi BGR; angka real non-uint8 di-clip ke `0..255` sebelum konversi. Frame kosong, bentuk tidak sesuai, tipe nonnumerik/kompleks, dan nilai non-finite ditolak. Input tidak dimutasi.
- Salt & Pepper memilih `round(noise_amount * H * W)` piksel unik, dibagi antara hitam dan putih pada semua channel. Gaussian memakai mean `0` dan simpangan baku `255 * noise_amount` per channel. Noise baru dihasilkan setiap pemanggilan; pengujian mengendalikan generator acak tanpa menambah parameter publik.
- Laplacian mencampur citra sumber dan hasil kernel sharpening dengan bobot `strength`: `f + strength * (sharpened - f)`, lalu clipping. Kekuatan nol mengembalikan salinan citra sumber.
- Adaptive Gaussian memakai `C=2` dan ukuran blok ganjil terbesar hingga `11` yang muat pada sisi terpendek. Untuk sisi kurang dari 3 piksel, blok tetap `3` dengan replikasi batas OpenCV. Parameter ini konstanta internal.
- Hanya mode Otsu yang menghasilkan metadata `otsu_threshold`; mode manual/adaptive tidak memiliki nilai ambang Otsu global.

## Pipeline Builder Contract (`src/engine/pipeline.py`)

`PipelineEngine` mengelola daftar `list[PipelineStep]` secara berurutan:
- `add_step(method_id: str, index: int | None = None) -> PipelineStep`: Menambah langkah dengan parameter default dari `params_schema`.
- `remove_step(step_uid: str) -> None`: Menghapus langkah.
- `move_step(step_uid: str, direction: int) -> None`: Menggeser urutan langkah (`-1` naik, `+1` turun) dengan penjagaan batas index.
- `set_step_enabled(step_uid: str, enabled: bool) -> None`: Mengaktifkan atau menonaktifkan langkah tanpa menghapusnya.
- `update_step_param(step_uid: str, key: str, value: Any) -> None`: Memperbarui nilai parameter langkah tertentu.
- `run(frame_bgr: np.ndarray) -> tuple[np.ndarray, dict[str, Any]]`:
  - Jika pipeline kosong atau semua langkah `enabled=False`, mengembalikan salinan frame asli dan metadata `{"steps_applied": 0}`.
  - Jika terdapat langkah aktif, hasil `output_bgr` dari langkah $k$ langsung menjadi input `frame_bgr` untuk langkah $k+1$.
  - Metadata menggabungkan info terakhir (seperti `otsu_threshold` jika salah satu langkah adalah `thresholding`) dan jumlah langkah yang dieksekusi (`steps_applied`, `elapsed_ms`).

## Success Criteria

1. Semua 8 metode terdaftar di `METHOD_REGISTRY` dengan ID unik.
2. Urutan langkah yang berbeda pada `PipelineEngine` (misal `hist_equalization -> gamma -> negative` vs `negative -> gamma -> hist_equalization`) menghasilkan output yang konsisten dan teruji.
3. Tidak ada operasi mutasi pada array input asli (`frame_bgr` sumber tetap utuh untuk tampilan Before dan Histogram Before).
4. Satu frame ukuran `640x480` diproses oleh kombinasi 3 metode dalam waktu rata-rata `< 25 ms` pada CPU standar agar video/kamera tetap lancar.
