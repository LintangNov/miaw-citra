# Spec: miaw-citra Core Architecture - V1

## Objective

Membangun aplikasi desktop pengolahan citra digital (`miaw-citra`) untuk proyek akhir mata kuliah Pengolahan Citra. Aplikasi ini memungkinkan pengguna memproses **foto, video upload (termasuk ubah parameter secara langsung saat diputar), live kamera, dan rekam kamera otomatis (Live Cam + Auto Record ke MP4)** menggunakan **8 metode pengolahan citra** baik secara tunggal maupun digabungkan berurutan melalui **Pipeline Builder**, serta menampilkan **histogram Before & After secara real-time di setiap fitur**.

### Target Pengguna
- Mahasiswa/tim pengembang saat mendemokan konsep dan perbandingan visual serta distribusi piksel dari 8 metode pengolahan citra.
- Dosen atau peninjau yang menguji fitur pada gambar statis, video lokal, maupun kamera langsung.

## Tech Stack

Berdasarkan pengecekan environment perangkat pengembangan:
- **Bahasa & Runtime:** Python `3.13.1` (`tkinter` bawaan tersedia)
- **GUI Desktop:** `customtkinter` (tambahan ringan di atas `tkinter`, V1 memakai light mode saja)
- **Pengolahan Citra & Video:** `opencv-python` (`4.14.0.94`), `numpy` (`2.4.2`)
- **Konversi Tampilan Frame:** `pillow` (`12.1.1`, `PIL.Image` & `PIL.ImageTk` / `CTkImage`)
- **Testing (Dev):** `pytest`
- *(Catatan: `matplotlib 3.10.8` dan `scipy 1.17.1` sudah terpasang di perangkat, namun render histogram real-time wajib memakai OpenCV/NumPy agar FPS video/kamera tetap tinggi tanpa overhead Matplotlib per frame.)*

## Commands

```powershell
# 1. Buat atau aktifkan virtual environment (opsional, disarankan)
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Pasang dependensi proyek
pip install -r requirements.txt

# 3. Jalankan aplikasi desktop
python -m src.main

# 4. Jalankan seluruh unit test
pytest -v

# 5. Jalankan test per modul
pytest tests/test_image_engine.py -v      # PipelineEngine & registry
pytest tests/test_enhancement.py -v       # Metode 1-4
pytest tests/test_restoration_seg.py -v   # Metode 5-8
pytest tests/test_histogram.py -v
pytest tests/test_media_io.py -v
```

## Project Structure

```text
proyek/
├── AGENTS.md                   # Aturan universal AI coding agent
├── GEMINI.md                   # Pointer khusus Gemini/Antigravity
├── CLAUDE.md                   # Pointer khusus Claude Code
├── README.md                   # Dokumentasi utama repositori GitHub
├── requirements.txt            # Daftar paket Python yang dibutuhkan
├── docs/
│   ├── DESIGN.md               # Spesifikasi visual, palet black-pearl, dan aturan antislop
│   ├── AI-PROMPTS.md           # Daftar prompt siap pakai untuk tim 4 orang
│   ├── spec/
│   │   ├── capability-map.md   # Phase 0: Peta modul dan pembagian 4 orang
│   │   ├── SPEC-core.md        # Master spec (file ini)
│   │   ├── SPEC-image-engine.md
│   │   ├── SPEC-histogram.md
│   │   ├── SPEC-media-io.md
│   │   └── SPEC-desktop-ui.md
│   └── tasks/
│       ├── plan.md             # Phase 2: Rencana implementasi dan mitigasi risiko
│       └── todo.md             # Phase 3: Task list per modul & anggota tim
├── src/
│   ├── main.py                 # Entry point aplikasi
│   ├── engine/                 # Modul image-engine (8 metode + PipelineEngine)
│   │   ├── __init__.py
│   │   ├── base.py             # Kontrak BaseProcessor, ParamSpec, PipelineStep
│   │   ├── enhancement.py      # Metode 1-4
│   │   ├── restoration_seg.py  # Metode 5-8
│   │   └── pipeline.py         # PipelineEngine & Registry metode
│   ├── analytics/              # Modul histogram
│   │   ├── __init__.py
│   │   └── histogram.py        # Perhitungan hist, stats, Otsu marker, render gambar
│   ├── io/                     # Modul media-io
│   │   ├── __init__.py
│   │   ├── sources.py          # PhotoSource, VideoSource, CameraSource
│   │   └── exporter.py         # Simpan foto & render video terproses
│   └── ui/                     # Modul desktop-ui (CustomTkinter)
│       ├── __init__.py
│       ├── theme.py            # Token warna dari docs/DESIGN.md
│       ├── icons.py            # Ikon Segoe Fluent Icons (tanpa unduhan)
│       ├── widgets.py          # SegmentedPill beranimasi, animate(), baris parameter
│       ├── filedrop.py         # Drag-and-drop file Windows via ctypes
│       ├── app.py              # Window utama & integrasi controller
│       ├── control_rail.py     # Kartu metode & Inspector (Satu metode / Layer)
│       ├── viewport.py         # Top bar, kanvas Asli/Hasil, transport, status bar
│       └── histogram_dock.py   # Panel histogram Before/After & statistik
└── tests/
    ├── conftest.py             # Fixture citra sintetis BGR/Grayscale
    ├── test_image_engine.py    # PipelineEngine & METHOD_REGISTRY (Anggota 1)
    ├── test_enhancement.py     # Metode 1-4 (Anggota 1)
    ├── test_restoration_seg.py # Metode 5-8 (Anggota 2)
    ├── test_histogram.py
    └── test_media_io.py
```

