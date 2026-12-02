# Task Breakdown: miaw-citra - V1

Dokumen ini merupakan artefak **Phase 3 (Tasks)** dari alur Spec-Driven Development. Setiap task dirancang agar bisa dikerjakan fokus dalam satu sesi oleh anggota tim dan diverifikasi secara objektif.

---

## Batch 0: Setup Fondasi Repositori (Bersama / Lead)

- [x] **T-0.1: Buat `requirements.txt` dan struktur paket `src/` & `tests/`**
  - Acceptance: File `requirements.txt` berisi `customtkinter`, `opencv-python`, `numpy`, `pillow`, `pytest`; seluruh folder `src/{engine,analytics,io,ui}` dan `tests/` memiliki `__init__.py` serta `tests/conftest.py`.
  - Verify: `pip install -r requirements.txt` berhasil dan `python -c "import customtkinter, cv2, numpy, PIL; print('OK')"` mencetak `OK`.
  - Files: `requirements.txt`, `src/__init__.py`, `src/engine/__init__.py`, `src/analytics/__init__.py`, `src/io/__init__.py`, `src/ui/__init__.py`, `tests/conftest.py`.

- [x] **T-0.2: Definisikan kontrak `BaseProcessor`, `ParamSpec`, dan `PipelineStep`**
  - Acceptance: Kontrak data dan helper validasi `ensure_uint8_bgr` tersedia sesuai `docs/spec/SPEC-image-engine.md`.
  - Verify: `python -c "from src.engine.base import BaseProcessor, ParamSpec, PipelineStep, ensure_uint8_bgr"` keluar dengan kode 0.
  - Files: `src/engine/base.py`.

---

## Batch 1A: Anggota 1 (`image-engine` Bagian 1 + `PipelineEngine`)

- [x] **T-1.1: Implementasi 4 metode Image Enhancement**
  - Acceptance: `brightness_contrast` (linear + contrast stretch), `negative`, `gamma` (berbasis LUT), dan `hist_equalization` (standard YCrCb + CLAHE) memenuhi kontrak `BaseProcessor`.
  - Verify: `pytest tests/test_enhancement.py -v` lolos seluruh kasus.
  - Files: `src/engine/enhancement.py`, `tests/test_enhancement.py`.

- [x] **T-1.2: Implementasi `PipelineEngine` dan `METHOD_REGISTRY`**
  - Acceptance: Mendukung `add_step`, `remove_step`, `move_step` (naik/turun), `set_step_enabled`, `update_step_param`, dan `run()` secara berurutan; pipeline kosong mengembalikan frame asli tanpa error.
  - Verify: `pytest tests/test_image_engine.py -k "pipeline"` lolos, termasuk uji urutan `equalization -> gamma -> negative` vs urutan terbalik menghasilkan output berbeda.
  - Files: `src/engine/pipeline.py`, `tests/test_image_engine.py`.

---

## Batch 1B: Anggota 2 (`image-engine` Bagian 2 + `histogram`)

- [x] **T-2.1: Implementasi 4 metode Restoration, Convolution, & Segmentation**
  - Acceptance: `noise_filter` (simulasi noise opsional + Median/Gaussian/Mean), `sharpening` (Unsharp Mask + Laplacian), `edge_detection` (Canny/Sobel/Prewitt), dan `thresholding` (Otsu/Manual/Adaptive + metadata `otsu_threshold`) memenuhi kontrak `BaseProcessor`.
  - Verify: `pytest tests/test_restoration_seg.py -v` lolos seluruh kasus.
  - Files: `src/engine/restoration_seg.py`, `tests/test_restoration_seg.py`.
  - Hasil 2026-12-01: 120 test metode, validasi, dan integrasi pipeline lolos pada Python 3.13.3.

- [x] **T-2.2: Implementasi perhitungan & render cepat modul `histogram`**
  - Acceptance: Menghitung histogram Grayscale & RGB (`cv2.calcHist`), statistik nyata (`mean`, `std`, `min`, `max`), merender kanvas `np.ndarray` untuk tema Light & Dark memakai `HISTOGRAM_PALETTE` (sesuai `docs/DESIGN.md`), menggambar garis vertikal marker `otsu_threshold`, serta menyediakan `render_empty_histogram`.
  - Verify: `pytest tests/test_histogram.py -v` lolos semua test (akurasi jumlah piksel, citra konstan, benchmark `< 5 ms` per pasang Before/After).
  - Files: `src/analytics/histogram.py`, `tests/test_histogram.py`.
  - Hasil akhir 2026-12-01: 66 test histogram (54 fungsional dan 12 benchmark) lolos; rata-rata pasangan Before/After 1,486 sampai 3,023 ms pada perangkat uji, memenuhi target < 5 ms. Seluruh proyek: 221 test lolos. Sebanyak 54 perbandingan render identik per piksel dengan versi sebelumnya. Rincian pengukuran dan perintah verifikasi tersedia di `docs/spec/SPEC-histogram.md`.

---

## Batch 1C: Anggota 3 (`media-io`)

