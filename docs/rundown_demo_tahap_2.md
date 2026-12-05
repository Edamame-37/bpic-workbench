# Rundown Demo Video & Template Pengumpulan — Proyek Tahap 2

Dokumen ini menjadi panduan resmi rekaman demo video *on-camera* Proyek Tahap 2 (Studi Kasus **Exercise 11.10 — Sepsis Cases Event Log**) sesuai urutan wajib pada `docs/pembagian_tugas_tahap_2.md`.

---

## 1. Aturan Wajib Rekaman

- **Aplikasi berjalan langsung** (bukan slide PowerPoint atau screenshot statis).
- Seluruh 5 anggota (**A1–A5**) tampil **on-camera** dengan wajah terlihat jelas dan pakaian rapi/sopan saat menyampaikan bagiannya.
- Video diunggah ke **YouTube** dengan visibilitas **Public** atau **Unlisted** (bukan Private).
- URL video YouTube dikumpulkan melalui **Kulon** sebelum batas waktu.

---

## 2. Urutan Demonstrasi Wajib (`A5/A1 -> A1 -> A2 & A3 -> A4 -> A4 & A5`)

### Segmen 1 — `[A5 / A1]` Pembukaan & Perbaikan Tahap 1
1. Buka aplikasi dari root repository (`python manage.py run`).
2. Tunjukkan pembaruan shell aplikasi (*Process Mining Desktop Workbench*) dan dukungan log *general-purpose* (dropdown aktivitas dinamis di panel Tahap 1, bukan *hard-coded* BPIC17).
3. Perlihatkan secara ringkas bahwa fitur Tahap 1 (Overview, Outcome Kasus, Analisis Rework, Urutan Cancel-Accept, Case Explorer, Export CSV) masih berfungsi normal tanpa regresi.

### Segmen 2 — `[A1]` F08: Impor & Status Log XES (Sepsis Log)
1. Buka halaman **Dataset & Status** (`Ctrl+1` atau tombol menu).
2. Klik **Pilih file XES** (`Ctrl+O`) dan impor **Sepsis Cases Event Log** (`.xes` / `.xes.gz`).
3. Tunjukkan ringkasan dataset setelah validasi selesai:
   - Nama file, SHA-256, jumlah *case*, jumlah *event*, dan jumlah/daftar aktivitas unik.
   - Pemetaan atribut kunci (`case:concept:name`, `concept:name`, `time:timestamp`) dan konsistensi urutan event (`_trace_pos`).

### Segmen 3 — `[A2 & A3]` F09 & F10: Process Discovery & Visualisasi Petri Net
1. **[A2]** Buka halaman **Process Discovery** (`Ctrl+9`), pilih **Alpha Miner** (pengaturan default PM4Py), lalu jalankan discovery pada Sepsis Log. Tunjukkan parameter, versi PM4Py, jumlah case/event, dan waktu eksekusi murni discovery.
2. **[A3]** Buka panel **Visualisasi Petri Net (F10)** untuk model Alpha Miner; tunjukkan *place*, *transition*, *arc*, *initial/final marking*, kontrol **Zoom In / Zoom Out / Fit to View**, serta ekspor gambar **PNG/SVG**.
3. **[A2 & A3]** Kembali ke **Process Discovery**, pilih **Inductive Miner** (`noise_threshold = 0.0`), jalankan discovery pada log yang sama, lalu tampilkan perbandingan struktur, waktu eksekusi, serta visualisasi Petri net & ekspor gambarnya.

### Segmen 4 — `[A4]` F11 & F12: Pemeriksaan Soundness & Empat Dimensi Kualitas
1. Buka halaman **Evaluasi Model** (`Ctrl+0`) untuk model **Alpha Miner** (lalu ulangi untuk **Inductive Miner**).
2. Jalankan evaluasi dan tunjukkan:
   - **F11 (Soundness):** status `Sound` / `Not Sound` / `N/A` beserta pesan diagnostiknya.
   - **F12 (Empat Dimensi Kualitas):** nilai `Fitness` (`log_fitness`), `Precision`, `Generalization`, dan `Simplicity` (atau `N/A` + alasan jika metrik gagal, tanpa pernah diganti `0`).

### Segmen 5 — `[A4 & A5]` Interpretasi Hasil & Penutup
1. **[A4]** Jelaskan makna hasil soundness dan keempat metrik kualitas untuk model Alpha Miner vs Inductive Miner pada Sepsis Log (perbandingan trade-off fitness, precision, generalization, dan simplicity).
2. **[A5]** Tunjukkan ringkas alur *anti-stale state* (ganti model/reset membersihkan evaluasi lama) dan tutup demonstrasi dengan kesimpulan teknis tim.

---

## 3. Template Deskripsi YouTube (Wajib Diisi Lengkap)

```text
Proyek Tahap 2 — Process Discovery & Evaluasi Kualitas Model (Exercise 11.10: Sepsis Cases Event Log)
Mata Kuliah: Data Mining / Process Mining

Anggota Kelompok:
1. [Nama Lengkap A1] — [NIM A1] (Data Layer & F08 Impor XES)
2. [Nama Lengkap A2] — [NIM A2] (F09 Process Discovery: Alpha & Inductive Miner)
3. [Nama Lengkap A3] — [NIM A3] (F10 Visualisasi Petri Net & Ekspor Gambar)
4. [Nama Lengkap A4] — [NIM A4] (F11–F12 Soundness, Kualitas Model & Interpretasi)
5. [Nama Lengkap A5] — [NIM A5] (Integrasi GUI, Revisi Tahap 1, QA & Koordinator)

Repository GitHub:
https://github.com/[username-atau-org]/bpic-workbench

Timestamp Segmen:
00:00 Pembukaan & Perbaikan Tahap 1 (A5/A1)
00:00 F08 — Impor & Status Sepsis Log (A1)
00:00 F09 & F10 — Discovery & Visualisasi Petri Net (A2 & A3)
00:00 F11 & F12 — Soundness & Kualitas Model (A4)
00:00 Interpretasi Perbandingan Model & Penutup (A4 & A5)
```