## Code Style

Gunakan Python 3.13 dengan *type hints* eksplisit, docstring ringkas pada setiap kelas dan fungsi publik, serta penamaan `snake_case` untuk fungsi/variabel dan `PascalCase` untuk kelas.

```python
from dataclasses import dataclass
import numpy as np


@dataclass(frozen=True)
class ProcessResult:
    """Output terstandar dari satu metode atau pipeline pengolahan citra."""

    frame: np.ndarray
    metadata: dict[str, float | int | str]


def ensure_uint8_bgr(frame: np.ndarray) -> np.ndarray:
    """Pastikan frame bertipe uint8 3-channel BGR sebelum diproses."""
    if frame is None or frame.size == 0:
        raise ValueError("Frame input kosong.")
    if frame.ndim == 2:
        import cv2
        return cv2.cvtColor(frame.astype(np.uint8, copy=False), cv2.COLOR_GRAY2BGR)
    if frame.ndim == 3 and frame.shape[2] == 3:
        return np.clip(frame, 0, 255).astype(np.uint8, copy=False)
    raise ValueError(f"Bentuk frame tidak didukung: {frame.shape}")
```

## Testing Strategy

- **Framework:** `pytest`
- **Cakupan Wajib:**
  - `tests/test_enhancement.py` (Anggota 1) dan `tests/test_restoration_seg.py` (Anggota 2): Uji masing-masing 4 metode (rentang output `0..255`, shape sama, `dtype=uint8`) dan parameter batas (*edge cases*). Dipisah per pemilik agar tidak terjadi konflik merge pada file test yang sama.
  - `tests/test_image_engine.py`: Uji `PipelineEngine` dan `METHOD_REGISTRY` (urutan eksekusi berbeda menghasilkan output sesuai urutan, langkah nonaktif dilewati, pipeline kosong mengembalikan frame asli).
  - `tests/test_histogram.py`: Uji `cv2.calcHist` untuk Grayscale (total frekuensi == `H * W`) dan RGB, akurasi `mean` / `std`, kembalian nilai `otsu_threshold`, dan dimensi kanvas render.
  - `tests/test_media_io.py`: Uji baca/tulis foto sementara, baca video sintetis (menggunakan `cv2.VideoWriter` di `tmp_path`), kontrol seek/pause, serta penanganan error saat file atau indeks kamera tidak valid.
- **Verifikasi UI:** Karena `tkinter`/`customtkinter` bergantung pada window manager, verifikasi UI dilakukan melalui uji klik manual (*click-through*) untuk semua 4 input dan kedua mode (Single dan Pipeline).

## Boundaries

- **Always:**
  - Validasi input frame (`None`, kosong, tipe non-uint8) sebelum operasi OpenCV/NumPy.
  - Jalankan `pytest -v` sebelum melakukan merge ke branch `main`.
  - Gunakan token warna light mode dari `docs/DESIGN.md` (lewat `src/ui/theme.py`) di semua komponen UI.
  - Lepaskan resource `cv2.VideoCapture` dan `cv2.VideoWriter` saat ganti sumber input atau menutup aplikasi.
