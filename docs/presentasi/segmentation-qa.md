# Tanya Jawab Presentasi: Segmentation

Pertanyaan kritis yang mungkin muncul saat presentasi, beserta jawabannya. Materi lengkap (rumus, kernel, kode, sumber) ada di [segmentation-materi.md](segmentation-materi.md).

---

## A. Konsep dasar

**1. Apa bedanya Edge Detection dan Thresholding? Bukannya sama-sama segmentation?**
> Sama-sama segmentation, tapi pendekatannya berbeda. Edge Detection mencari **batas** objek berdasarkan **perubahan** intensitas (discontinuity). Thresholding mencari **area** objek berdasarkan **kemiripan** intensitas (similarity). Hasil Edge Detection berupa garis, hasil Thresholding berupa daerah hitam putih.

**2. Kenapa citra diubah ke grayscale dulu? Warna kan informasi penting.**
> Kedua metode klasik ini didefinisikan untuk satu channel intensitas, dan grayscale adalah cara paling umum untuk menggabungkan tiga channel (Y = 0.299R + 0.587G + 0.114B). Konsekuensinya, dua warna berbeda yang luminance-nya mirip (misalnya merah dan hijau tertentu) bisa tidak terpisah. Untuk segmentation berbasis warna dibutuhkan pendekatan lain, misalnya threshold di color space HSV atau clustering K-Means. Itu di luar cakupan V1.

**3. Apa itu Gx dan Gy?**
> Gx adalah gradient arah horizontal: seberapa besar intensitas berubah dari kiri ke kanan. Gx besar berarti ada edge vertikal. Gy adalah gradient arah vertikal: perubahan dari atas ke bawah, besar jika ada edge horizontal. Kekuatan edge dihitung dengan magnitude `sqrt(Gx^2 + Gy^2)`.

**4. Kenapa kernel-nya 3x3? Kenapa tidak lebih besar?**
> 3x3 adalah ukuran terkecil yang punya titik tengah dan tetangga di semua arah, jadi paling peka terhadap detail dan paling cepat. Kernel lebih besar (Sobel 5x5 atau 7x7 lewat parameter `Sobel Kernel Size`) melakukan smoothing lebih kuat: lebih tahan noise, tapi edge lebih tebal dan detail kecil hilang. Ini trade-off antara ketahanan terhadap noise dan ketepatan posisi edge.

---

## B. Edge Detection

**5. Kenapa Sobel lebih baik daripada Prewitt?**
> Kernel Sobel memberi bobot 2 pada baris atau kolom tengah (`[1 2 1]`). Bobot itu adalah smoothing kecil yang mendekati Gaussian, jadi Sobel melakukan smoothing sekaligus turunan. Hasilnya lebih tahan noise. Prewitt memberi bobot sama ke semua baris (`[1 1 1]`), sehingga lebih sensitif terhadap noise, meskipun perhitungannya sedikit lebih sederhana.

**6. Kenapa hasil Sobel/Prewitt grayscale, sedangkan Canny hitam putih?**
> Sobel dan Prewitt hanya menghitung **besar** gradient (magnitude), lalu dinormalisasi ke 0-255. Belum ada keputusan mana yang termasuk edge. Canny punya tahap Non-Maximum Suppression dan double threshold yang memutuskan edge atau bukan, sehingga hasilnya binary. Kalau ingin Sobel menjadi binary, sambungkan dengan Thresholding lewat Pipeline.

**7. Canny itu katanya ada tahap Gaussian blur. Di kode kalian ada?**
> Tidak ada. `cv2.Canny` di OpenCV langsung menghitung gradient dengan Sobel tanpa Gaussian blur, berbeda dari algoritma di paper Canny. Akibatnya, pada citra dengan banyak noise muncul edge palsu. Solusinya ada di Pipeline: pasang layer **Noise Filter (Gaussian)** sebelum Edge Detection, sehingga tahapan lengkap Canny tetap terpenuhi.

