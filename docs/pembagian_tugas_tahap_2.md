# Pembagian Tugas Kelompok (5 Orang) — Proyek Tahap 2: Process Discovery & Evaluasi Kualitas Model

Dokumen ini membagi pekerjaan **Proyek Tahap 2 (Studi Kasus Exercise 11.10 — Sepsis Cases Event Log)** untuk **5 anggota (A1–A5)** berdasarkan instruksi proyek Tahap 2 dan melanjutkan struktur repositori `bpic-workbench` (`Python`, `PM4Py 2.7.23.13`, `PySide6`, `pytest`).

---

## 1. Ringkasan Pembagian Peran & Pemetaan Rubrik

| Anggota | Peran Utama (Tahap 2) | Fitur / Komponen | Keterkaitan Rubrik (Bobot) |
|---|---|---|---|
| **A1** | General-Purpose Data Layer & F08 | Revisi loader/EventStore Tahap 1 agar general-purpose, **F08 (Impor & Status Log XES)**, validasi atribut kunci & error handling | Revisi Tahap 1 & general-purpose (10%) + fondasi F08 |
| **A2** | Process Discovery Engine & F09 | **F09 (Alpha Miner & Inductive Miner)**, pencatatan waktu discovery, parameter, versi PM4Py, eksekusi baseline Sepsis Log | Implementasi Alpha Miner & Inductive Miner (25%) |
| **A3** | Visualisasi Petri Net & Ekspor & F10 | **F10 (Visualisasi Petri Net & Marking)** di GUI, kontrol zoom/fit, ekspor gambar PNG/SVG | Visualisasi Petri net dan marking (15%) |
| **A4** | Evaluasi Soundness, Kualitas Model & Analisis (F11–F12) | **F11 (Correctness/Soundness)**, **F12 (Fitness, Precision, Generalization, Simplicity)**, penanganan error/N/A, interpretasi hasil Sepsis Log | Pemeriksaan soundness (10%) + Empat dimensi kualitas & interpretasi (20%) |
| **A5** | Integrasi GUI, Revisi Tahap 1, QA & Koordinator Demo | Revisi UI/state Tahap 1, integrasi panel F08–F12 ke `MainWindow` & `worker`, anti-stale state, test integrasi, catatan revisi, dokumentasi & checklist video demo | Revisi Tahap 1 (10%) + Demonstrasi, pengujian & dokumentasi (20%) |

---

## 2. Detail Tugas per Anggota

### A1 — General-Purpose Data Layer & F08 (Impor dan Status Log)
**Konteks lanjutan Tahap 1:** Melanjutkan kepemilikan `loader.py`, `event_store.py`, `overview.py`, dan `dataset_panel.py`.

**Tanggung Jawab:**
1. **Revisi Tahap 1 (Data Layer):**
   - Perbaiki masukan diskusi kelas terkait impor XES / `EventStore` / `Overview`.
   - Pastikan seluruh komponen impor dan penyiapan event log bersifat **general-purpose** (tidak bergantung pada nama berkas, nilai hasil, atau nama aktivitas BPIC17 yang *hard-coded*).
   - Pastikan fitur Tahap 1 (BPIC17 / Exercise 11.7, 11.15–11.18, 11.22) tetap berjalan normal tanpa regresi.
2. **Fitur F08 — Impor dan Status Log:**
   - Sediakan pemilih file `.xes` / `.xes.gz` dari GUI (atau XES terdekompresi sesuai protokol).
   - Tampilkan ringkasan event log: jumlah *case*, jumlah *event*, jumlah/daftar aktivitas unik, dan atribut kunci (`case ID`, `activity`, `timestamp`).
   - Pastikan pemetaan kolom/atribut kunci (`case:concept:name`, `concept:name`, `time:timestamp`) valid dan konsisten urutannya untuk dipakai algoritma discovery.
   - Tampilkan pesan kesalahan yang informatif di GUI jika berkas tidak valid, korup, atau tidak memiliki atribut wajib.
