# Spec: Desktop UI (CustomTkinter Workbench) - V1

Module ID: `desktop-ui`
Lokasi Kode: `src/ui/`
Referensi Desain Wajib: `docs/DESIGN.md`

## Objective

Menyediakan antarmuka desktop responsif berbasis `CustomTkinter` yang menyatukan 4 sumber input, 8 metode pengolahan citra (mode tunggal dan mode Pipeline Builder), tampilan Before/After, toggle Dark/Light mode, serta panel Histogram Before & After yang selalu aktif.

## Architecture & Components

1. **`src/ui/theme.py`:**
   - Menyimpan seluruh konstanta warna dalam bentuk tuple `(light_hex, dark_hex)` sesuai tabel di `docs/DESIGN.md`.
   - Warna channel histogram (`hist.*`) dan `accent.signal` untuk kanvas histogram diambil dari `HISTOGRAM_PALETTE` di `src/analytics/histogram.py`, bukan ditulis ulang.
   - Menyediakan helper `apply_theme(mode: "dark" | "light")` yang memanggil `ctk.set_appearance_mode(...)` serta memberi tahu widget kanvas histogram/viewport untuk render ulang sesuai tema aktif.

2. **`src/ui/app.py` (Main Window & Controller Loop):**
   - Ukuran awal window: `1280x800` (minimum `1024x680`) agar viewport Before/After dan Histogram Dock selalu muat proporsional tanpa bertumpuk.
   - Menjalankan loop polling UI ringan (`self.after(16, ...)` / ~60Hz check) untuk menarik frame terbaru dari `media-io`, menjalankannya ke `image-engine`, menghitung/merender `histogram`, lalu memperbarui label gambar.
   - Menghindari penumpukan antrean frame dengan memproses hanya frame terbaru yang tersedia.

3. **`src/ui/control_rail.py` (Panel Kiri, 310px):**
   - **Pemilih Mode Operasi:** Segmented button `Metode Tunggal` | `Pipeline Builder`.
   - **Mode Metode Tunggal:** Dropdown pilihan 8 metode + daftar slider/checkbox/pilihan dinamis yang otomatis dibuat dari `BaseProcessor.params_schema` + tombol `Reset Parameter`.
   - **Mode Pipeline Builder:**
     - Dropdown pilih metode + tombol `Tambah Langkah`.
     - Daftar kartu langkah berurutan (`CTkScrollableFrame`), masing-masing menampilkan: nomor urut (`1.`, `2.`, ...), nama metode, checkbox aktif/nonaktif, tombol `Naik`, tombol `Turun`, tombol `Hapus`, dan kontrol parameter milik langkah tersebut.
     - Tombol `Kosongkan Pipeline`.

4. **`src/ui/viewport.py` (Area Tengah):**
   - Header sumber input & aksi: tombol pilih input (`Unggah Foto`, `Unggah Video`, `Live Kamera`, `Live Video`), indikator status teks (`EMPTY`, `LOADING`, `LIVE`, `PLAYING`, `PAUSED`, `ERROR`), tombol toggle tema (`Mode Terang` / `Mode Gelap`), dan tombol `Simpan Hasil`.
   - Dua panel berdampingan dengan rasio aspek gambar terjaga: **Citra Asli (Before)** dan **Hasil Olahan (After)**.
   - Bar kontrol transport video (tampil aktif saat mode `Upload Video`, `Live Video`, atau `Freeze` kamera): Play/Pause, Seek Slider, timestamp `00:00 / 00:00`, dan checkbox `Loop`.
   - Banner error inline ketika `MediaError` atau error export terjadi, lengkap dengan penyebab dan tombol pemulihan.

5. **`src/ui/histogram_dock.py` (Panel Bawah, 210px):**
   - Header dock: Segmented toggle `Grayscale` | `RGB`, label `Ambang Otsu T: ...` (tampil saat aktif), dan metrik nyata (`FPS`, `Resolusi`, `Waktu Proses ms`).
   - Dua kanvas gambar histogram berdampingan: **Histogram Before** dan **Histogram After**, beserta ringkasan angka `Mean` dan `Std Dev` masing-masing di bawah kanvas.

## Mandatory Interaction & Anti-Slop Requirements (Mode: DURING)

- Semua kontrol yang dapat diklik wajib memakai `cursor="hand2"` saat aktif.
- Tidak ada kontrol mati: setiap tombol dan opsi menu wajib terhubung ke handler nyata.
- Setiap widget mengikuti token warna `(light, dark)` dari `docs/DESIGN.md` dan tidak memakai `#117db8` sebagai teks kecil pada tema terang.
- Dukungan shortcut keyboard (`Space`, `Ctrl+O`, `Ctrl+S`, `Ctrl+R`, `Esc`) dan urutan `Tab` yang logis.
- State **Empty**, **Loading**, dan **Error** wajib hadir dengan pesan informatif dan aksi selanjutnya.

## Success Criteria

1. Perpindahan tema Dark <-> Light mengubah seluruh komponen (termasuk background gambar histogram dan warna kurva) secara konsisten tanpa teks buram.
2. Mengubah urutan langkah di Pipeline Builder langsung memperbarui preview After dan Histogram After pada foto maupun video/kamera yang sedang berjalan.
3. Resize window antara `1024x680` hingga layar penuh tetap menjaga proporsi gambar Before/After tanpa terpotong.
4. Uji klik manual seluruh tombol, slider, mode input, dan shortcut keyboard berjalan tanpa exception di terminal.
