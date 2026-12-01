# Daftar Prompt AI Agent untuk Tim (`miaw-citra`)

Dokumen ini berisi template prompt siap pakai untuk 4 anggota tim agar output AI agent konsisten dengan spesifikasi proyek di `docs/spec/` dan aturan desain di `docs/DESIGN.md`.

## Cara Pakai

1. Pastikan agent sudah diarahkan untuk membaca `AGENTS.md` (atau `GEMINI.md` / `CLAUDE.md`).
2. Pilih prompt sesuai peran dan fase pengerjaan, lalu ganti teks di dalam kurung siku `[...]`.
3. Selalu minta agent menjalankan verifikasi (`pytest` atau `python -m src.main`) setelah selesai mengedit.

---

## 1. Prompt Pembagian Kerja per Anggota Tim

### Anggota 1: Core Pipeline Engine + 4 Metode Enhancement
```text
Baca AGENTS.md, docs/spec/SPEC-core.md, dan docs/spec/SPEC-image-engine.md.
Kerjakan task [T-1.1 / T-1.2 / dst] dari docs/tasks/todo.md di folder src/engine/.
Pastikan:
1. Setiap metode mengimplementasikan kontrak BaseProcessor (id, name, category, params_schema, apply).
2. PipelineEngine mendukung penjumlahan langkah berurutan, toggle aktif/nonaktif, ubah urutan, dan parameter terpisah per langkah.
3. Tidak ada import customtkinter di dalam src/engine/.
4. Buat unit test lengkap di tests/test_enhancement.py (metode 1-4) dan tests/test_image_engine.py (pipeline) lalu jalankan `pytest -v` dan laporkan hasilnya.
```

### Anggota 2: 4 Metode Lanjutan + Modul Histogram
```text
Baca AGENTS.md, docs/spec/SPEC-core.md, docs/spec/SPEC-image-engine.md, dan docs/spec/SPEC-histogram.md.
Kerjakan task [T-2.1 / T-2.2 / dst] dari docs/tasks/todo.md di src/engine/ dan src/analytics/.
Pastikan:
1. Metode Spatial Noise Filtering, Image Sharpening, Edge Detection, dan Thresholding (Manual + Otsu) sesuai kontrak BaseProcessor.
2. Modul histogram menghitung distribusi 0..255 untuk Grayscale dan RGB menggunakan cv2.calcHist, mengembalikan statistik nyata (mean, std, otsu_threshold), dan merender gambar grafik dengan warna dari HISTOGRAM_PALETTE (light mode, sesuai docs/DESIGN.md).
3. Tulis unit test metode 5-8 di tests/test_restoration_seg.py dan histogram di tests/test_histogram.py, lalu jalankan `pytest -v` untuk memverifikasi akurasi perhitungan dan kecepatan render.
```

### Anggota 3: Media I/O (4 Input Mode) dan Export
```text
Baca AGENTS.md, docs/spec/SPEC-core.md, dan docs/spec/SPEC-media-io.md.
Kerjakan task [T-3.1 / T-3.2 / dst] dari docs/tasks/todo.md di src/io/.
Pastikan:
1. Mendukung 4 sumber input: Upload Foto, Upload Video, Live Kamera, dan Live Video (pemutaran video lokal dengan Play/Pause/Seek/Loop sambil parameter diubah langsung).
2. Pembacaan frame video/kamera tidak memblokir main thread dan aman saat stop/switch input (resource cv2.VideoCapture selalu di-release).
3. Sediakan error handling yang jelas (kamera tidak ditemukan, file korup/tidak didukung, gagal simpan).
4. Tambahkan unit/integration test di tests/test_media_io.py dan jalankan `pytest -v`.
```

