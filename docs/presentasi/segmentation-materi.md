# Materi Presentasi: Segmentation (Edge Detection & Thresholding)

Dokumen ini menjelaskan dua metode segmentation di miaw-citra sesuai kode yang benar-benar dipakai. Daftar pertanyaan dan jawaban untuk sesi tanya jawab ada di [segmentation-qa.md](segmentation-qa.md).

---

## 1. Ringkasan cepat

| | Edge Detection | Thresholding |
|---|---|---|
| Pertanyaan yang dijawab | "Di mana intensitas berubah tajam?" | "Piksel mana yang masuk objek, mana yang background?" |
| Pendekatan segmentation | Discontinuity (perubahan) | Similarity (kemiripan intensitas) |
| Algoritma di aplikasi | Canny, Sobel, Prewitt | Manual, Otsu, Adaptive Gaussian |
| Output | Canny: binary (garis tipis). Sobel/Prewitt: gradient magnitude (grayscale) | Binary (hitam putih) |
| Fungsi OpenCV utama | `cv2.Canny`, `cv2.Sobel`, `cv2.filter2D`, `cv2.magnitude` | `cv2.threshold`, `cv2.adaptiveThreshold` |

---

## 2. Library yang dipakai

| Library | Versi di `.venv` | Dipakai untuk |
|---|---|---|
| **OpenCV** (`opencv-python`, di-import sebagai `cv2`) | 5.1.0 | Semua operasi citra: konversi grayscale, Sobel, Canny, filter2D, threshold, Otsu, adaptive threshold |
| **NumPy** | 2.5.5 | Membuat kernel Prewitt dan menyimpan citra sebagai array `uint8` |

Tidak ada library machine learning. Semua algoritma adalah algoritma klasik image processing yang sudah tersedia di OpenCV.

---

## 3. Lokasi kode utama