- **Ask first:**
  - Menambah dependensi baru ke `requirements.txt` di luar `customtkinter`, `opencv-python`, `numpy`, `pillow`, dan `pytest`.
  - Mengubah kontrak struktur data antar modul (`BaseProcessor`, `PipelineStep`, `HistogramData`, `MediaInfo`, kelas sumber di `src/io/sources.py`).
  - Mengubah atau menambah metode di luar 8 metode yang sudah disepakati.
- **Never:**
  - Mengimpor `customtkinter` atau `tkinter` di dalam `src/engine/`, `src/analytics/`, atau `src/io/`.
  - Menggunakan `matplotlib.pyplot` untuk menggambar ulang histogram di dalam loop frame video/kamera real-time.
  - Menaruh tombol/kontrol tanpa aksi nyata atau klaim metrik/test yang belum dijalankan.
  - Menulis karakter em dash (`U+2014`) atau emoji dekoratif di teks antarmuka aplikasi.

## Success Criteria

1. Aplikasi desktop berjalan di Windows melalui `python -m src.main` tanpa error di konsol.
2. Keempat sumber input (Upload Foto, Upload Video dengan slider parameter langsung, Live Kamera, Rekam Kamera otomatis) berfungsi penuh dan stabil saat berganti input.
3. Seluruh 8 metode menghasilkan output visual yang benar dan dapat digabungkan serta diatur urutannya di Pipeline Builder.
4. Histogram Before & After tampil di semua fitur (Single dan Pipeline) serta update secara real-time saat video atau kamera berjalan.
5. Seluruh panel memakai token light mode dan lolos kontras WCAG AA sesuai `docs/DESIGN.md`.
6. Seluruh unit test di `tests/` lolos (`pytest -v`), dan repositori GitHub memiliki `README.md` yang lengkap.

## Out of Scope (Deferred to V2)

- **Streaming jaringan RTSP/HTTP IP Camera:** Fokus V1 memakai input lokal dan kamera perangkat (`Kamera` serta `Rekam Kamera` otomatis ke MP4); dukungan URL stream ditunda ke V2.
- **Audio Video:** OpenCV hanya memproses frame citra tanpa stream audio; pemutaran dan muxing audio ditunda ke V2.
- **Simpan/Muat Preset Pipeline ke file JSON:** Fitur ekspor-impor konfigurasi pipeline ditunda ke V2 agar V1 fokus pada builder interaktif di memori.
- **Penambahan Metode Ranah Frekuensi (FFT) / K-Means / Steganografi:** Ditunda ke V2 agar 8 metode V1 berjalan ringan pada 25+ FPS di live kamera.

## Architectural Decisions (Resolved Open Questions)

1. **Proxy Preview + Full-Resolution Export (Best Practice):**
   - **Live Kamera, Upload Video, dan Rekam Kamera:** Frame yang dikirim ke `image-engine` dan `histogram` saat pemutaran real-time dibatasi pada sisi terpanjang maksimal `720px` (downscale dengan `cv2.INTER_AREA` sambil mempertahankan rasio aspek). Pada split viewport Before/After, lebar tiap panel berkisar `450px` sampai `550px`, sehingga `720px` tetap tajam di layar sekaligus menurunkan beban piksel video 1080p/4K agar pipeline multi-metode berjalan lancar (`>= 25 FPS`). Perekaman otomatis `Rekam Kamera` merekam frame terproses pada skala preview dengan kompensasi waktu nyata agar durasi `.mp4` tetap 1:1.
   - **Upload Foto:** Frame preview dibatasi pada sisi terpanjang maksimal `960px` agar penggeseran slider tetap responsif untuk foto beresolusi tinggi (misal kamera HP 12MP+), sedangkan `PhotoSource` tetap menyimpan frame asli di memori.
   - **Export (Simpan Foto & Export Video):** Selalu memproses frame asli beresolusi penuh (`original_full_bgr` untuk foto dan pembacaan ulang `cv2.VideoCapture` sumber untuk video) sehingga kualitas output tersimpan tidak berkurang.

## Open Questions

- Tidak ada open question tersisa untuk V1. Seluruh keputusan arsitektur V1 sudah terkunci.
