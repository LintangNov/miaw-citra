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
    theme: ThemeName = "light",
) -> np.ndarray: ...  # RGB uint8, shape (height, width, 3)

def render_empty_histogram(width: int, height: int, theme: ThemeName = "light") -> np.ndarray: ...
```

### Palet Warna (Satu Sumber)

`histogram.py` mendefinisikan konstanta `HISTOGRAM_PALETTE: dict[ThemeName, dict[str, str]]` berisi hex `background`, `axis`, `text`, `luma`, `red`, `green`, `blue`, dan `signal`. V1 hanya wajib mengisi tema `light` (UI hanya memanggil `theme="light"`): `background` `#ffffff`, `axis` `#d5dde4`, `text` `#4b5d6b`, `luma` `#081c2a`, `red` `#b91c1c`, `green` `#15803d`, `blue` `#1d4ed8`, `signal` `#b45309`. Entri `dark` boleh ada tapi tidak dipakai. `src/ui/theme.py` mengimpor konstanta ini (arah `ui -> analytics` diperbolehkan) dan tidak menyalin ulang nilainya, agar warna kurva di kanvas dan warna widget UI tidak bisa berbeda.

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
   - Mendukung parameter `mode: "grayscale" | "rgb"` dan `theme` (V1 memakai `"light"`):
     - Warna background, sumbu, teks, dan kurva channel mengambil palet terverifikasi dari `docs/DESIGN.md` lewat `HISTOGRAM_PALETTE["light"]` (luma `#081c2a`, RGB `#b91c1c/#15803d/#1d4ed8`).
   - Jika `otsu_threshold` tidak `None`, menggambar garis putus-putus vertikal warna `accent.signal` (`#b45309`) pada posisi $x = \text{round}(T / 255 \times \text{plot\_width})$ disertai label nilai `T=...`.
   - Menggambar label sumbu X (`0`, `128`, `255`) dan garis grid halus yang tidak mengganggu keterbacaan kurva.

## Boundaries

- Tidak mengimpor `customtkinter` atau `tkinter`.
- Mengembalikan array RGB `uint8` (atau `PIL.Image`) yang siap langsung dikonversi oleh `desktop-ui` menjadi `CTkImage`.
- Saat input `frame_bgr` adalah `None` (Empty state), menyediakan fungsi `render_empty_histogram(width, height, theme)` yang menampilkan sumbu dasar datar dan teks `"Menunggu input citra"`.

### Detail Implementasi dan Verifikasi T-2.2

- Histogram menghitung seluruh piksel frame yang diberikan, tanpa downsampling internal. Batas resolusi preview tetap menjadi tanggung jawab sumber media.
- Validasi frame dilakukan lokal di modul analytics agar tidak mengimpor engine. Grayscale dan angka real non-uint8 dinormalisasi sesuai aturan frame proyek; nilai non-finite, bentuk salah, dan tipe nonnumerik/kompleks ditolak dengan `ValueError`.
- `otsu_threshold` menerima integer `0..255` atau `None`. Dimensi kanvas harus integer positif; kanvas sangat kecil dirender pada bidang minimal `160x100` lalu diperkecil ke ukuran yang diminta. Mode dan tema asing ditolak dengan `ValueError`.
- Koordinat marker memperhitungkan margin bidang plot; nilai `0` dan `255` tetap berada di dalam sumbu. Warna hasil kanvas adalah RGB, sedangkan input citra adalah BGR.
- Benchmark mencakup perhitungan dan rendering dua citra berbeda (Before/After), kanvas `420x150`, mode Grayscale/RGB, dan kedua tema. Setelah 10 warm-up, laporkan rata-rata dan persentil ke-95 dari 50 pengukuran pada preview `640x480`, `720x405`, dan `960x540`, serta jumlah thread OpenCV. Target rata-rata pasangan adalah `< 5 ms`; hasil bergantung pada perangkat dan jumlah thread. Modul dan benchmark memakai konfigurasi thread aplikasi yang tersedia. Pengukuran ini bukan jaminan FPS aplikasi yang sudah terintegrasi.

## Success Criteria

1. Jumlah seluruh bin non-normalisasi pada `luma_bins` sama persis dengan `H * W` piksel frame yang dihitung.
2. Pada citra konstan bernilai `128`, tepat bin indeks `128` bernilai maksimum dan bin lainnya `0`.
3. Waktu total `compute_histogram` + `render_histogram_image` (untuk Before + After sekaligus) di bawah `5 ms` per frame pada resolusi preview standar.
4. Kurva dan teks pada gambar histogram hasil render terbaca jelas pada tema light.

## Catatan Verifikasi Implementasi (2026-12-01)

Lingkungan pengujian: Windows, Python 3.13.3, OpenCV 4.12.0, NumPy 2.2.6, pytest 9.2.0, OpenCV 12 thread. Interpreter `python` pada PATH menunjuk Python 3.12 tanpa pytest; pengujian memakai executable Python 3.13 secara eksplisit:

```powershell
& "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe" -m pytest -v --tb=short -s
```

Hasil setelah perubahan kode terakhir: **192 passed, 3 failed** dari 195 test. Seluruh 183 test non-benchmark lolos, termasuk 120 test metode milik Anggota 2, 49 test fungsi histogram, dan 14 test fondasi/pipeline yang sudah ada. Tiga kegagalan berada pada batas waktu benchmark di bawah. Task T-2.2 tetap terbuka.

| Preview | Mode | Tema | Mean pasangan (ms) | P95 (ms) | Target mean < 5 ms |
|---|---|---|---:|---:|---|
| 640x480 | Grayscale | Light | 2.588 | 4.200 | Lolos |
| 640x480 | Grayscale | Dark | 2.691 | 3.811 | Lolos |
| 640x480 | RGB | Light | 4.673 | 10.555 | Lolos |
| 640x480 | RGB | Dark | 3.149 | 4.460 | Lolos |
| 720x405 | Grayscale | Light | 2.280 | 3.485 | Lolos |
| 720x405 | Grayscale | Dark | 4.200 | 7.312 | Lolos |
| 720x405 | RGB | Light | 6.248 | 8.569 | Belum lolos |
| 720x405 | RGB | Dark | 2.376 | 3.614 | Lolos |
| 960x540 | Grayscale | Light | 4.701 | 6.883 | Lolos |
| 960x540 | Grayscale | Dark | 4.885 | 7.965 | Lolos |
| 960x540 | RGB | Light | 7.298 | 12.620 | Belum lolos |
| 960x540 | RGB | Dark | 6.171 | 11.857 | Belum lolos |

Optimasi yang diterapkan: cache terbatas untuk sumbu/kanvas statis (hasil selalu disalin sebelum digambar), statistik dari count histogram, dan penyusunan piksel dalam satu baris untuk mengurangi overhead worker OpenCV. Seluruh piksel tetap dihitung. Hasil beberapa putaran berfluktuasi; pengaturan satu thread yang diuji secara terpisah juga belum memberi hasil konsisten di bawah batas. Konfigurasi thread global tidak diubah oleh modul atau test final.

Inspeksi visual hasil render mencakup kedua tema, mode Grayscale/RGB, marker Otsu, dan Empty. Ini pemeriksaan gambar keluaran modul, bukan uji aplikasi desktop atau FPS video/kamera. Langkah berikutnya adalah profil performa pada perangkat target dan pengujian ulang batas 5 ms sebelum T-2.2 ditandai selesai.
