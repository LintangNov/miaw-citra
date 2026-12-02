# Capability Map: miaw-citra

Dokumen ini merupakan artefak **Phase 0 (Scope Check)** dari alur Spec-Driven Development. Peta ini membagi aplikasi desktop `miaw-citra` menjadi modul-modul independen dengan arah dependensi satu arah agar tim beranggotakan 4 orang dapat bekerja secara paralel.

## 1. Daftar Modul dan Arah Dependensi

| Module ID | Responsibility | Depends On | Owner (Saran Tim 4 Orang) |
|---|---|---|---|
| `image-engine` | Kontrak `BaseProcessor`, implementasi 8 metode pengolahan citra, dan `PipelineEngine` untuk menggabungkan serta mengatur urutan beberapa metode sekaligus | (tidak ada modul internal) | Anggota 1 (Pipeline + 4 Enhancement) & Anggota 2 (4 Restoration/Segmentation) |
| `histogram` | Perhitungan histogram Grayscale & RGB (`cv2.calcHist`), statistik intensitas (min, max, mean, std, ambang Otsu $T$), dan render kanvas/gambar grafik untuk Before & After | (tidak ada modul internal) | Anggota 2 |
| `media-io` | Pembacaan 4 sumber input (Upload Foto, Upload Video dengan kontrol Play/Pause/Seek/Loop, Live Kamera, dan Rekam Kamera otomatis ke MP4), worker thread frame delivery, dan export foto/video hasil | (tidak ada modul internal) | Anggota 3 |
| `desktop-ui` | Antarmuka desktop CustomTkinter (light mode, panel kontrol Single & Pipeline Builder, viewport Before/After, panel Histogram wajib, keyboard shortcut, dan error/empty/loading states) | `image-engine`, `histogram`, `media-io` | Anggota 4 (+ integrasi seluruh tim) |

## 2. Diagram Ketergantungan dan Urutan Build

```text
  image-engine       histogram         media-io
       \                 |                /
        \                |               /
         v               v              v
                    desktop-ui
```

**Build Order:**
1. **Batch 1 (Paralel, tanpa ketergantungan UI):** `image-engine`, `histogram`, `media-io` (setelah `SPEC-core.md` dan kontrak antarmuka masing-masing modul disepakati).
2. **Batch 2 (Integrasi):** `desktop-ui` menghubungkan ketiga modul inti sesuai `docs/DESIGN.md`.

## 3. Aturan Batas Modul (Boundaries)

- **Satu Arah:** Panah dependensi hanya mengarah ke `desktop-ui`. Modul `image-engine`, `histogram`, dan `media-io` dilarang saling mengimpor atau mengimpor `customtkinter`.
- **Pertukaran Data Standar:** Semua frame citra yang berpindah antar modul menggunakan `numpy.ndarray` dengan format warna `BGR` (`dtype=uint8`, 3 channel `(H, W, 3)` atau grayscale 2D `(H, W)` yang dinormalisasi sesuai kontrak tiap modul).
- **Indeks Spesifikasi:**
  - Arsitektur & aturan global: `docs/spec/SPEC-core.md`
  - Kontrak `image-engine`: `docs/spec/SPEC-image-engine.md`
  - Kontrak `histogram`: `docs/spec/SPEC-histogram.md`
  - Kontrak `media-io`: `docs/spec/SPEC-media-io.md`
  - Kontrak `desktop-ui`: `docs/spec/SPEC-desktop-ui.md`
