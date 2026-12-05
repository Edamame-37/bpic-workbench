# Catatan Revisi Tahap 1 & Integrasi Tahap 2

Dokumen ini merangkum perbaikan terhadap masukan Tahap 1 serta integrasi fitur Tahap 2 ke dalam aplikasi desktop terintegrasi.

## 1. Perbaikan General-Purpose (Masukan Tahap 1)

| Komponen | Perubahan yang Dilakukan | Penanggung Jawab |
|---|---|---|
| Data Layer (`loader.py`, `event_store.py`, `pm4py_log.py`) | Menyediakan `pm4py_log` berurutan konsisten, metadata `key_attributes`, dan ringkasan aktivitas tanpa ketergantungan hard-coded pada dataset BPIC17. | A1 |
| Panel & Analisis Tahap 1 (`ex_11_7.py`, `ex_11_22.py`, `activity_combo.py`, `exercise_11_7_panel.py`, `rework_panel.py`, `sequence_panel.py`) | Menjadikan pilihan aktivitas target dinamis/general-purpose sesuai log yang dimuat sambil tetap mempertahankan nilai default BPIC17 bila log cocok. | A1 |
| Shell GUI & Identitas Aplikasi (`main_window.py`, `navigation.py`, `about_panel.py`) | Memperbarui judul aplikasi (`Process Mining Desktop Workbench`), brand drawer (`BPIC Workbench`), dan deskripsi About agar mencerminkan dukungan log umum serta Tahap 2. | A5 |
| Stabilitas Windows (`src/main.py`, `tests/conftest.py`) | Memastikan `pm4py` diimpor sebelum `PySide6` pada Windows agar inisialisasi DLL `cvxopt.base` tidak bentrok (`0xc0000008`) saat panel Discovery/Evaluation dimuat. | A5 |

## 2. Integrasi Fitur Tahap 2 ke Aplikasi Terintegrasi (A5)

- **Navigasi & Shortcut (`src/gui/common/navigation.py`, `src/gui/main_window.py`):**
  - Menambahkan grup `PROCESS MINING` dengan rute `discovery` (`Ctrl+9`) untuk **F09 (Alpha Miner & Inductive Miner)** dan `evaluation` (`Ctrl+0`) untuk **F11–F12 (Soundness & 4 Dimensi Kualitas)**.
  - Hook untuk **F10 (`PetriNetPanel`)** disiapkan pada `_set_store`, `_on_discovery_cleared`, `_on_model_discovered`, dan `_on_discovery_failed` tanpa mengganggu branch/modul A3 yang belum di-merge.
- **Anti-Stale State Lifecycle:**
  - Pergantian dataset atau impor file gagal otomatis mereset `DiscoveryPanel` dan `EvaluationPanel`.
  - Memulai discovery baru (`model_cleared`), menemukan model baru (`model_discovered`), atau discovery gagal (`discovery_failed`) otomatis memperbarui atau membersihkan state `EvaluationPanel` dan badge sidebar.
  - Tombol global `Reset hasil analisis` membersihkan hasil discovery dan evaluasi sambil mempertahankan `EventStore` aktif.

## 3. Verifikasi Regresi

- Fitur Tahap 1 (`Dataset & Status`, `Overview`, `Outcome Kasus`, `Analisis Rework`, `Urutan Cancel-Accept`, `Penelusuran Kasus`, `Export`, `About`) tetap berjalan normal.
- Pengujian terintegrasi Tahap 2 (`tests/test_tahap2_integration.py`) memverifikasi alur `F08 -> F09 -> F11/F12` serta perilaku anti-stale state pada `MainWindow`.