**8. Jelaskan tahapan Canny secara singkat.**
> 1. Hitung gradient (Gx, Gy) dengan Sobel 3x3.
> 2. Non-Maximum Suppression: pertahankan hanya piksel puncak di sepanjang arah gradient, sehingga edge setipis 1 piksel.
> 3. Double threshold: di atas High = strong edge, di antara Low dan High = weak edge, di bawah Low = dibuang.
> 4. Hysteresis: weak edge dipertahankan hanya jika tersambung ke strong edge.

**9. Kenapa Canny butuh dua threshold? Kenapa tidak satu saja?**
> Dengan satu threshold, edge yang intensitasnya naik turun di sepanjang garis akan terputus-putus: sebagian di atas threshold, sebagian di bawah. Dua threshold dengan hysteresis memungkinkan bagian yang lemah tetap dipertahankan selama tersambung ke bagian yang kuat. Garis jadi utuh, sementara titik noise yang berdiri sendiri tetap dibuang.

**10. Apa yang terjadi kalau Low Threshold lebih besar dari High Threshold?**
> Kode menolaknya dengan error "Low threshold Canny harus <= high threshold", dan aplikasi menampilkan banner error dengan tombol Reset. Secara teori Canny memang mensyaratkan Low <= High, karena weak edge didefinisikan berada di antara keduanya.

**11. Kenapa rentang High Threshold sampai 300, padahal piksel cuma 0-255?**
> Threshold Canny dibandingkan dengan **gradient magnitude**, bukan dengan nilai piksel. Untuk citra 8-bit, Gx Sobel bisa mencapai 4 x 255 = 1020, dan OpenCV secara default memakai magnitude L1 (`|Gx| + |Gy|`). Jadi nilai di atas 255 masuk akal.

**12. Apa efek samping normalisasi min-max pada Sobel/Prewitt?**
> Ada dua:
> - Di video, kecerahan edge bisa berkedip (flicker) karena nilai maksimum berubah tiap frame.
> - Pada citra yang hampir rata, gradient kecil (sebagian besar noise) ikut diregangkan sampai terlihat terang.
>
> Normalisasi membuat tampilan selalu terlihat penuh, tapi kekuatan edge antar-frame atau antar-citra tidak bisa dibandingkan secara absolut.

**13. Kenapa slider `Sobel Kernel Size` tidak berpengaruh saat memilih Prewitt atau Canny?**
> Parameter itu hanya dipakai oleh Sobel. Prewitt di kode selalu 3x3, dan Canny di OpenCV memakai aperture Sobel 3 secara default. Begitu juga `Low/High Threshold` yang hanya berlaku untuk Canny. Idealnya parameter yang tidak relevan disembunyikan di UI. Ini catatan perbaikan berikutnya.

---

## C. Thresholding

**14. Bagaimana Otsu memilih threshold secara otomatis?**
> Otsu mencoba semua T dari 0 sampai 255. Setiap T membagi piksel menjadi dua kelas. Untuk setiap T dihitung between-class variance `w0 * w1 * (mu0 - mu1)^2`. T yang menghasilkan nilai terbesar dipilih, artinya kedua kelompok dibuat sekompak mungkin dan sejauh mungkin satu sama lain. Perhitungannya cukup dari histogram (256 nilai), jadi sangat cepat.

**15. Kapan Otsu gagal?**
> Otsu mengasumsikan histogram **bimodal** (dua puncak). Otsu gagal saat:
> - histogram unimodal (objek dan background intensitasnya mirip),
> - objek sangat kecil dibanding background sehingga puncaknya tertutup,
> - pencahayaan tidak merata sehingga satu T global tidak cocok untuk seluruh citra.
>
> Untuk kasus terakhir, gunakan Adaptive.

**16. Kenapa slider Threshold tidak berpengaruh di mode Otsu atau Adaptive?**
> Slider itu hanya dipakai di mode Manual. Di Otsu, T dihitung otomatis dari histogram. Di Adaptive, T dihitung per piksel dari blok di sekitarnya.

**17. Apa bedanya Otsu dan Adaptive?**
> Otsu menghasilkan **satu T global** untuk seluruh citra. Adaptive menghitung **T berbeda untuk setiap piksel** dari weighted mean Gaussian blok 11x11 di sekitarnya, dikurangi C = 2. Adaptive cocok untuk pencahayaan tidak merata, Otsu cocok untuk citra dengan histogram yang jelas punya dua puncak.

