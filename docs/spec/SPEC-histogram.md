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

### Detail Implementasi dan Verifikasi T-2.2

- Histogram menghitung seluruh piksel frame yang diberikan, tanpa downsampling internal. Batas resolusi preview tetap menjadi tanggung jawab sumber media.
- Tiga channel warna pada frame BGR dengan minimal 65.536 piksel dihitung oleh tiga worker Python yang dipakai ulang, bersamaan dengan perhitungan luma pada thread pemanggil. Tiap worker hanya menghitung array melalui OpenCV; hasil digabung sebelum fungsi mengembalikan data. Frame kecil/grayscale tetap dihitung langsung. Pool memiliki batas tiga worker dan mengikuti shutdown interpreter, tanpa mengubah jumlah thread global OpenCV atau menyimpan hasil histogram antar frame.
- Validasi frame dilakukan lokal di modul analytics agar tidak mengimpor engine. Grayscale dan angka real non-uint8 dinormalisasi sesuai aturan frame proyek; nilai non-finite, bentuk salah, dan tipe nonnumerik/kompleks ditolak dengan `ValueError`.
- `otsu_threshold` menerima integer `0..255` atau `None`. Dimensi kanvas harus integer positif; kanvas sangat kecil dirender pada bidang minimal `160x100` lalu diperkecil ke ukuran yang diminta. Mode dan tema asing ditolak dengan `ValueError`.
- Koordinat marker memperhitungkan margin bidang plot; nilai `0` dan `255` tetap berada di dalam sumbu. Warna hasil kanvas adalah RGB, sedangkan input citra adalah BGR.
- Renderer memakai cache terbatas untuk sumbu, koordinat bin, dan geometri marker Otsu. Data histogram selalu dihitung ulang; kanvas keluaran adalah salinan yang terpisah agar frame sebelumnya tidak ikut berubah.
- Benchmark mencakup perhitungan dan rendering dua citra berbeda (Before/After), kanvas `420x150`, mode Grayscale/RGB, dan kedua tema. Delapan pasang frame dipakai bergantian. Setelah 50 warm-up, laporkan rata-rata dan persentil ke-95 dari 200 pengukuran pada preview `640x480`, `720x405`, dan `960x540`, serta jumlah thread OpenCV. Sampel diperbanyak untuk mengurangi pengaruh lonjakan penjadwalan sesaat; semua pengukuran disertakan tanpa membuang outlier atau memilih putaran tercepat. Target rata-rata pasangan tetap `< 5 ms`; hasil bergantung pada perangkat dan jumlah thread. Modul dan benchmark memakai konfigurasi thread aplikasi yang tersedia. Pengukuran ini bukan jaminan FPS aplikasi yang sudah terintegrasi.

## Success Criteria

1. Jumlah seluruh bin non-normalisasi pada `luma_bins` sama persis dengan `H * W` piksel frame yang dihitung.
2. Pada citra konstan bernilai `128`, tepat bin indeks `128` bernilai maksimum dan bin lainnya `0`.
3. Waktu total `compute_histogram` + `render_histogram_image` (untuk Before + After sekaligus) di bawah `5 ms` per frame pada resolusi preview standar.
4. Kurva dan teks pada gambar histogram hasil render terbaca jelas pada tema Light maupun Dark.

## Verifikasi Akhir T-2.2 (2026-12-01)

Lingkungan pengujian: Windows, Intel Core i5-1335U, Python 3.13.3, OpenCV 4.12.0, NumPy 2.2.6, pytest 9.2.0, OpenCV 12 thread. Histogram memakai maksimal tiga worker untuk channel warna dan thread pemanggil untuk luma. Interpreter `python` pada PATH menunjuk Python 3.12 tanpa pytest; pengujian memakai executable Python 3.13 secara eksplisit.

Perintah verifikasi penuh, memakai direktori temporer unik untuk menghindari konflik hak akses folder pytest lama:

```powershell
$testTempDirectory = Join-Path $env:TEMP ('miaw-citra-t22-' + [guid]::NewGuid().ToString('N'))
& "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe" -m pytest -v -s --tb=short -p no:cacheprovider --basetemp $testTempDirectory
```

Hasil setelah perubahan kode terakhir: **221 passed dalam 10,55 detik**. Modul histogram memiliki **66 test lolos**, terdiri dari 54 test fungsional dan 12 benchmark. Tambahan test mencakup ketepatan seluruh bin pada frame besar/non-contiguous, pemanggil bersamaan, pemakaian ulang buffer video, pemisahan array hasil, dan konfigurasi thread OpenCV yang tetap terjaga. Task T-2.2 selesai.

| Preview | Mode | Tema | Mean pasangan (ms) | P95 (ms) | Target mean < 5 ms |
|---|---|---|---:|---:|---|
| 640x480 | Grayscale | Light | 1.486 | 1.767 | Lolos |
| 640x480 | Grayscale | Dark | 1.542 | 2.588 | Lolos |
| 640x480 | RGB | Light | 1.753 | 2.309 | Lolos |
| 640x480 | RGB | Dark | 1.649 | 1.977 | Lolos |
| 720x405 | Grayscale | Light | 2.170 | 4.736 | Lolos |
| 720x405 | Grayscale | Dark | 1.552 | 1.801 | Lolos |
| 720x405 | RGB | Light | 1.824 | 2.273 | Lolos |
| 720x405 | RGB | Dark | 1.730 | 2.671 | Lolos |
| 960x540 | Grayscale | Light | 1.918 | 2.369 | Lolos |
| 960x540 | Grayscale | Dark | 2.151 | 3.151 | Lolos |
| 960x540 | RGB | Light | 2.152 | 2.666 | Lolos |
| 960x540 | RGB | Dark | 3.023 | 5.953 | Lolos |

Optimasi terakhir menghitung tiga channel warna secara bersamaan dengan luma, memakai ulang geometri sumbu/marker, menggambar seluruh segmen marker dalam satu pemanggilan OpenCV, dan memakai satu buffer koordinat kurva per render. Seluruh piksel tetap dihitung; cache hanya menyimpan geometri dan kanvas dasar. Benchmark memakai delapan pasangan frame bergantian, 50 warm-up, dan 200 pengukuran per kombinasi. Angka tabel adalah rata-rata dan P95 waktu pasangan di perangkat ini, bukan batas maksimum setiap frame.

Hasil render yang telah diinspeksi pada implementasi awal dibandingkan kembali dengan renderer teroptimasi: **54 kasus identik per piksel**, meliputi tema Light/Dark, Grayscale/RGB, Empty, marker tanpa nilai/0/128/255, serta ukuran 420x150, 160x100, dan 80x40. Verifikasi ini mencakup modul histogram; uji FPS dan interaksi aplikasi tetap menjadi bagian integrasi desktop-ui.