3. **Pengujian (`tests/`):**
   - Unit test untuk validasi XES valid/invalid, pemetaan atribut kunci, konsistensi urutan event, dan pengujian regresi loader pada dataset umum (non-BPIC17).
4. **Bagian Presentasi Video:**
   - Menjelaskan perbaikan data layer Tahap 1 dan mendemonstrasikan **F08**: impor Sepsis Log lewat GUI, ringkasan data, dan pemetaan atribut kunci.

---

### A2 — Process Discovery Engine & F09 (Alpha Miner & Inductive Miner)
**Konteks lanjutan Tahap 1:** Melanjutkan kepemilikan modul analisis `src/core/` dan panel analisis.

**Tanggung Jawab:**
1. **Modul Core Process Discovery (`src/core/discovery.py` atau setara):**
   - Implementasikan pemanggilan fungsi discovery **PM4Py** (bukan membuat algoritma sendiri):
     - **Alpha Miner** dengan pengaturan *default*.
     - **Inductive Miner** dengan `noise_threshold = 0.0` (baseline).
   - Pastikan kedua algoritma menerima **event log yang sama, urutan event yang konsisten, dan preprocessing yang sama**.
   - Kembalikan output standar: `PetriNet` (`net`), `Marking` (`initial_marking` / `im`), `Marking` (`final_marking` / `fm`).
2. **Pencatatan Metadata Eksekusi (Protokol Eksperimen):**
   - Catat secara otomatis: jumlah *case* dan *event* yang dievaluasi, algoritma & parameter yang digunakan, versi `pm4py` (`pm4py.__version__`), serta **waktu eksekusi discovery** (murni waktu discovery, **tidak termasuk** waktu impor XES dan render visualisasi).
   - Jika suatu eksperimen pada seluruh Sepsis Log gagal/timeout, siapkan opsi subset berbasis *case* dengan label yang jelas dan pastikan subset **identik** untuk Alpha Miner maupun Inductive Miner, serta catat kendalanya.
3. **GUI Panel F09:**
   - Antarmuka untuk memilih algoritma (Alpha Miner / Inductive Miner), melihat parameter aktif, tombol jalankan discovery (satu model pada satu waktu melalui `worker` agar GUI tidak *freeze*), serta menampilkan metadata eksekusi.
   - Saat gagal, tampilkan pesan error informatif dan bersihkan/reset hasil model sebelumnya.
4. **Pengujian (`tests/`):**
   - Unit test discovery untuk Alpha Miner & Inductive Miner (mengembalikan `net`, `im`, `fm`, mencatat durasi, versi PM4Py, dan menangani kegagalan tanpa crash).
5. **Bagian Presentasi Video:**
   - Mendemonstrasikan **F09**: menjalankan Alpha Miner dan Inductive Miner secara bergantian pada Sepsis Log yang sama, serta menunjukkan parameter, waktu eksekusi, dan versi PM4Py.

---

### A3 — Visualisasi Petri Net & Ekspor Gambar (F10)
**Konteks lanjutan Tahap 1:** Melanjutkan kepemilikan komponen visual/panel tampilan hasil.

**Tanggung Jawab:**
1. **Renderer / Konverter Petri Net (`src/core/petri_net_viz.py` atau setara):**
   - Render `net`, `im`, `fm` hasil PM4Py menjadi visualisasi grafis yang **terbaca jelas** di dalam aplikasi desktop (menampilkan *place*, *transition*, *arc*, label aktivitas, dan *initial/final marking*).
   - Pastikan tata letak tidak bertumpuk parah (misalnya memanfaatkan visualizer PM4Py ke SVG/PNG resolusi tinggi atau graf interaktif di PySide6 `QGraphicsView`/SVG widget).
