# Panduan Audit Proyek Tahap 2 — BPIC Workbench (`bpic-workbench`)

> **Cara pakai:** Kirim seluruh isi dokumen ini (atau arahkan chat baru untuk membaca `docs/panduan_audit_tahap_2.md`) ke sesi chat baru. Agent di chat baru harus **mengeksekusi pemeriksaan nyata** (membaca kode, menjalankan test, mengecek kelengkapan dokumen) dan melaporkan seluruh kekurangan secara objektif berdasarkan bukti aktual.

---

## Instruksi untuk Agent Auditor

Lakukan audit menyeluruh terhadap repositori `bpic-workbench` berdasarkan kontrak dan rubrik di `docs/pembagian_tugas_tahap_2.md`.

**Aturan Audit:**
1. Jangan mengasumsikan fitur ada atau berfungsi tanpa membaca file sumbernya dan menjalankan perintah verifikasi yang relevan.
2. Tandai setiap poin pemeriksaan dengan status:
   - `PASS` — Terimplementasi sesuai spesifikasi dan terverifikasi.
   - `PARTIAL` — Ada sebagian, namun belum lengkap atau belum terintegrasi penuh.
   - `FAIL` — Ada bug, melanggar aturan teknis, atau gagal saat diuji.
   - `MISSING` — Belum ada di repositori (misalnya branch anggota lain belum di-merge).
3. Laporkan **lokasi file & baris spesifik**, **output perintah uji**, serta **daftar perbaikan prioritas (`P0 Blocker`, `P1 Penting`, `P2 Poles`)** di akhir laporan.

---

## 1. Verifikasi Lingkungan & Baseline Test

Jalankan perintah berikut dari root repository:
```powershell
git status
git log -n 10 --oneline
.\.venv\Scripts\python.exe manage.py test -q
```

Periksa:
- [ ] Seluruh test suite (`manage.py test -q`) lulus tanpa error/crash (termasuk tidak ada konflik DLL `cvxopt` vs `PySide6` di Windows).
- [ ] `requirements.txt` mencantumkan seluruh dependency yang dibutuhkan untuk menjalankan aplikasi dari environment bersih (`pm4py`, `pandas`, `PySide6`, `pytest`, dll.).
- [ ] Aplikasi dapat dijalankan sesuai `README.md` (`python manage.py run` / `python -m src.main`).

---

## 2. Audit per Area & Rubrik (`docs/pembagian_tugas_tahap_2.md`)

### A. Revisi Tahap 1 & General-Purpose Data Layer (Bobot 10% — A1 & A5)
Periksa file: `src/core/loader.py`, `src/core/event_store.py`, `src/core/pm4py_log.py`, `src/core/ex_11_7.py`, `src/core/ex_11_22.py`, `src/gui/panels/dataset_panel.py`, `src/gui/panels/exercise_11_7_panel.py`, `src/gui/panels/rework_panel.py`, `src/gui/panels/sequence_panel.py`, `src/gui/main_window.py`, `src/gui/common/navigation.py`, `src/gui/panels/about_panel.py`.

Checklist audit:
- [ ] Apakah komponen impor & `EventStore` bebas dari ketergantungan nama file, nama aktivitas, atau nilai hasil BPIC17 yang *hard-coded*?
- [ ] Apakah fitur Tahap 1 (Exercise 11.7, 11.15–11.18, 11.22, Case Explorer, Export CSV) tetap berjalan tanpa regresi pada dataset BPIC17 maupun log umum?
- [ ] Apakah judul/identitas aplikasi di shell GUI (`MainWindow`, `NavigationSidebar`, `AboutPanel`) sudah mencerminkan aplikasi general-purpose Tahap 1 + Tahap 2?
- [ ] Apakah `docs/catatan_revisi_tahap_1.md` sudah ada dan akurat sesuai perubahan aktual?

### B. F08 — Impor dan Status Log XES (A1)
Periksa file: `src/core/loader.py`, `src/core/event_store.py`, `src/core/pm4py_log.py`, `src/gui/panels/dataset_panel.py`, `tests/test_loader.py`.

Checklist audit:
- [ ] Mendukung pemilihan file `.xes` / `.xes.gz` dari GUI.
- [ ] Menampilkan ringkasan event log: jumlah *case*, jumlah *event*, jumlah/daftar aktivitas unik, dan atribut kunci (`case:concept:name`, `concept:name`, `time:timestamp`).
- [ ] `EventStore.pm4py_log` menghasilkan `EventLog` PM4Py dengan urutan event yang konsisten untuk dipakai algoritma discovery & evaluasi.
- [ ] File invalid, korup, atau tanpa atribut wajib menampilkan pesan error yang informatif di GUI tanpa crash.

### C. F09 — Process Discovery: Alpha Miner & Inductive Miner (Bobot 25% — A2)
Periksa file: `src/core/discovery.py`, `src/gui/panels/discovery_panel.py`, `tests/test_discovery.py`, `tests/test_discovery_panel.py`.

Checklist audit:
- [ ] Menggunakan fungsi resmi **PM4Py** (bukan algoritma buatan sendiri):
  - Alpha Miner (default).
  - Inductive Miner (`noise_threshold = 0.0` sebagai baseline).
- [ ] Kedua algoritma menerima event log dan urutan event yang sama.
- [ ] Output mengembalikan `DiscoveryResult` berisi `net` (`PetriNet`), `initial_marking`, `final_marking`, `algorithm`, `parameters`, `pm4py_version`, `duration_seconds`, `case_count`, `event_count`.
- [ ] `duration_seconds` hanya mengukur waktu eksekusi discovery (tidak termasuk impor XES dan render visualisasi).
- [ ] Eksekusi berjalan di background `worker` (GUI tidak *freeze*), satu model pada satu waktu.
- [ ] Jika gagal/timeout, tersedia pesan error informatif, opsi subset berbasis *case* yang identik untuk kedua algoritma, dan state model lama dibersihkan.