| Yang dicari | File dan baris |
|---|---|
| Edge Detection (kelas `EdgeDetectionProcessor`) | [`src/engine/restoration_seg.py` baris 132-164](../../src/engine/restoration_seg.py#L132) |
| Thresholding (kelas `ThresholdingProcessor`) | [`src/engine/restoration_seg.py` baris 167-198](../../src/engine/restoration_seg.py#L167) |
| Validasi frame dan parameter | [`src/engine/restoration_seg.py` baris 14-54](../../src/engine/restoration_seg.py#L14) |
| Pendaftaran ke registry metode | [`src/engine/restoration_seg.py` baris 201](../../src/engine/restoration_seg.py#L201) dan [`src/engine/pipeline.py` baris 15](../../src/engine/pipeline.py#L15) |
| Menjalankan layer berurutan (Pipeline) | [`src/engine/pipeline.py` baris 153](../../src/engine/pipeline.py#L153) |
| Nilai Otsu T dikirim ke histogram dan status bar | [`src/ui/app.py` baris 548-551](../../src/ui/app.py#L548) |
| Unit test kedua metode | [`tests/test_restoration_seg.py`](../../tests/test_restoration_seg.py) |

Alur di aplikasi: user memilih kartu metode -> UI memanggil `processor.apply(frame, params)` -> hasil tampil di panel Hasil -> histogram dan status bar ikut diperbarui.

---

## 4. Edge Detection

### 4.1 Konsep: gradient, Gx, Gy

Edge adalah tempat intensitas berubah tajam. Perubahan itu diukur dengan **gradient** (turunan pertama):

- **Gx**: seberapa besar intensitas berubah ke arah **horizontal** (kiri ke kanan). Gx besar berarti ada edge **vertikal**.
- **Gy**: seberapa besar intensitas berubah ke arah **vertikal** (atas ke bawah). Gy besar berarti ada edge **horizontal**.
- **Gradient magnitude** (kekuatan edge):

  ```
  G = sqrt(Gx^2 + Gy^2)
  ```
- **Gradient direction** (arah edge, dipakai Canny):

  ```
  theta = arctan(Gy / Gx)
  ```

Pada citra digital, turunan dihitung dengan **konvolusi** citra terhadap **kernel** 3x3. Kernel digeser ke setiap piksel, lalu setiap angka kernel dikalikan dengan piksel di bawahnya dan semuanya dijumlahkan.

### 4.2 Prewitt operator

```
Gx = [ -1  0  1 ]        Gy = [ -1 -1 -1 ]
     [ -1  0  1 ]             [  0  0  0 ]
     [ -1  0  1 ]             [  1  1  1 ]
```

- Kolom kiri dikurangkan dari kolom kanan (untuk Gx). Ketiga baris diberi bobot sama.
- Di kode, OpenCV tidak punya fungsi Prewitt, jadi kernel dibuat manual dengan NumPy lalu diterapkan dengan `cv2.filter2D`:

  ```python
  kernel = np.array([[-1, 0, 1]] * 3, dtype=np.float32)   # Gx
  dx = cv2.filter2D(gray, cv2.CV_32F, kernel)
  dy = cv2.filter2D(gray, cv2.CV_32F, kernel.T)            # Gy = transpose dari Gx
  ```
- Ukuran kernel selalu 3x3. Parameter `Sobel Kernel Size` tidak berpengaruh di sini.

### 4.3 Sobel operator

```
Gx = [ -1  0  1 ]        Gy = [ -1 -2 -1 ]
     [ -2  0  2 ]             [  0  0  0 ]
     [ -1  0  1 ]             [  1  2  1 ]
```

- Sama seperti Prewitt, tapi **baris tengah diberi bobot 2**. Bobot `[1 2 1]` adalah smoothing kecil (mendekati Gaussian), jadi Sobel = **smoothing + turunan** sekaligus. Hasilnya lebih tahan noise daripada Prewitt.
- Di kode:

  ```python
  dx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=p["ksize"])   # Gx
  dy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=p["ksize"])   # Gy
  ```
- `ksize` bisa 3, 5, atau 7 (parameter `Sobel Kernel Size`). Kernel lebih besar = smoothing lebih kuat, edge lebih tebal, detail kecil hilang.

### 4.4 Langkah terakhir Sobel dan Prewitt di kode

```python
magnitude = cv2.magnitude(dx, dy)                                   # sqrt(Gx^2 + Gy^2)
edges = cv2.normalize(magnitude, None, 0, 255, cv2.NORM_MINMAX, cv2.CV_8U)
```

- Hasilnya adalah **gradient magnitude**, bukan binary. Makin terang, makin kuat edge-nya.
- `NORM_MINMAX` meregangkan nilai terkecil menjadi 0 dan nilai terbesar menjadi 255 **untuk setiap frame**.
- `CV_32F` (float) dipakai saat menghitung karena Gx dan Gy bisa bernilai negatif. Kalau langsung `uint8`, nilai negatif akan terpotong.

### 4.5 Contoh hitung (supaya terbayang)

Potongan citra 3x3 dengan edge vertikal (kiri gelap, kanan terang):

```
[ 10  10  200 ]
[ 10  10  200 ]
[ 10  10  200 ]
```

| Operator | Gx | Gy | Magnitude |
|---|---|---|---|
| Prewitt | (200-10)x1 + (200-10)x1 + (200-10)x1 = **570** | 0 | **570** |
| Sobel | (200-10)x1 + (200-10)x**2** + (200-10)x1 = **760** | 0 | **760** |

Gy = 0 karena tidak ada perubahan dari atas ke bawah. Edge vertikal memang hanya muncul di Gx.

### 4.6 Canny edge detector (default)

Canny bukan satu kernel, melainkan **algoritma bertahap**. Implementasi OpenCV (`cv2.Canny`):

1. **Gradient**: menghitung Gx dan Gy dengan Sobel 3x3. OpenCV memakai magnitude L1 (`|Gx| + |Gy|`) secara default karena lebih cepat.
2. **Non-Maximum Suppression (NMS)**: di sepanjang arah gradient, hanya piksel yang nilainya paling besar dibanding dua tetangganya yang dipertahankan. Hasilnya edge **setipis 1 piksel**.
3. **Double threshold**:
   - magnitude >= `High Threshold` -> **strong edge**
   - di antara `Low` dan `High` -> **weak edge**
   - < `Low` -> dibuang
4. **Hysteresis (edge tracking)**: weak edge dipertahankan **hanya jika tersambung** ke strong edge. Titik noise yang berdiri sendiri hilang, sedangkan garis yang putus-putus tetap tersambung.

Di kode:

```python
if p["low_thresh"] > p["high_thresh"]:
    raise ValueError("Low threshold Canny harus <= high threshold.")
edges = cv2.Canny(gray, p["low_thresh"], p["high_thresh"])
```

Default `Low = 50`, `High = 150` (rasio 1:3, sesuai saran Canny yaitu 1:2 sampai 1:3).

**Penting:** algoritma Canny versi paper dimulai dengan **Gaussian smoothing**, tapi `cv2.Canny` **tidak** melakukan blur sendiri. Untuk hasil yang bersih, pasang layer **Noise Filter (Gaussian)** sebelum Edge Detection di Pipeline.

### 4.7 Parameter Edge Detection

| Parameter | Rentang | Berlaku untuk | Efek |
|---|---|---|---|
| Operator | canny, sobel, prewitt | semua | Memilih algoritma |
| Low Threshold | 10-200 | **Canny saja** | Turun -> lebih banyak weak edge tersambung |
| High Threshold | 50-300 | **Canny saja** | Naik -> hanya edge yang sangat jelas |
| Sobel Kernel Size | 3, 5, 7 | **Sobel saja** | Naik -> edge lebih tebal dan halus |

---

## 5. Thresholding

### 5.1 Konsep

Setiap piksel grayscale dibandingkan dengan **threshold T**:

```
output(x, y) = 255   jika gray(x, y) > T
               0     jika tidak
```

OpenCV memakai pembanding **lebih besar (>)**, bukan lebih besar sama dengan. Opsi **Invert** (`THRESH_BINARY_INV`) membalik hasilnya, berguna kalau objek lebih gelap daripada background.

### 5.2 Manual threshold

```python
_, binary = cv2.threshold(gray, p["threshold"], 255, flag)
```

- T diatur dengan slider `Threshold` (0-255, default 127).
- Sederhana dan bisa dikontrol penuh, tapi harus dicoba-coba dan tidak cocok untuk semua citra.

### 5.3 Otsu's method (default)

```python
threshold, binary = cv2.threshold(gray, 0, 255, flag | cv2.THRESH_OTSU)
metadata["otsu_threshold"] = int(threshold)
```

- Nilai `0` yang dikirim ke fungsi diabaikan. Dengan flag `THRESH_OTSU`, OpenCV mencari T sendiri dari **histogram**.
- Caranya: semua T dari 0 sampai 255 dicoba. Setiap T membagi piksel menjadi kelas C0 (<= T) dan C1 (> T). Untuk setiap T dihitung **between-class variance**:

  ```
  sigma_B^2(T) = w0 * w1 * (mu0 - mu1)^2
  ```
  - `w0`, `w1` = proporsi piksel di kelas C0 dan C1
  - `mu0`, `mu1` = rata-rata intensitas kelas C0 dan C1
- T terbaik adalah yang membuat `sigma_B^2` **paling besar**. Ini setara dengan membuat **within-class variance** paling kecil: kedua kelompok sekompak mungkin dan sejauh mungkin satu sama lain.
- Asumsi: histogram **bimodal** (dua puncak: objek dan background).
- T dikirim sebagai metadata `otsu_threshold`, lalu tampil di status bar ("Otsu T") dan sebagai garis putus-putus di histogram.

Contoh singkat: 6 piksel bernilai `20, 30, 40, 200, 210, 220`. T di antara 40 dan 200 menghasilkan dua kelas yang rapat (rata-rata 30 dan 210) dan berjauhan, jadi `sigma_B^2` paling besar. Otsu akan memilih T di rentang itu.

### 5.4 Adaptive Gaussian threshold

```python
shortest = min(gray.shape)
block_size = max(3, min(11, shortest if shortest % 2 else shortest - 1))
binary = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, flag, block_size, 2)
```

- Setiap piksel punya **T sendiri**:

  ```
  T(x, y) = weighted mean Gaussian dari blok di sekitar (x, y) - C
  ```
- Di kode: `block_size = 11` (11x11 piksel, atau lebih kecil kalau citra sangat kecil) dan `C = 2`. Keduanya konstanta internal, tidak bisa diatur dari UI.
- Bobot Gaussian untuk blok 11x11 memakai sigma = 0.3 x ((11 - 1) x 0.5 - 1) + 0.8 = **2.0** (rumus bawaan OpenCV).
- Cocok untuk **pencahayaan tidak merata** (foto dokumen dengan bayangan).
- Di mode Otsu dan Adaptive, slider `Threshold` diabaikan.

### 5.5 Parameter Thresholding

| Parameter | Rentang | Berlaku untuk | Efek |
|---|---|---|---|
| Mode | otsu, manual, adaptive_gaussian | semua | Cara menentukan T |
| Threshold | 0-255 | **Manual saja** | Nilai T |
| Invert | on/off | semua | Membalik hitam dan putih |

---

## 6. Asal-usul nama (dan sumbernya)

Nama-nama algoritma ini adalah **nama penemunya**, bukan singkatan.

| Nama | Asal | Sumber asli |
|---|---|---|
| **Canny** | **John F. Canny**, peneliti di MIT (kemudian profesor di UC Berkeley). Ia merumuskan edge detection sebagai masalah optimasi dengan tiga kriteria: *good detection* (sedikit edge yang terlewat atau palsu), *good localization* (posisi edge tepat), dan *single response* (satu edge = satu garis). | J. Canny, "A Computational Approach to Edge Detection", *IEEE Transactions on Pattern Analysis and Machine Intelligence*, vol. PAMI-8, no. 6, pp. 679-698, 1986. |
| **Sobel** | **Irwin Sobel** (bersama **Gary Feldman**) di Stanford Artificial Intelligence Laboratory (SAIL). Operator ini dipresentasikan sebagai "Isotropic 3x3 Image Gradient Operator" pada 1968, dan sempat tidak diterbitkan formal. Namanya menyebar lewat buku Duda & Hart. | I. Sobel dan G. Feldman, presentasi di Stanford AI Project, 1968. Dirujuk di R. Duda dan P. Hart, *Pattern Classification and Scene Analysis*, Wiley, 1973. Sobel menulis catatan sejarahnya sendiri: "History and Definition of the Sobel Operator", 2014. |
| **Prewitt** | **Judith M. S. Prewitt**, peneliti pengolahan citra biomedis (analisis citra sel lewat mikroskop). | J. M. S. Prewitt, "Object Enhancement and Extraction", dalam *Picture Processing and Psychopictorics* (B. Lipkin dan A. Rosenfeld, ed.), Academic Press, 1970, pp. 75-149. |
| **Otsu** | **Nobuyuki Otsu**, peneliti di Electrotechnical Laboratory, Jepang. | N. Otsu, "A Threshold Selection Method from Gray-Level Histograms", *IEEE Transactions on Systems, Man, and Cybernetics*, vol. SMC-9, no. 1, pp. 62-66, 1979. |
| **Gaussian** | **Carl Friedrich Gauss**, matematikawan Jerman. Fungsi "lonceng" (distribusi normal) memakai namanya. | Dipakai sebagai bobot di Adaptive Gaussian dan sebagai blur di Noise Filter. |
| **Laplacian** | **Pierre-Simon Laplace**, matematikawan Prancis. Operator Laplace = jumlah turunan kedua. | Lihat bagian 7. |

Referensi umum yang bisa dikutip di slide:
- R. C. Gonzalez dan R. E. Woods, *Digital Image Processing*, 4th ed., Pearson, 2018, Bab 10 "Image Segmentation".
- Dokumentasi OpenCV: [Canny Edge Detection](https://docs.opencv.org/4.x/da/d22/tutorial_py_canny.html), [Image Gradients](https://docs.opencv.org/4.x/d5/d0f/tutorial_py_gradients.html), [Image Thresholding](https://docs.opencv.org/4.x/d7/d4d/tutorial_py_thresholding.html).

---

## 7. Kernel "-1 dan 9" yang dipakai temanmu

Kemungkinan besar yang dimaksud adalah salah satu kernel **Laplacian** berikut. Laplacian memakai **turunan kedua**, berbeda dari Sobel/Prewitt yang memakai turunan pertama.

```
A. Laplacian (edge detection)      B. Laplacian sharpening (high-boost)
   [ -1 -1 -1 ]                       [ -1 -1 -1 ]
   [ -1  8 -1 ]                       [ -1  9 -1 ]
   [ -1 -1 -1 ]                       [ -1 -1 -1 ]
   jumlah = 0                         jumlah = 1
```

Cara membedakannya: **lihat jumlah seluruh angka kernel**.

- **Jumlah = 0 (kernel A)**: di area rata, hasilnya 0 (hitam). Yang tersisa hanya edge. Ini **edge detection**.
- **Jumlah = 1 (kernel B)**: di area rata, nilai piksel tetap (dikali 1). Edge ditambahkan di atasnya sehingga terlihat lebih tajam. Ini **sharpening**. Kernel B = kernel A + kernel identitas (angka 1 di tengah).

Di miaw-citra, metode **Sharpening** mode Laplacian memakai versi 4-tetangga dengan jumlah 1 ([`restoration_seg.py` baris 127](../../src/engine/restoration_seg.py#L127)):

```
[  0 -1  0 ]
[ -1  5 -1 ]
[  0 -1  0 ]
```

Jadi kernel "-1 dan 9" termasuk keluarga **Sharpening (Laplacian)**, bukan Segmentation. Edge Detection di aplikasi kita memakai turunan pertama (Sobel/Prewitt/Canny). Kalau temanmu menulis angka tengah **-9** atau **-8**, itu bentuk yang sama dengan tanda dibalik (semua angka dikali -1). Hasil edge-nya setara, hanya terang dan gelapnya berkebalikan. Sebaiknya konfirmasi ke temanmu kernel persisnya.

---

## 8. Skenario demo

1. **Otsu + histogram**: buka foto dengan objek dan background yang kontras, pilih Thresholding mode Otsu. Tunjukkan angka "Otsu T" di status bar dan garis T di histogram.
2. **Otsu vs Adaptive**: pakai foto dengan pencahayaan tidak merata. Otsu gagal di bagian yang gelap, Adaptive tetap bisa memisahkan objek.
3. **Prewitt vs Sobel vs Canny**: pakai foto yang sama. Prewitt dan Sobel menghasilkan edge tebal grayscale, Canny menghasilkan garis tipis putih.
4. **Kekuatan Pipeline**: tambahkan layer Noise Filter (Gaussian) lalu Edge Detection (Canny). Edge palsu akibat noise berkurang jauh.

Hindari saat demo: menggeser `Low Threshold` melewati `High Threshold` (aplikasi akan menampilkan error).