**18. Adaptive Gaussian kok hasilnya berbintik-bintik di area yang rata?**
> Di area rata, rata-rata lokal hampir sama dengan nilai piksel itu sendiri, jadi noise kecil sudah cukup untuk membuat piksel jatuh ke hitam atau putih. Konstanta C = 2 sedikit membantu, tapi tidak cukup. Solusinya: pasang Noise Filter sebelum Thresholding, atau naikkan C (di kode saat ini C masih konstanta internal).

**19. Kenapa garis Otsu T ditampilkan di histogram Hasil? Hasil kan cuma 0 dan 255.**
> T sebenarnya dihitung dari histogram **Asli**. Histogram Hasil hanya punya dua batang (0 dan 255). Garis T di histogram Hasil berfungsi sebagai penanda titik potong, tapi secara konsep **lebih tepat ditampilkan di histogram Asli**, karena di sana terlihat T memisahkan dua puncak. Ini bisa jadi perbaikan berikutnya.

**20. Di video, apakah Otsu dihitung ulang setiap frame?**
> Ya. Kelebihannya, T menyesuaikan perubahan cahaya. Kekurangannya, kalau T naik turun antar-frame, hasilnya bisa flicker. Solusi lanjutan: menghaluskan T antar-frame, misalnya dengan moving average.

---

## D. Implementasi dan kode

**21. Library apa yang dipakai? Apakah kalian membuat algoritmanya sendiri?**
> Library utama adalah **OpenCV** (`opencv-python`) dan **NumPy**. Fungsi yang dipakai: `cv2.Canny`, `cv2.Sobel`, `cv2.filter2D` (untuk Prewitt, karena OpenCV tidak punya fungsi Prewitt), `cv2.magnitude`, `cv2.normalize`, `cv2.threshold` dengan flag `THRESH_OTSU`, dan `cv2.adaptiveThreshold`. Kontribusi kami ada di integrasinya: validasi parameter, menyatukan semuanya dalam kontrak `BaseProcessor` supaya bisa dirangkai di Pipeline, mengirim nilai Otsu T ke histogram, dan menampilkannya secara real-time di foto, video, dan kamera.

**22. Kenapa pakai OpenCV, tidak menulis algoritma dari nol?**
> OpenCV diimplementasikan dalam C++ yang sudah dioptimasi, sehingga cukup cepat untuk video dan kamera real-time. Algoritma dari nol di Python murni akan jauh lebih lambat. Pemahaman algoritmanya tetap kami tunjukkan lewat penjelasan rumus dan kernel, dan khusus Prewitt kami menulis kernel-nya sendiri.

**23. Di mana kode utamanya?**
> Di `src/engine/restoration_seg.py`: kelas `EdgeDetectionProcessor` (baris 132-164) dan `ThresholdingProcessor` (baris 167-198). Keduanya didaftarkan lewat `get_processors()` dan otomatis masuk `METHOD_REGISTRY` di `src/engine/pipeline.py`. Unit test-nya ada di `tests/test_restoration_seg.py`.

**24. Kenapa Gx dan Gy dihitung dengan `CV_32F`, bukan langsung `uint8`?**
> Gx dan Gy bisa bernilai negatif (dari terang ke gelap) dan bisa lebih besar dari 255. Kalau disimpan sebagai `uint8`, nilai negatif terpotong menjadi 0 dan edge di satu arah akan hilang. Float 32-bit menyimpan nilainya dengan benar, baru setelah magnitude dihitung hasilnya dinormalisasi ke `uint8`.

**25. Apakah hasil preview sama persis dengan hasil yang disimpan?**
> Belum tentu. Preview diproses pada resolusi kecil (maksimal 720-960 px), sedangkan export memakai resolusi asli. Parameter yang berbasis ukuran piksel tidak ikut berskala, misalnya blok Adaptive 11x11 dan ukuran kernel Sobel. Pada citra beresolusi tinggi, blok 11x11 mencakup area yang relatif jauh lebih kecil, jadi hasilnya bisa terlihat berbeda. Otsu dan Manual hampir sama karena histogram relatif tidak berubah setelah resize.

