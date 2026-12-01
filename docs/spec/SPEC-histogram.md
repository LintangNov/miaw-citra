# Spec: Histogram Analytics and Fast Renderer - V1

Module ID: `histogram`
Lokasi Kode: `src/analytics/histogram.py`

## Objective

Memenuhi syarat wajib tugas mata kuliah bahwa **histogram tersedia di setiap fitur** (baik pada 8 metode tunggal maupun Pipeline Builder, serta di semua 4 mode input). Modul ini menghitung distribusi intensitas piksel `0..255` secara akurat dan merendernya menjadi gambar kanvas yang cukup cepat untuk pembaruan real-time (`>= 25 FPS`) pada video dan live kamera.

## Data Contract

```python
from dataclasses import dataclass
import numpy as np


@dataclass(frozen=True)
class HistogramStats:
    """Statistik deskriptif nyata yang dihitung dari citra."""

    mean: float
    std: float
    min_val: int
    max_val: int
    pixel_count: int
    otsu_threshold: int | None = None


@dataclass(frozen=True)
class HistogramData:
    """Data histogram bin 0..255 untuk mode Grayscale dan RGB."""

    luma_bins: np.ndarray      # shape (256,), dtype float32, berisi count mentah (sum == H * W)
    r_bins: np.ndarray         # shape (256,)
    g_bins: np.ndarray         # shape (256,)
    b_bins: np.ndarray         # shape (256,)
    stats: HistogramStats
```

Semua bin berisi jumlah piksel mentah (bukan dinormalisasi). Normalisasi tinggi kurva hanya dilakukan di dalam fungsi render.

### Signature Fungsi Publik (`src/analytics/histogram.py`)

```python
HistogramMode = Literal["grayscale", "rgb"]
ThemeName = Literal["light", "dark"]

def compute_histogram(frame_bgr: np.ndarray, otsu_threshold: int | None = None) -> HistogramData: ...

def render_histogram_image(
    data: HistogramData,
    width: int,
    height: int,
    mode: HistogramMode = "grayscale",
    theme: ThemeName = "dark",
) -> np.ndarray: ...  # RGB uint8, shape (height, width, 3)

def render_empty_histogram(width: int, height: int, theme: ThemeName = "dark") -> np.ndarray: ...
```

### Palet Warna (Satu Sumber)

`histogram.py` mendefinisikan konstanta `HISTOGRAM_PALETTE: dict[ThemeName, dict[str, str]]` berisi hex `background`, `axis`, `text`, `luma`, `red`, `green`, `blue`, dan `signal` untuk tema `light` dan `dark`, sesuai tabel token di `docs/DESIGN.md`. `src/ui/theme.py` mengimpor konstanta ini (arah `ui -> analytics` diperbolehkan) dan tidak menyalin ulang nilainya, agar warna kurva di kanvas dan warna widget UI tidak bisa berbeda.

## Functional Requirements

1. **Perhitungan Cepat (`compute_histogram`):**
   - Menghitung histogram 256-bin (`[0, 256]`) menggunakan `cv2.calcHist`.
   - Menghitung `luma_bins` dari konversi grayscale (`cv2.cvtColor(..., cv2.COLOR_BGR2GRAY)`), serta `r_bins`, `g_bins`, `b_bins` dari channel terpisah.
   - Menghitung statistik nyata (`mean`, `std`, `min_val`, `max_val`, `pixel_count`) dari citra grayscale.
   - Menerima parameter opsional `otsu_threshold: int | None` dari metadata hasil proses untuk ditampilkan sebagai penanda garis vertikal pada grafik After.
   - Opsional downsampling (misal `cv2.resize` ke lebar max `320px` khusus untuk kalkulasi histogram saat mode live video/kamera jika resolusi sumber `> 1080p`) atau perhitungan langsung jika ringan.

2. **Fast Canvas Rendering (`render_histogram_image`):**
   - **Larangan:** Tidak menggunakan `matplotlib.pyplot` di loop frame real-time.
   - Merender grafik ke array `np.ndarray` (`RGB` `uint8`) berukuran tetap sesuai panel (misal `420 x 150` px) menggunakan primitive OpenCV (`cv2.line`, `cv2.polylines`, `cv2.fillPoly`, `cv2.putText`).
   - Mendukung parameter `mode: "grayscale" | "rgb"` dan `theme: "light" | "dark"`:
     - Warna background, sumbu, teks, dan kurva channel mengambil palet terverifikasi dari `docs/DESIGN.md` (`#081c2a` / `#f1f9fe`, RGB `#f87171/#4ade80/#60a5fa` di Dark Mode dan `#b91c1c/#15803d/#1d4ed8` di Light Mode).
   - Jika `otsu_threshold` tidak `None`, menggambar garis putus-putus vertikal warna `accent.signal` (`#f59e0b` Dark / `#b45309` Light) pada posisi $x = \text{round}(T / 255 \times \text{plot\_width})$ disertai label nilai `T=...`.
   - Menggambar label sumbu X (`0`, `128`, `255`) dan garis grid halus yang tidak mengganggu keterbacaan kurva.

## Boundaries

- Tidak mengimpor `customtkinter` atau `tkinter`.
- Mengembalikan array RGB `uint8` (atau `PIL.Image`) yang siap langsung dikonversi oleh `desktop-ui` menjadi `CTkImage`.
- Saat input `frame_bgr` adalah `None` (Empty state), menyediakan fungsi `render_empty_histogram(width, height, theme)` yang menampilkan sumbu dasar datar dan teks `"Menunggu input citra"`.

## Success Criteria

1. Jumlah seluruh bin non-normalisasi pada `luma_bins` sama persis dengan `H * W` piksel frame yang dihitung.
2. Pada citra konstan bernilai `128`, tepat bin indeks `128` bernilai maksimum dan bin lainnya `0`.
3. Waktu total `compute_histogram` + `render_histogram_image` (untuk Before + After sekaligus) di bawah `5 ms` per frame pada resolusi preview standar.
4. Kurva dan teks pada gambar histogram hasil render terbaca jelas pada tema Light maupun Dark.