### D. F10 — Visualisasi Petri Net & Ekspor Gambar (Bobot 15% — A3)
Periksa apakah modul & panel F10 sudah ada/di-merge (mis. `src/core/petri_net_viz.py`, `src/gui/panels/petri_net_panel.py`, dan hook di `src/gui/main_window.py` & `src/gui/common/navigation.py`).

Checklist audit:
- [ ] Apakah modul renderer Petri net dan panel GUI F10 sudah ada dan terhubung ke `MainWindow`? *(Catatan: per progress terakhir sebelum audit ini, A3 belum di-merge — pastikan cek status terbarunya!)*
- [ ] Menampilkan *place*, *transition*, *arc*, label aktivitas, serta *initial marking* dan *final marking* secara terbaca (tidak bertumpuk parah).
- [ ] Tersedia kontrol **Zoom In**, **Zoom Out**, **Fit to View / Reset Zoom**, dan pan/scroll.
- [ ] Tersedia tombol **Ekspor Gambar** ke **PNG** dan/atau **SVG** melalui dialog penyimpanan GUI.
- [ ] State kosong/gagal ditangani dengan jelas (tombol ekspor nonaktif, tidak menampilkan gambar model lama).

### E. F11 & F12 — Correctness (Soundness), Kualitas Model & Interpretasi (Bobot 30% — A4)
Periksa file: `src/core/evaluation.py`, `src/gui/panels/evaluation_panel.py`, `tests/test_evaluation.py`, `tests/test_evaluation_panel.py`.

Checklist audit:
- [ ] **F11 Soundness:** Memanggil `pm4py.check_soundness(net, im, fm)` dan membaca elemen boolean dari tuple `(is_sound, diagnostics)` dengan benar (tidak mengevaluasi tuple sebagai `True`), serta mengekstrak pesan diagnostik.
- [ ] **F12 Empat Dimensi Kualitas (Parameter Default PM4Py):**
  - Fitness: `pm4py.fitness_token_based_replay(log, net, im, fm)` (`log_fitness`)
  - Precision: `pm4py.precision_token_based_replay(log, net, im, fm)` (`precision`)
  - Generalization: `pm4py.generalization_tbr(log, net, im, fm)` (`generalization`)
  - Simplicity: `pm4py.simplicity_petri_net(net, im, fm)` (`simplicity`)
- [ ] **Aturan kegagalan:** Jika pemeriksaan/metrik gagal atau exception, hasil wajib `N/A` beserta pesan penyebabnya — **tidak pernah diganti `0`**.
- [ ] State evaluasi lama langsung dibersihkan saat model baru dijalankan atau discovery gagal.
- [ ] **Eksperimen Sepsis Log (Exercise 11.10):** Cek apakah hasil angka metrik aktual dan narasi interpretasi perbandingan Alpha Miner vs Inductive Miner pada Sepsis Log sudah terdokumentasi di `docs/`.

### F. Integrasi Aplikasi, QA, Dokumentasi & Kesiapan Demo (Bobot 20% bersama QA — A5)
Periksa file: `src/gui/main_window.py`, `src/gui/common/navigation.py`, `src/gui/worker.py`, `tests/test_tahap2_integration.py`, `README.md`, `docs/qa_a5.md`, `docs/catatan_revisi_tahap_1.md`, `docs/pembagian_kontribusi.md`.

Checklist audit:
- [ ] Seluruh fitur Tahap 1 dan Tahap 2 (F08–F12) berada dalam **satu aplikasi desktop terintegrasi** (dapat diakses dari navigation drawer dan shortcut).
- [ ] *Anti-stale state* bekerja penuh: ganti dataset, file invalid, tombol reset, discovery baru, dan discovery gagal membersihkan hasil visualisasi (F10) dan evaluasi (F11–F12) lama.
- [ ] **Berkas wajib pengumpulan di repo:**
  - [ ] `README.md` (petunjuk instalasi, menjalankan aplikasi, alur Tahap 1 & Tahap 2)
  - [ ] `requirements.txt` (lengkap & teruji)
  - [ ] Catatan Revisi Tahap 1 (`docs/catatan_revisi_tahap_1.md`)
  - [ ] Konfigurasi eksperimen & tabel hasil metrik Sepsis Log per model (Alpha Miner vs Inductive Miner)
  - [ ] Dokumentasi teknis / QA (`docs/qa_a5.md`)
  - [ ] Rundown demo video sesuai urutan wajib (`A5/A1 -> A1 -> A2 & A3 -> A4 -> A4 & A5`) dan template deskripsi YouTube (Nama lengkap, NIM seluruh 5 anggota, URL GitHub).

---

## 3. Format Laporan yang Diharapkan dari Chat Baru

Sajikan hasil audit dalam format berikut:
1. **Ringkasan Status per Fitur/Anggota** (tabel `Area | Pemilik | Status | Catatan Singkat`).
2. **Hasil Verifikasi Test & Clean Run** (jumlah passed/failed/skipped dari `manage.py test -q` dan cek `README.md` / `requirements.txt`).
3. **Daftar Kekurangan & Temuan** dikelompokkan menjadi:
   - **P0 (Blocker Pengumpulan/Rubrik)** — wajib beres sebelum rekaman/submit.
   - **P1 (Penting)** — memengaruhi kelengkapan dokumentasi, UX, atau ketahanan error.
   - **P2 (Polesan)** — opsional jika waktu cukup.
4. **Rencana Aksi Konkret** (siapa mengerjakan apa sebelum rekaman video demo).
