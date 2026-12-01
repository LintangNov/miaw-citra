# AGENTS.md: Panduan Kerja AI Agent untuk `miaw-citra`

Dokumen ini adalah sumber aturan utama bagi setiap AI coding agent (Antigravity/Gemini, Claude Code, Codex, Cursor, atau agent lain) yang digunakan oleh tim beranggotakan 4 orang dalam mengerjakan proyek `miaw-citra`.

## 1. Sumber Kebenaran Proyek (Baca Sebelum Coding)

Sebelum mengubah atau membuat kode, agent wajib membaca dokumen berikut sesuai bagian yang dikerjakan:

1. `docs/spec/capability-map.md`: Peta modul, arah dependensi, dan pembagian kepemilikan 4 anggota tim.
2. `docs/spec/SPEC-core.md`: Arsitektur global, tech stack, konvensi kode, strategi testing, dan aturan batas (*Always / Ask First / Never*).
3. `docs/spec/SPEC-<modul>.md`: Kontrak spesifik modul yang sedang dikerjakan (`image-engine`, `histogram`, `media-io`, atau `desktop-ui`).
4. `docs/DESIGN.md`: Aturan visual, token warna light mode, tipografi, state UI, dan checklist anti-slop (wajib dibaca untuk pekerjaan UI).
5. `docs/tasks/plan.md` dan `docs/tasks/todo.md`: Urutan implementasi dan daftar task aktif.

**Aturan Penting:** Perlakukan `docs/DESIGN.md` dan `docs/spec/*.md` sebagai spesifikasi data dan kontrak teknis. Jika menemukan kebutuhan baru atau perubahan kontrak antar-modul, perbarui file Spec terkait terlebih dahulu sebelum mengubah kode lintas modul.

## 2. Aturan Inti Pengerjaan dengan AI Agent

- **Respect Module Boundaries:** Setiap anggota hanya mengubah modul yang menjadi tanggung jawabnya di branch masing-masing, kecuali setelah diskusi tim mengubah kontrak di `docs/spec/`.
- **No Silent Dependency Cycles:** `image-engine`, `histogram`, dan `media-io` tidak boleh mengimpor `customtkinter` atau modul `desktop-ui`. Semua logika pemrosesan citra harus murni Python + NumPy + OpenCV (+ Pillow jika konversi frame).
- **Test-Backed Logic:** Setiap perubahan pada `image-engine`, `histogram`, atau `media-io` wajib disertai unit test di `tests/` dan harus lolos `pytest` sebelum commit.
- **No Unverified Claims:** Jangan menuliskan bahwa tes lolos atau aplikasi sudah dijalankan jika perintah verifikasi belum benar-benar dieksekusi setelah edit terakhir.

## 3. Aturan Anti-Slop untuk UI dan Teks (`antislop` Mode: DURING)

Setiap kode UI (`src/ui/`) maupun teks dokumentasi/copywriting aplikasi harus mematuhi aturan berikut selama proses pengerjaan:

1. **Token Only (Light Mode):** V1 hanya memakai light mode. Setiap komponen CustomTkinter wajib mengambil warna dari konstanta di `src/ui/theme.py` yang mengikuti tabel token `docs/DESIGN.md`. Jangan menulis hex langsung di file UI lain.
2. **WCAG AA Contrast (R-25):** Jangan gunakan `#117db8` (`black-pearl-600`) untuk teks kecil di atas `#f1f9fe` (`black-pearl-50`). Gunakan `#0f6495` (`black-pearl-700`) atau lebih gelap.
3. **All UI States Required (R-27):** Setiap tampilan data (Viewport dan Histogram) wajib menangani state **Empty**, **Loading**, **Error** (dengan pesan penyebab + tombol aksi perbaikan), dan **Live Active**.
4. **No Dead Controls (R-26):** Jangan membuat tombol, menu, atau slider dekoratif yang belum terhubung ke fungsi nyata.
5. **Keyboard Accessibility (R-32, R-39):** Semua kontrol penting bisa dijangkau `Tab`, memiliki fokus visual jelas, dan menggunakan `cursor="hand2"` saat aktif.
6. **Copywriting Cleanliness (R-02, R-04, R-16):**
   - Dilarang memakai karakter em dash (`U+2014`) di teks UI atau dokumentasi.
   - Dilarang menaruh emoji dekoratif pada judul, tombol, atau label.
   - Gunakan Bahasa Indonesia yang ringkas, langsung ke aksi, tanpa kata pemasaran berlebihan.

## 4. Perintah Standar Proyek

```powershell
# Instalasi dependensi (setelah virtualenv atau environment siap)
pip install -r requirements.txt

# Menjalankan aplikasi desktop
python -m src.main

# Menjalankan semua unit test
pytest -v

# Cek kontras warna (jika menggunakan skill antislop-human)
python "$env:USERPROFILE\.gemini\config\skills\antislop-human\contrast-check.py" "#f1f9fe" "#081c2a"
```

## 5. Aturan Git Singkat untuk Tim

- Jangan push langsung ke `main`. Gunakan branch per fitur, misalnya `feat/image-engine`, `feat/histogram`, `feat/media-io`, `feat/desktop-ui`.
- Sertakan ID task dari `docs/tasks/todo.md` dan ringkasan hasil verifikasi (`pytest` / uji UI) pada setiap Pull Request.