**26. Apakah urutan layer di Pipeline berpengaruh?**
> Sangat berpengaruh. Contoh:
> - Noise Filter -> Canny: edge bersih.
> - Canny -> Noise Filter: edge tipis malah jadi kabur.
> - Histogram Equalization -> Otsu: T bergeser karena distribusi intensitas sudah diratakan.
>
> Karena itu Pipeline di aplikasi dibuat sebagai layer yang urutannya bisa diatur dengan drag.

---

## E. Nama dan sumber

**27. Kenapa namanya Canny, Sobel, Prewitt, Otsu? Singkatan dari apa?**
> Bukan singkatan. Semuanya nama penemunya:
> - **Canny**: John F. Canny, "A Computational Approach to Edge Detection", IEEE TPAMI, 1986.
> - **Sobel**: Irwin Sobel (bersama Gary Feldman), Stanford AI Laboratory, dipresentasikan 1968.
> - **Prewitt**: Judith M. S. Prewitt, "Object Enhancement and Extraction", 1970.
> - **Otsu**: Nobuyuki Otsu, "A Threshold Selection Method from Gray-Level Histograms", IEEE Transactions on Systems, Man, and Cybernetics, 1979.
>
> Sumber lengkap ada di bagian 6 file materi.

**28. Apa yang membuat Canny disebut "optimal"?**
> Canny merumuskan edge detection sebagai masalah optimasi dengan tiga kriteria: **good detection** (sedikit edge yang terlewat atau palsu), **good localization** (posisi edge tepat di tempat aslinya), dan **single response** (satu edge menghasilkan satu garis, tidak dobel). Tahapan NMS dan hysteresis adalah cara memenuhi kriteria itu.

**29. Kenapa Gaussian dan Laplacian disebut begitu?**
> Diambil dari nama matematikawan. **Gaussian** dari Carl Friedrich Gauss (fungsi distribusi normal berbentuk lonceng), dipakai sebagai bobot di Adaptive Gaussian. **Laplacian** dari Pierre-Simon Laplace (operator turunan kedua).

---

## F. Pertanyaan tentang kernel lain

**30. Teman saya memakai kernel dengan -1 di sekeliling dan 9 di tengah. Itu edge detection juga?**
> Bukan. Itu kernel **Laplacian sharpening** (high-boost). Cara membedakannya, lihat jumlah seluruh angka kernel:
> - jumlah **0** (contoh: -1 di sekeliling, 8 di tengah) -> area rata menjadi 0, yang tersisa hanya edge -> **edge detection**.
> - jumlah **1** (contoh: -1 di sekeliling, 9 di tengah) -> area rata tetap, edge ditambahkan di atasnya -> **sharpening**.
>
> Di aplikasi kami, kernel jenis ini dipakai di metode **Sharpening** mode Laplacian (`[[0,-1,0],[-1,5,-1],[0,-1,0]]`, jumlah 1), bukan di Segmentation.

**31. Apa bedanya Sobel/Prewitt dengan Laplacian?**
> Sobel dan Prewitt memakai **turunan pertama** (gradient), sehingga bisa memberi arah edge (Gx dan Gy terpisah). Laplacian memakai **turunan kedua**, hanya satu kernel tanpa arah, dan edge ditandai oleh zero-crossing (perubahan tanda). Laplacian lebih sensitif terhadap noise, karena turunan kedua memperbesar noise lebih kuat.

**32. Kenapa tidak memakai operator lain seperti Roberts atau Scharr?**
> Roberts (2x2) terlalu sensitif terhadap noise karena kernel-nya sangat kecil. Scharr adalah varian Sobel 3x3 yang lebih akurat secara arah. Kami memilih Prewitt, Sobel, dan Canny karena ketiganya merupakan perbandingan klasik di materi kuliah: dari yang paling sederhana (Prewitt), yang tahan noise (Sobel), sampai yang paling lengkap (Canny).
