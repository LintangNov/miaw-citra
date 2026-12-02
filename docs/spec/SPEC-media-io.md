# Spec: Media I/O (4 Input Modes and Export) - V1

Module ID: `media-io`
Lokasi Kode: `src/io/`

## Objective

Mengelola seluruh siklus hidup pembacaan 4 sumber input yang disyaratkan (**Upload Foto**, **Upload Video**, **Live Kamera**, dan **Rekam Kamera Otomatis / Live Cam + Auto Record**) serta ekspor dan perekaman hasil olahan secara aman tanpa memblokir *main thread* GUI CustomTkinter.

## Definisi 4 Mode Input

1. **Upload Foto (`photo`):**
   - Mendukung format `.jpg`, `.jpeg`, `.png`, `.bmp`, `.webp`.
   - Membaca file gambar ke memory (`cv2.imdecode` dengan `np.fromfile` agar jalur file Windows yang mengandung spasi atau karakter Unicode tetap aman dibaca!).
   - Parameter dapat diubah berulang kali pada gambar yang sama tanpa membaca ulang dari disk.

2. **Upload Video (`video_file`):**
   - Membuka file video lokal (`.mp4`, `.avi`, `.mkv`, `.mov`) via `cv2.VideoCapture`.
   - Menyediakan metadata video: total frame, FPS asli, durasi, lebar, tinggi.
   - Mendukung kontrol `play()`, `pause()`, `seek(frame_idx)`, dan toggle `loop`.
   - Mendukung ekspor seluruh video yang telah diproses oleh metode aktif atau pipeline aktif ke file `.mp4` dengan progress callback.

3. **Live Kamera (`live_camera`):**
   - Membuka kamera perangkat via `cv2.VideoCapture(device_index, cv2.CAP_DSHOW)` di Windows (fallback ke backend default jika `CAP_DSHOW` gagal).
   - Membaca frame terbaru secara kontinyu di worker thread (membuang frame antrean lama jika pemrosesan sedikit lebih lambat agar latensi tidak menumpuk).
   - Mendukung tombol `Freeze / Resume` (jeda tampilan live untuk inspeksi detail) dan pemilihan indeks kamera (`0`, `1`, dst).

4. **Rekam Kamera / Live Cam + Auto Record (`live_camera_record`):**
   - Membuka kamera perangkat (`CameraSource(..., source_type="live_camera_record")`), memproses frame secara real-time menggunakan metode atau pipeline aktif, dan langsung memulai perekaman otomatis ke file `.mp4` di `Path.home() / "Videos" / "miaw-citra"` melalui `LiveVideoRecorder`.
   - Mendukung jeda/lanjut perekaman (`pause()`, `resume()`) serta penghentian dan penutupan file `.mp4` secara rapi (`stop()` -> `writer.release()`).
   - Menerapkan kompensasi waktu nyata (pacing terhadap `target_fps`) saat menulis frame agar durasi video rekaman tetap sesuai waktu nyata walaupun FPS pemrosesan berfluktuasi.

## Interface Contract (`src/io/sources.py` & `src/io/exporter.py`)

```python
from dataclasses import dataclass
from typing import Callable, Literal
import numpy as np


SourceType = Literal["photo", "video_file", "live_camera", "live_camera_record"]


@dataclass(frozen=True)
class MediaInfo:
    source_type: SourceType
    label: str
    width: int
    height: int
    fps: float
    total_frames: int
    current_frame: int


class MediaError(Exception):
    """Error terstruktur untuk kegagalan akses file atau kamera."""
    pass
```

### Kelas Sumber Input (dipanggil oleh `desktop-ui`)

Ketiga kelas berbagi method dasar yang sama sehingga UI cukup memegang satu objek `source` aktif dan melakukan polling dari main thread lewat `after()`:

| Method / Atribut | `PhotoSource(path)` | `VideoSource(path, live=False)` | `CameraSource(device_index=0, source_type="live_camera")` |
|---|---|---|---|
| `source_type` | `"photo"` | `"video_file"` | `"live_camera"` atau `"live_camera_record"` |
| `open() -> None` | Baca file, lempar `MediaError` jika gagal | Buka capture + mulai worker thread | Buka kamera + mulai worker thread |
| `read_latest() -> np.ndarray \| None` | Frame preview BGR uint8 (sisi terpanjang <= `960px`) | Frame preview terbaru (<= `720px`), `None` jika belum ada frame baru | Frame preview terbaru (<= `720px`), `None` jika belum ada frame baru |
| `info() -> MediaInfo` | Ya | Ya | Ya |
| `close() -> None` | Bebaskan memori | Stop thread (`join(timeout=1.5)`) + `cap.release()` | Stop thread + `cap.release()` |
| Kontrol tambahan | `original_full_bgr: np.ndarray` (untuk export resolusi penuh) | `play()`, `pause()`, `seek(frame_idx: int)`, `set_loop(enabled: bool)`, `is_playing: bool` | `freeze()`, `resume()`, `is_frozen: bool` |

- `MediaController.open_camera_record(...)` membuka `CameraSource(device_index, source_type="live_camera_record")` setelah menutup sumber sebelumnya.
- `VideoSource` tetap mendukung parameter `loop` dan `auto_play` untuk mode `Video` (parameter legacy `live=True` memetakan ke `loop=True, auto_play=True`).
- Downscale preview dilakukan di dalam kelas sumber, sehingga frame dari `read_latest()` siap langsung dikirim ke `image-engine` dan `histogram`.

### Aturan Threading & Performa
- **Preview Scaling (Proxy Workflow):** Untuk menjaga responsivitas UI saat live kamera atau media beresolusi tinggi, setiap kelas sumber (`PhotoSource`, `VideoSource`, `CameraSource`) melakukan downscale proporsional di dalam `read_latest()` (`cv2.INTER_AREA`) untuk frame preview dengan batas sisi terpanjang `720px` pada mode `video_file`, `live_camera`, dan `live_camera_record`, serta `960px` pada mode `photo`. Sementara itu, **Export Foto** dan **Export Video** selalu memproses frame asli beresolusi penuh.
- **Resource Cleanup:** Memanggil `close()` atau mengganti sumber input wajib menghentikan worker thread dengan `threading.Event` (`join(timeout=1.5)`) dan memanggil `cap.release()` agar lampu webcam langsung mati dan tidak terjadi *handle leak*.
- **Error Handling Jelas:** Jika kamera tidak terdeteksi, kamera sedang dipakai aplikasi lain, atau file video tidak memiliki frame yang bisa didekode, lempar `MediaError` dengan pesan Bahasa Indonesia yang spesifik (bukan crash diam-diam).

## Export Capabilities (`src/io/exporter.py`)

- `export_image(path: str, frame_bgr: np.ndarray) -> None`: Menyimpan gambar hasil olahan dengan `cv2.imencode` + tulis biner (aman untuk path spasi/Unicode Windows).
- `export_video(input_path: str, output_path: str, process_fn: Callable[[np.ndarray], np.ndarray], on_progress: Callable[[int, int], None] | None = None, cancel_event: threading.Event | None = None) -> bool`: Merender seluruh frame video sumber dengan fungsi proses/pipeline aktif ke `.mp4` (`mp4v`), mendukung pembatalan lewat `cancel_event`.
- `default_recording_path(base_dir: Path | None = None) -> Path`: Menghasilkan path tujuan rekaman otomatis di `Path.home() / "Videos" / "miaw-citra" / "rekam_YYYYMMDD_HHMMSS.mp4"`.
- `LiveVideoRecorder(output_path: str | Path, target_fps: float = 20.0)`: Merekam frame BGR hasil olahan secara non-blocking lewat worker thread ke `.mp4` (`mp4v`) dengan metode `start()`, `submit_frame(frame_bgr)`, `pause()`, `resume()`, `stats() -> RecordingStats`, dan `stop() -> RecordingStats`.

## Success Criteria

1. Membuka file foto/video dari path Windows dengan spasi (`D:\KULIAH\Semester 5\...`) berhasil 100%.
2. Perpindahan berulang antara Foto -> Video -> Live Kamera -> Rekam Kamera tidak meninggalkan kamera menyala, file `.mp4` terkunci, atau thread yatim (*orphan thread*).
3. Error kamera tidak ada atau file korup tertangkap rapi dan menghasilkan `MediaError` informatif.
4. Video hasil export dan hasil `LiveVideoRecorder` dapat diputar kembali oleh OpenCV dengan dimensi valid dan durasi rekaman mendekati waktu nyata.