2. **Kontrol Interaktif & Ekspor (F10):**
   - Sediakan kontrol **Zoom In**, **Zoom Out**, **Fit to View / Reset Zoom**, dan pan/scroll agar model kompleks seperti Sepsis Log tetap bisa dibaca.
   - Sediakan tombol **Ekspor Gambar** minimal dalam format **PNG** atau **SVG** (idealnya keduanya) melalui dialog penyimpanan GUI.
   - Tangani kondisi ketika model belum dibuat atau discovery gagal (tampilkan state kosong yang jelas, nonaktifkan tombol ekspor, jangan tampilkan gambar model lama).
3. **Pengujian (`tests/`):**
   - Unit test untuk rendering Petri net ke format gambar/SVG, validasi file hasil ekspor PNG/SVG tidak kosong, dan perilaku state kosong/gagal.
4. **Bagian Presentasi Video:**
   - Mendemonstrasikan **F10**: menampilkan Petri net dan marking untuk model Alpha Miner dan Inductive Miner, menggunakan fitur zoom/fit, serta mengekspor gambar PNG/SVG.

---

### A4 — Evaluasi Correctness (F11), Kualitas Model (F12) & Interpretasi Hasil
**Konteks lanjutan Tahap 1:** Melanjutkan kepemilikan modul metrik & pelaporan analisis.

**Tanggung Jawab:**
1. **Modul Evaluasi PM4Py (`src/core/evaluation.py` atau setara):**
   - **F11 — Correctness (Soundness):**
     - Panggil `pm4py.check_soundness(net, im, fm)`.
     - **Perhatian teknis wajib:** Pada beberapa versi PM4Py, `check_soundness` mengembalikan *tuple* `(is_sound: bool, diagnostics)`. Pastikan status dibaca dari elemen boolean-nya dengan benar (`Sound` / `Not Sound`), **bukan** mengevaluasi *tuple* sebagai `True`, serta ekstrak pesan diagnostik/alasan bila tersedia.
     - Jika pemeriksaan gagal/exception, tampilkan `N/A` beserta penyebabnya.
   - **F12 — Empat Dimensi Kualitas Model (Parameter Default PM4Py):**
     - **Fitness:** `pm4py.fitness_token_based_replay(log, net, im, fm)` → tampilkan nilai `log_fitness`.
     - **Precision:** `pm4py.precision_token_based_replay(log, net, im, fm)` → tampilkan nilai `precision`.
     - **Generalization:** `pm4py.generalization_tbr(log, net, im, fm)` → tampilkan nilai `generalization`.
     - **Simplicity:** `pm4py.simplicity_petri_net(net, im, fm)` → tampilkan nilai `simplicity`.
     - **Aturan kegagalan:** Jika salah satu metrik gagal dihitung, tampilkan `N/A` beserta pesan penyebabnya—**jangan pernah mengganti kegagalan dengan nilai `0`**.
2. **Panel Evaluasi GUI (F11 & F12):**
   - Tampilkan status soundness (+ diagnostik) dan keempat metrik kualitas untuk model yang sedang aktif diproses (satu model pada satu waktu).
   - Pastikan saat model baru dijalankan atau gagal, angka evaluasi lama langsung dibersihkan (tidak *stale*).
3. **Eksperimen & Interpretasi Exercise 11.10 (Sepsis Log):**
   - Catat hasil metrik lengkap untuk Alpha Miner dan Inductive Miner pada Sepsis Log.
   - Susun narasi interpretasi makna hasil soundness, fitness, precision, generalization, dan simplicity untuk kedua model (termasuk perbandingan ringkas untuk dijelaskan di video & laporan).
4. **Pengujian (`tests/`):**
   - Unit test untuk parsing hasil `check_soundness` (tuple vs bool), ekstraksi `log_fitness`, penanganan exception menjadi `N/A` + pesan error (bukan `0`).
5. **Bagian Presentasi Video:**
   - Mendemonstrasikan **F11 & F12** dan menjelaskan makna hasil soundness serta keempat metrik kualitas untuk model Alpha Miner dan Inductive Miner pada Sepsis Log.

---

