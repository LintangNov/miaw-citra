# Implementation Plan: miaw-citra - V1

Dokumen ini merupakan artefak **Phase 2 (Plan)** dari alur Spec-Driven Development.

## 1. Strategi Implementasi untuk Tim 4 Orang

Proyek menggunakan pendekatan **Contract-First + Vertical Slicing**:
1. Kunci file kontrak (`src/engine/base.py`, `src/analytics/histogram.py`, `src/io/sources.py`, `src/ui/theme.py`) di `main` terlebih dahulu agar keempat anggota tim dapat langsung bekerja paralel di branch masing-masing.
2. Bangun integrasi bertahap lewat 4 milestone agar bug integrasi ditemukan sejak awal.

## 2. Urutan Implementasi dan Jalur Paralel

### Tahap 1: Fondasi & Kontrak (Sequential, Hari 1)
- Buat struktur folder `src/`, `tests/`, `requirements.txt`, dan `src/engine/base.py`.
- Tambahkan `tests/conftest.py` dengan fixture citra sintetis.
- **Checkpoint 1:** `pytest --collect-only` berjalan tanpa error import.

### Tahap 2: Pengembangan Modul Inti (Paralel 3-4 Track)
- **Track A (Anggota 1):** `src/engine/enhancement.py` (Metode 1-4) + `src/engine/pipeline.py` (`PipelineEngine` & `METHOD_REGISTRY`) + unit test.
- **Track B (Anggota 2):** `src/engine/restoration_seg.py` (Metode 5-8) + `src/analytics/histogram.py` + unit test.
- **Track C (Anggota 3):** `src/io/sources.py` (4 mode input + worker thread) + `src/io/exporter.py` + unit test.
- **Track D (Anggota 4):** `src/ui/theme.py`, kerangka layout `src/ui/app.py`, `control_rail.py`, `viewport.py`, `histogram_dock.py` (bisa memakai dummy/fixture processor sementara Track A/B belum merge).

### Tahap 3: Integrasi Vertical Slice (Sequential/Kolaboratif)
- **Checkpoint 2 (Photo + Single Method + Histogram):** Gabungkan Track A, B, C, D untuk Upload Foto + 8 metode + Histogram Before/After.
- **Checkpoint 3 (Pipeline Builder):** Aktifkan mode multi-metode (tambah, hapus, ubah urutan, toggle aktif/nonaktif, slider per langkah).
- **Checkpoint 4 (Video, Live Kamera, Live Video & Export):** Hubungkan `VideoSource` dan `CameraSource` dengan thread-safe frame polling dan fitur export foto/video.

### Tahap 4: Polish, Evaluasi Anti-Slop, dan Dokumentasi GitHub
- Verifikasi Dark Mode & Light Mode pada semua layar dan state (`Empty`, `Loading`, `Error`, `Live`).
- Uji klik semua kontrol interaktif dan shortcut keyboard.
- Lengkapi `README.md` di root repositori dengan panduan instalasi, penjelasan 8 metode, struktur proyek, dan tangkapan layar asli aplikasi.

## 3. Risiko Teknis dan Mitigasi

| Risiko | Dampak | Strategi Mitigasi |
|---|---|---|
| FPS turun drastis saat 4-5 metode digabung di Live Kamera/Video | Preview patah-patah, UI terasa lambat | 1) Preview diproses pada max sisi panjang `720px` (export tetap resolusi asli). 2) Gunakan `LUT` pada Gamma dan Negatif, `cv2.calcHist` + OpenCV drawing pada Histogram (tanpa Matplotlib per frame). |
| Tkinter error karena akses widget dari background thread | Aplikasi crash acak saat buka kamera/video | Background thread hanya menaruh frame terbaru ke buffer terkunci (`threading.Lock`); hanya main thread Tkinter (`after()`) yang membaca buffer dan memperbarui widget UI. |
| Path file Windows dengan spasi / karakter khusus gagal dibuka `cv2.imread` | Foto tidak bisa dibuka di folder kuliah | Wajib gunakan `np.fromfile` + `cv2.imdecode` untuk baca foto dan `cv2.imencode` + tulis biner untuk export foto. |
| Konflik merge pada `METHOD_REGISTRY` atau UI | Pekerjaan antar anggota tertunda | Pisahkan Metode 1-4 (`enhancement.py`) dan Metode 5-8 (`restoration_seg.py`) di file berbeda; `pipeline.py` hanya mengimpor daftar kelas dari kedua file. |
| Ketidaksesuaian tema Light/Dark pada widget CustomTkinter | Teks tidak terbaca atau kontras gagal WCAG AA | Sentralisasi seluruh warna di `src/ui/theme.py` sesuai token terverifikasi di `docs/DESIGN.md`; uji visual di kedua mode setiap kali menambah widget baru. |