- [x] **T-3.1: Implementasi pembacaan 4 sumber input (`PhotoSource`, `VideoSource`, `CameraSource`)**
  - Acceptance: Mendukung Foto (`np.fromfile` + `imdecode`), Video Upload (Play/Pause/Seek/Loop), Live Kamera (`CAP_DSHOW` + Freeze/Resume + release aman), dan Rekam Kamera Otomatis (`source_type="live_camera_record"`) dengan pembacaan frame thread-safe dan batas `max_preview_edge`.
  - Verify: `pytest tests/test_media_io.py -k "source"` lolos, termasuk uji path berspasi dan uji `MediaError` saat file/kamera tidak valid.
  - Files: `src/io/sources.py`, `tests/test_media_io.py`.

- [x] **T-3.2: Implementasi `exporter.py` (Simpan Foto, Export Video, dan Auto Record)**
  - Acceptance: Simpan foto (`.png`/`.jpg`), render video penuh dengan progress callback serta pembatalan `threading.Event`, dan perekaman kamera otomatis `LiveVideoRecorder` ke `Videos/miaw-citra` dengan kompensasi waktu nyata.
  - Verify: `pytest tests/test_media_io.py -k "export"` lolos dan menghasilkan file yang bisa dibaca kembali oleh OpenCV.
  - Files: `src/io/exporter.py`, `tests/test_media_io.py`.

---

## Batch 2: Anggota 4 (`desktop-ui` CustomTkinter & Integrasi)

- [ ] **T-4.1: Implementasi `src/ui/theme.py` sesuai `docs/DESIGN.md`**
  - Acceptance: Seluruh token light mode dari `docs/DESIGN.md`, warna semantic, warna channel histogram (impor dari `HISTOGRAM_PALETTE` di `src/analytics/histogram.py`), font `Segoe UI` / `Consolas`, dan helper `apply_theme` tersedia.
  - Verify: Token lolos pemeriksaan kontras di `docs/DESIGN.md` dan aplikasi berjalan tanpa error atribut.
  - Files: `src/ui/theme.py`.

- [ ] **T-4.2: Implementasi `viewport.py` dan `histogram_dock.py`**
  - Acceptance: Tampilan Before/After berdampingan dengan rasio aspek terjaga, bar transport video (Play/Pause/Seek/Loop), banner Empty/Loading/Error informatif, serta dock Histogram Before/After dengan toggle Grayscale/RGB dan metrik nyata (`Mean`, `Std`, `Otsu T`, `FPS`).
  - Verify: Jalankan `python -m src.main`, cek state Empty saat startup, pastikan kanvas histogram dan teks terbaca jelas.
  - Files: `src/ui/viewport.py`, `src/ui/histogram_dock.py`.

- [ ] **T-4.3: Implementasi `control_rail.py` (Single Mode + Pipeline Builder UI)**
  - Acceptance: Toggle Single Method <-> Pipeline Builder berfungsi penuh; slider/checkbox/dropdown tergenerasi dinamis dari `ParamSpec`; Pipeline Builder mendukung tambah langkah, hapus, naik/turun urutan, aktif/nonaktif, dan edit parameter tiap langkah.
  - Verify: Uji manual tambah 3 langkah (`hist_equalization -> gamma -> negative`), geser slider, tukar urutan langkah, dan pastikan hasil After + Histogram After berubah langsung.
  - Files: `src/ui/control_rail.py`.

- [ ] **T-4.4: Integrasi penuh di `src/ui/app.py`, `src/main.py`, dan shortcut keyboard**
  - Acceptance: Keempat mode input (`Foto`, `Video`, `Kamera`, `Rekam Kamera`) terhubung penuh ke UI loop non-blocking (`after`), sidebar kiri/kanan resizable via sash drag, `Inspector` update parsial tanpa rebuild total, shortcut `Space`, `Ctrl+O`, `Ctrl+S`, `Ctrl+R`, `Esc` berfungsi, serta recorder/kamera/thread bersih saat ditutup.
  - Verify: Click-through seluruh tombol pada Foto, Video Upload, Live Kamera, Rekam Kamera (Auto Record), dan Export tanpa error di terminal.
  - Files: `src/ui/app.py`, `src/main.py`.

---

## Batch 3: Finalisasi & Dokumentasi GitHub (Seluruh Tim)

- [ ] **T-5.1: Audit Anti-Slop (Delivery Gate) & Performa Live**
  - Acceptance: Seluruh checklist di `docs/DESIGN.md` bagian 8 terpenuhi; semua unit test `pytest -v` lolos.
  - Verify: Jalankan `pytest -v` dan catat hasil uji klik semua kontrol UI.
  - Files: `src/ui/*.py`.

- [ ] **T-5.2: Lengkapi `README.md` untuk GitHub**
  - Acceptance: `README.md` memuat ringkasan fitur, penjelasan 8 metode + rumus singkat, cara pakai Pipeline Builder, panduan instalasi & run, struktur proyek, dan pembagian tim, sesuai kode aktual.
  - Verify: Tinjau ulang seluruh perintah di `README.md` pada terminal bersih.
  - Files: `README.md`.