### A5 — Integrasi Shell GUI, Revisi Tahap 1, QA & Koordinator Dokumentasi/Demo
**Konteks lanjutan Tahap 1:** Melanjutkan kepemilikan `main_window.py`, `worker.py`, `navigation.py`, `status_banner.py`, `export.py`, serta dokumentasi & QA.

**Tanggung Jawab:**
1. **Revisi Tahap 1 & Integrasi Aplikasi Terintegrasi:**
   - Perbaiki masukan diskusi kelas pada shell GUI, navigasi, banner status, atau panel Tahap 1.
   - Pastikan seluruh fitur Tahap 1 dan Tahap 2 (F08–F12) berada dalam **satu aplikasi desktop terintegrasi** (tidak ada skrip terpisah yang tidak bisa dipanggil dari GUI).
   - Kelola *state lifecycle* di `MainWindow` & `worker.py`: ketika ganti log atau terjadi error pada discovery/evaluasi, reset state visualisasi dan metrik agar hasil lama tidak tampil seolah-olah hasil baru.
2. **QA & Pengujian Terintegrasi (`tests/`):**
   - Jalankan `pytest` menyeluruh (unit test + GUI integration test untuk alur F08 → F09 → F10 → F11/F12).
   - Verifikasi *clean run* dari instruksi `README.md` dan pastikan `requirements.txt` lengkap.
3. **Dokumentasi & Berkas Pendukung (Wajib Siap Jika Diminta Dosen):**
   - **Catatan Revisi Tahap 1:** rangkuman masukan kelas, perubahan yang dilakukan, dan bukti uji ulang.
   - **Konfigurasi Eksperimen & Hasil Metrik:** catatan parameter, versi PM4Py, jumlah case/event, waktu discovery, dan tabel hasil metrik Alpha Miner vs Inductive Miner.
   - **Dokumentasi Teknis & README:** petunjuk instalasi, menjalankan aplikasi, dan struktur kode.
4. **Koordinasi Video Demo & Pengumpulan Kulon:**
   - Susun *rundown* video sesuai urutan wajib instruksi (lihat Bagian 5), cek aturan *on-camera* & pakaian rapi/sopan, siapkan deskripsi YouTube (Nama lengkap, NIM seluruh anggota, URL GitHub), dan pastikan visibilitas video `Public` atau `Unlisted` serta repo GitHub dapat diakses dosen.
5. **Bagian Presentasi Video:**
   - Pembukaan, demonstrasi ringkas **perbaikan utama Tahap 1** dan bukti fitur Tahap 1 masih berfungsi, serta penutup/kesimpulan teknis.

---

## 3. Kontrak Integrasi Antar Modul (Agar Tidak Bentrok Saat Merge)

Untuk menghindari konflik dan mempercepat integrasi antar anggota, sepakati struktur data berikut di `src/core/`:

1. **Output F08 (A1 → A2, A4):**
   - `EventStore` menyediakan `pm4py_log` (objek `EventLog` PM4Py dengan urutan event yang konsisten) dan ringkasan metadata (`case_count`, `event_count`, `activity_count`, `key_attributes`).
2. **Output F09 (A2 → A3, A4, A5):**
   - `DiscoveryResult` (dataclass) berisi:
     - `algorithm: str` (`"alpha"` / `"inductive"`)
     - `parameters: dict` (mis. `{"noise_threshold": 0.0}`)
     - `pm4py_version: str`
     - `duration_seconds: float` (khusus waktu discovery)
     - `case_count: int`, `event_count: int`
     - `net: PetriNet`, `initial_marking: Marking`, `final_marking: Marking`
3. **Input F10 (A3):**
   - Menerima `(net, initial_marking, final_marking)` dari `DiscoveryResult` untuk dirender dan diekspor ke PNG/SVG.
4. **Input & Output F11–F12 (A4):**
   - Menerima `(pm4py_log, net, initial_marking, final_marking)`.
   - Mengembalikan `EvaluationResult` berisi status soundness (`"Sound" | "Not Sound" | "N/A"`), `soundness_diagnostic: str | None`, dan nilai/status/error untuk `fitness`, `precision`, `generalization`, `simplicity`.