### Anggota 4: Desktop UI (CustomTkinter) dan Integrasi
```text
Baca AGENTS.md, docs/DESIGN.md, dan docs/spec/SPEC-desktop-ui.md.
Terapkan aturan antislop DURING selama menulis kode UI di src/ui/.
Kerjakan task [T-4.1 / T-4.2 / dst] dari docs/tasks/todo.md.
Pastikan:
1. Semua warna diambil dari token light mode di src/ui/theme.py (sesuai docs/DESIGN.md), tanpa hex langsung di file UI lain.
2. Tersedia mode Single Method dan mode Pipeline Builder (tambah langkah, hapus, naik/turun urutan, aktif/nonaktif, slider parameter per langkah).
3. Histogram Before & After selalu tampil di bagian bawah untuk semua fitur dan input.
4. State Empty, Loading, Error, dan Live Active diimplementasikan tanpa kontrol mati dan bisa dioperasikan lewat keyboard.
5. Jalankan `python -m src.main` dan laporkan hasil uji klik seluruh tombol utama.
```

---

## 2. Prompt Lintas Fase (Review, Bugfix, dan Finalisasi)

### A. Review Kode / PR Sebelum Merge ke `main`
```text
Tinjau perubahan pada branch ini terhadap docs/spec/SPEC-core.md dan docs/spec/SPEC-[nama-modul].md.
Cek hal berikut:
1. Apakah ada pelanggaran batas dependensi antar modul?
2. Apakah semua edge case (gambar grayscale vs RGB, frame kosong, pipeline kosong, kamera gagal dibuka) sudah ditangani?
3. Apakah unit test sudah mencakup kasus normal dan kasus error?
4. Jika menyentuh UI, apakah semua aturan di docs/DESIGN.md terpenuhi?
Tuliskan temuan secara spesifik per file dan baris.
```

### B. Audit Anti-Slop pada UI (`src/ui/`)
```text
Audit kode UI di src/ui/ menggunakan docs/DESIGN.md dan aturan antislop.
Periksa:
1. Apakah ada warna di luar token docs/DESIGN.md atau teks dengan kontras di bawah WCAG AA pada light mode?
2. Apakah ada tombol atau control yang tidak melakukan apa-apa?
3. Apakah state Empty, Loading, dan Error menampilkan penyebab dan aksi lanjutan yang jelas?
4. Apakah ada emoji dekoratif, karakter em dash, atau teks placeholder palsu?
Berikan daftar temuan bernomor beserta perbaikannya.
```

### C. Perbaikan Bug Performa Live Kamera / Live Video
```text
Saat menjalankan pipeline dengan [jumlah] metode pada Live Kamera / Live Video, FPS turun.
Analisis jalur eksekusi frame di src/io/, src/engine/, dan src/analytics/histogram.py.
Optimalkan tanpa mengubah hasil matematis metode (misalnya mengurangi salinan array berlebih, memakai uint8/LUT jika memungkinkan, atau mengatur skala preview sambil menjaga resolusi penuh saat export).
Verifikasi sebelum dan sesudah dengan benchmark sederhana serta jalankan `pytest -v`.
```

### D. Pembuatan / Update `README.md` GitHub Sebelum Pengumpulan
```text
Baca seluruh kode final di src/, docs/spec/SPEC-image-engine.md, dan docs/DESIGN.md.
Perbarui README.md agar siap dikumpulkan di GitHub dengan bagian:
1. Deskripsi singkat aplikasi miaw-citra dan fitur utama (4 input, 8 metode, Pipeline Builder, Histogram Before/After real-time, tampilan desktop light mode).
2. Daftar 8 metode pengolahan citra beserta rumus atau mekanisme singkatnya.
3. Panduan instalasi dan cara menjalankan aplikasi (`pip install -r requirements.txt`, `python -m src.main`, `pytest -v`).
4. Struktur folder proyek dan pembagian peran tim.
Pastikan semua perintah, nama file, dan fitur yang ditulis sesuai 100% dengan kode yang ada di repositori (tanpa klaim atau screenshot fiktif).
```
