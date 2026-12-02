# Spec: Desktop UI (CustomTkinter Workbench) - V1

Module ID: `desktop-ui`
Lokasi Kode: `src/ui/`
Referensi Desain Wajib: `docs/DESIGN.md`

## Objective

Menyediakan antarmuka desktop berbasis `CustomTkinter` bergaya aplikasi Windows modern (light mode, abu-abu lembut, satu warna slate) yang menyatukan 4 sumber input, 8 metode pengolahan citra (satu metode atau pipeline berbentuk layer), tampilan Asli/Hasil, dan histogram Asli/Hasil yang selalu tampil. Harus mudah dipakai orang awam termasuk orang tua: buka foto, klik kartu metode, geser slider.

## Architecture & Components

1. **`src/ui/theme.py`:** Token warna sesuai `docs/DESIGN.md` bagian 2, font, gaya widget, `apply_theme()` (light mode), dan helper fokus keyboard yang hanya menampilkan cincin fokus saat navigasi `Tab`.

2. **`src/ui/icons.py`:** Glyph `Segoe Fluent Icons` (fallback `Segoe MDL2 Assets`) sebagai `CTkImage` 16px, hanya untuk sumber input, `Simpan hasil`, `Putar`/`Jeda`, dan tanda error/info.

3. **`src/ui/widgets.py`:**
   - `SegmentedPill`: digambar di `tkinter.Canvas`; seleksi putih bergeser dengan animasi ease-out 160ms; bisa dipilih dengan klik atau panah kiri/kanan.
   - `animate()`: helper animasi ringan berbasis `after()` (ease-out, ~60 fps) tanpa dependensi.
   - `ParamForm` / `build_param_rows()`: baris parameter dari `ParamSpec` (label + kotak nilai yang bisa diketik + slider, pilihan <= 3 sebagai `SegmentedPill`, lebih dari 3 sebagai menu, boolean sebagai switch) yang mendukung `set_values()` di tempat saat `Reset`.
   - `SplitSash`: pegangan geser vertikal selebar 5px (`cursor="sb_h_double_arrow"`) untuk mengubah lebar sidebar kiri dan kanan secara manual (klik ganda untuk kembali ke ukuran default).

4. **`src/ui/camera_devices.py`:** Membaca nama perangkat kamera (`FriendlyName`) dari kategori DirectShow Video Input lewat COM dan `ctypes`, tanpa dependensi baru, di thread latar. Urutannya sama dengan indeks `cv2.VideoCapture(i, cv2.CAP_DSHOW)` yang dipakai `CameraSource`. Mengembalikan `None` jika tidak didukung (bukan Windows atau COM gagal) sehingga UI kembali ke label `Kamera 0..3`, dan list kosong jika tidak ada kamera.

5. **`src/ui/filedrop.py`:** Drag-and-drop file dari Windows Explorer ke window memakai API Windows (`DragAcceptFiles`, `WM_DROPFILES`) lewat `ctypes`, tanpa dependensi baru. Di luar Windows fungsi ini tidak melakukan apa-apa.

6. **`src/ui/app.py`:** Window `1280x800` (minimum `1024x680`, maximized jika layar lebih kecil). Saat dibuka langsung di mode Foto. Loop `after(16, ...)` menarik frame hanya jika `info().current_frame` berubah. Buka sumber, perekaman otomatis (`LiveVideoRecorder`), dan export berjalan non-blocking di thread latar, serta melepas recorder + kamera dengan aman saat ganti sumber atau keluar.

7. **`src/ui/viewport.py`:**
   - `TopBar`: pill sumber (`Foto`, `Video`, `Kamera`, `Rekam Kamera`), menu nama perangkat kamera saat `Kamera` atau `Rekam Kamera` aktif (dimuat ulang setiap mode kamera dipilih), tombol `Simpan hasil`.
   - `CanvasArea`: panel `Asli` dan `Hasil` (berdampingan, menumpuk vertikal jika lebar tengah < 720px), drop zone di `Asli` saat kosong (`Pilih foto` / `Pilih video` / `Nyalakan kamera` / `Mulai rekam` + teks keterangan), tombol `Ganti` atau `Matikan kamera` saat media terbuka, banner error/info responsif, bar transport untuk video, kamera, maupun rekam otomatis (`Jeda rekam`/`Lanjut rekam`, durasi & ukuran file, `Berhenti & Simpan`).
   - `StatusBar`: status teks, resolusi, waktu proses, FPS, Otsu T.

8. **`src/ui/control_rail.py`:**
   - `MethodSidebar` (kiri, default 264px, resizable `220..420px`): kartu metode 2 kolom per kategori; nama panjang membungkus dinamis mengikuti lebar aktual sidebar.
   - `Inspector` (kanan, default 300px, resizable `260..480px`): pill `Satu metode | Pipeline`; wadah `Layer` dan `Parameter` terpisah agar toggle, pindah layer, reorder, dan `Reset` memperbarui UI secara parsial tanpa menghancurkan panel; daftar `Layer` (pegangan drag, nomor, nama, switch) yang bisa diurutkan dengan drag beranimasi atau `Alt+Up`/`Alt+Down`; judul metode/layer yang membungkus dinamis; baris aksi (`Reset`, `Hapus layer`); baris parameter.

9. **`src/ui/histogram_dock.py`:** Panel histogram dengan pill `Grayscale | RGB`, kanvas `Asli` dan `Hasil`, ringkasan `Mean`/`Std`.

## Mandatory Interaction & Anti-Slop Requirements (Mode: DURING)

- Semua kontrol aktif memakai `cursor="hand2"` dan bisa dijangkau `Tab`; cincin fokus hanya muncul saat navigasi keyboard.
- Tidak ada kontrol mati. Tidak ada teks atau kontrol yang bertumpuk pada `1024x680` hingga layar penuh.
- Warna hanya dari token `docs/DESIGN.md`; tidak ada hex langsung di file UI selain `theme.py`.
- Shortcut `Space`, `Ctrl+O`, `Ctrl+S`, `Ctrl+R`, `Esc`, `Alt+Up`, `Alt+Down` berfungsi.
- State Empty, Loading, dan Error hadir dengan pesan jelas dan aksi berikutnya.

## Success Criteria

1. Seluruh teks lolos kontras AA terhadap latarnya sesuai `docs/DESIGN.md`.
2. Memilih kartu metode, menggeser slider, atau men-drag layer langsung memperbarui Hasil dan histogram Hasil.
3. Resize window menjaga proporsi gambar dan tidak membuat elemen bertumpuk.
4. Membuka foto lewat tombol maupun drag-and-drop berhasil, termasuk path dengan spasi.
5. Uji klik seluruh kontrol dan shortcut berjalan tanpa exception di terminal.