---

## 4. Alur Kerja Git & Urutan Pengerjaan

1. **Fase 1 — Revisi Tahap 1 & Kontrak Data (Hari 1–2):**
   - **A1 & A5** menyelesaikan revisi Tahap 1 dan memastikan struktur `EventStore` general-purpose siap.
   - **A2, A3, A4** menyepakati kontrak `DiscoveryResult` & `EvaluationResult` lalu mulai pengembangan di branch masing-masing (`feat/f08-importer`, `feat/f09-discovery`, `feat/f10-petrinet-viz`, `feat/f11-f12-evaluation`, `feat/tahap2-integration`).
2. **Fase 2 — Implementasi Fitur F08–F12 & Unit Test (Hari 3–5):**
   - Masing-masing anggota menyelesaikan modul core, panel GUI, dan unit test.
   - Uji coba awal menggunakan **Sepsis Cases Event Log** (`http://tinyurl.com/SepsisLog`).
3. **Fase 3 — Integrasi, Eksperimen Sepsis Log & QA (Hari 6):**
   - Merge bertahap ke `main` dengan review silang.
   - **A2 & A4** menjalankan eksperimen final Sepsis Log (Alpha Miner default & Inductive Miner `noise_threshold=0.0`), mencatat waktu discovery & seluruh metrik.
   - **A5** menjalankan full test suite (`pytest`) dan memverifikasi tidak ada *stale state* atau fitur Tahap 1 yang rusak.
4. **Fase 4 — Dokumentasi, Rekaman Demo & Pengumpulan (Hari 7):**
   - Lengkapi catatan revisi Tahap 1, dokumentasi teknis, dan `README.md`.
   - Rekaman video *on-camera* bersama sesuai urutan wajib, upload ke YouTube (`Unlisted`/`Public`), dan kumpulkan URL di Kulon.

---

## 5. Checklist Wajib Demonstrasi Video & Pengumpulan

### Urutan Demonstrasi di Video (Wajib Aplikasi Berjalan, Bukan Slide/Screenshot)
1. **[A5 / A1]** Tunjukkan perbaikan utama Tahap 1 berdasarkan masukan kelas; perlihatkan secara ringkas bahwa fitur Tahap 1 masih berfungsi.
2. **[A1]** Impor **Sepsis Log** melalui GUI, tunjukkan ringkasan data (jumlah case, event, aktivitas, atribut kunci) dan konfigurasi/pemetaan yang digunakan.
3. **[A2 & A3]** Jalankan **Alpha Miner** dan **Inductive Miner** secara bergantian pada log yang sama; tampilkan Petri net dan marking (serta zoom/fit & ekspor PNG/SVG) untuk masing-masing model.
4. **[A4]** Jalankan pemeriksaan **soundness** dan **keempat metrik kualitas** (`fitness`, `precision`, `generalization`, `simplicity`) untuk setiap model.
5. **[A4 & A5]** Jelaskan makna hasil soundness dan keempat metrik dari tiap model yang ditampilkan.

### Syarat Administrasi & Teknis Pengumpulan
- [ ] Seluruh anggota tampil **on-camera** dengan wajah jelas dan pakaian rapi serta sopan saat menyampaikan bagiannya.
- [ ] Video diunggah ke YouTube dengan status **Public** atau **Unlisted** (bukan Private).
- [ ] Deskripsi video YouTube memuat **Nama Lengkap dan NIM seluruh 5 anggota** serta **URL repositori GitHub** yang dapat diakses dosen.
- [ ] Repositori berisi source code terintegrasi, `requirements.txt` (daftar dependency), `README.md` (petunjuk menjalankan aplikasi), catatan revisi Tahap 1, konfigurasi eksperimen, hasil metrik per model, dan dokumentasi teknis.
- [ ] URL video YouTube sudah dikumpulkan melalui **Kulon** sebelum batas waktu.
