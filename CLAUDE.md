# CLAUDE.md

Ikuti seluruh instruksi proyek di [AGENTS.md](AGENTS.md).

Checklist ringkas sebelum menulis kode atau menyusun PR:
- Baca `docs/spec/capability-map.md` dan `docs/spec/SPEC-core.md`.
- Baca `docs/spec/SPEC-<modul>.md` sesuai modul yang dikerjakan.
- Untuk pekerjaan UI di `src/ui/`, baca `docs/DESIGN.md` dan terapkan aturan `antislop` **DURING** (light mode saja dengan token dari `src/ui/theme.py`, tanpa kontrol mati, tanpa em dash, tanpa emoji dekoratif).
- Jalankan `pytest -v` setelah mengubah modul logika sebelum melaporkan selesai.
