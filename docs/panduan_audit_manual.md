# Panduan Audit Manual — Process Mining Desktop Workbench (`bpic-workbench`)

Panduan ini berisi langkah-langkah **uji manual step-by-step** untuk seluruh fitur yang ada di aplikasi (Tahap 1 + Tahap 2), lengkap dengan kontrol yang diklik, shortcut, dan hasil yang diharapkan (*expected result*).

---

## 0. Persiapan Lingkungan & Menjalankan Aplikasi

1. Buka terminal PowerShell di root repository (`bpic-workbench`).
2. Aktifkan virtual environment & pastikan prasyarat terpasang:
   - Pastikan **Graphviz (`dot`)** terpasang di sistem (`dot -V`). Jika belum, jalankan:
     ```powershell
     winget install --id Graphviz.Graphviz --exact
     ```
   - Pastikan package Python terbaru terpasang (termasuk `graphviz==0.21`):
     ```powershell
     .\.venv\Scripts\Activate.ps1
     python -m pip install -r requirements.txt
     ```
3. *(Opsional)* Jalankan test otomatis terlebih dahulu untuk memastikan baseline sehat:
   ```powershell
   .\.venv\Scripts\python.exe manage.py test -q
   ```
   - **Expected:** Seluruh **240 test** lulus (`240 passed, 1 warning`). *(Jika Graphviz `dot` belum terpasang di mesin, 5 test visualisasi F10 akan gagal).*
4. Jalankan aplikasi desktop:
   ```powershell
   python manage.py run
   ```
   - **Expected:** Jendela berjudul **`Process Mining Desktop Workbench`** terbuka tanpa error DLL (`cvxopt` vs `PySide6`) dan menampilkan halaman awal **Dataset & Status**.

---

## 1. Shell GUI & Navigasi Global

1. Klik tombol menu di pojok kiri atas (atau tekan `Ctrl+B`).
   - **Expected:** Navigation drawer muncul dari kiri menutupi tinggi workspace dengan backdrop gelap di belakangnya.
2. Cek pengelompokan menu di drawer:
   - `WORKSPACE`: `Dataset & Status` (`Ctrl+1`), `Overview` (`Ctrl+2`)
   - `ANALYSES`: `Outcome Kasus` (`Ctrl+3`), `Analisis Rework` (`Ctrl+4`), `Urutan Cancel-Accept` (`Ctrl+5`)
   - `INVESTIGATION`: `Penelusuran Kasus` (`Ctrl+6`)
   - `PROCESS MINING`: `Process Discovery` (`Ctrl+9`), `Visualisasi Model` (`Ctrl+Shift+9`), `Evaluasi Model` (`Ctrl+0`)
   - `OUTPUT`: `Export` (`Ctrl+7`)
   - `SYSTEM`: `About` (`Ctrl+8 / F1`)
3. Uji menutup drawer dengan:
   - Klik tombol `Close` (ikon X) pada drawer, atau
   - Klik area backdrop gelap di luar drawer, atau
   - Tekan tombol `Escape`.
   - **Expected:** Drawer tertutup mulus.
4. Uji navigasi riwayat dengan tombol **Back / Forward** pada header (atau `Alt+Left` / `Alt+Right`).
   - **Expected:** Halaman berpindah sesuai riwayat kunjungan, breadcrumb header ikut berubah.
5. Periksa **Global Action Bar** di bagian bawah jendela (`Import XES`, `Reset`, `Rerun All`, `Export`, `About`).
   - **Expected:** Sebelum ada dataset aktif, tombol aksi analisis/export dalam kondisi nonaktif/menunggu.

---

## 2. F08 — Impor & Status Log XES (`Ctrl+1` / `Ctrl+O`)

1. Buka halaman **Dataset & Status** (`Ctrl+1`).
2. Klik **`Pilih file XES`** (atau tekan `Ctrl+O`).
3. Pilih file `.xes` atau `.xes.gz` yang valid (mis. `data/sample.xes`, `BPI Challenge 2017.xes`, atau **Sepsis Cases Event Log**).
   - **Expected:**
     - Muncul progress bar *loading* dan badge sidebar `Dataset & Status` berubah menjadi `Loading` (aplikasi tidak *freeze*).
     - Setelah selesai, status banner berubah menjadi **`Dataset berhasil dimuat.`**.
     - Kartu metrik menampilkan nama file, jumlah **Case**, **Event**, dan **Aktivitas unik**.
     - Bagian **Detail validasi** menampilkan `File`, `Case`, `Event`, dan `SHA-256` (+ peringatan jika ada, mis. timestamp *naive* atau kolom opsional tidak ada).
     - Bagian **Pemetaan atribut kunci** menampilkan `case:concept:name`, `concept:name`, `time:timestamp`, serta keterangan urutan event (`_trace_pos`).
     - Tabel **Aktivitas unik** terisi daftar aktivitas urut dari frekuensi terbanyak beserta jumlah event dan persentasenya.
4. **Uji negatif (file invalid):**
   - Coba impor file kosong (0 byte) atau file `.xes` yang rusak/tidak memiliki atribut wajib.
   - **Expected:** Aplikasi tidak crash, tampil pesan error informatif di status banner, dan seluruh ringkasan/hasil dataset lama langsung dibersihkan.
5. Muat kembali dataset valid untuk melanjutkan ke fitur berikutnya.

---

## 3. Overview (`Ctrl+2`)

1. Setelah dataset valid dimuat, aplikasi otomatis berpindah ke **Overview** (atau tekan `Ctrl+2`).
2. Periksa komponen pada halaman:
   - **KPI dataset:** total case, total event, jumlah aktivitas unik, *mean cycle time*, dan rentang timestamp + status timezone.
   - **Tabel frekuensi aktivitas:** menampilkan aktivitas dan jumlah kemunculannya.
   - **Tabel daftar case:** menampilkan case ID beserta durasinya.
3. Ketik sebagian ID case pada kolom pencarian case, pilih satu baris, lalu klik **`Buka di Case Explorer`**.
   - **Expected:** Aplikasi otomatis berpindah ke halaman **Penelusuran Kasus** (`Ctrl+6`) dan menampilkan trace lengkap case tersebut.

---

## 4. Analisis Tahap 1: Outcome Kasus — Exercise 11.7 (`Ctrl+3`)

1. Buka **Outcome Kasus** (`Ctrl+3`).
2. Periksa dropdown parameter aktivitas (`accepted`, `refused`, `cancelled`):
   - **Jika memakai BPIC17:** nilai default otomatis terisi `O_Accepted`, `O_Refused`, `O_Cancelled`.
   - **Jika memakai log umum (mis. Sepsis Log):** dropdown berisi aktivitas dari log aktif dan tidak memaksakan label BPIC17 yang tidak ada di log. Pilih aktivitas sesuai kebutuhan (atau biarkan kosong untuk menguji status `unavailable`).
3. Klik **`Jalankan Analisis`**.
   - **Expected:**
     - Tabel ringkasan menampilkan 5 hasil: `11.7 A` (total case), `11.7 B` (mean cycle time hari), `11.7 C` (contains accepted), `11.7 D` (contains refused), `11.7 E` (event terakhir menurut `_trace_pos` adalah cancelled).
     - Badge sidebar `Outcome Kasus` berubah menjadi `5/5`.
4. Klik salah satu baris (`11.7 C` / `11.7 D` / `11.7 E`), pilih satu Case ID pada tabel daftar case, lalu klik **`Buka kasus`**.
   - **Expected:** Berpindah ke **Penelusuran Kasus** untuk case terpilih.

---

## 5. Analisis Tahap 1: Analisis Rework — Exercise 11.15 & 11.18 (`Ctrl+4`)

1. Buka **Analisis Rework** (`Ctrl+4`).
2. Pilih **Aktivitas target (exact)** dari dropdown dinamis (diisi aktivitas dari log aktif) dan pastikan **Nilai lifecycle complete** (`complete`).
3. Klik **`Jalankan analisis`**.
   - **Expected:**
     - Jika log memiliki kolom `lifecycle:transition` memadai, kedua tab terisi dan badge sidebar menjadi `2/2`.
     - Jika kolom `lifecycle:transition` atau `org:resource` tidak tersedia/kosong (mis. pada log sederhana), hasil berstatus **`unavailable`** disertai penjelasan alasan (bukan angka nol palsu).
4. Periksa tab **`Repeated Complete`** (11.15):
   - Pilih satu case di tabel atas → tabel bawah menampilkan event pembukti (`lifecycle:transition == complete` minimal 2x).
5. Pindah ke tab **`Same Resource Complete`** (11.18):
   - Bandingkan hasilnya dengan tab pertama (hanya menghitung jika dikerjakan oleh `org:resource` valid yang sama).
6. Klik **`Buka di Case Explorer`**.
   - **Expected:** Membuka case tersebut di **Penelusuran Kasus** dengan event pembukti ter-highlight kuning.

---

## 6. Analisis Tahap 1: Urutan Cancel-Accept — Exercise 11.22 (`Ctrl+5`)

1. Buka **Urutan Cancel-Accept** (`Ctrl+5`).
2. Periksa dropdown **Aktivitas pertama** dan **Aktivitas berikutnya** (dinamis dari log aktif; default BPIC17 `O_Cancelled` → `O_Accepted`).
3. Klik **`Jalankan Analisis`**.
   - **Expected:**
     - Kartu metrik menampilkan **Case memenuhi (Count)**, **Populasi (Denominator)**, dan **Proporsi (Persentase)** = `count / denominator × 100%`.
     - Badge sidebar menjadi `1/1` (atau status sesuai hasil).
4. Pilih satu baris pada tabel evidence, periksa panel timeline (`i < j` berdasarkan posisi `_trace_pos`), lalu klik **`Buka di Case Explorer`**.
   - **Expected:** Membuka **Penelusuran Kasus** dan menyorot kedua event pasangan (`i` dan `j`).

---

## 7. Penelusuran Kasus / Case Explorer (`Ctrl+6`)

1. Buka **Penelusuran Kasus** (`Ctrl+6`), baik lewat tombol dari panel analisis maupun lewat menu drawer.
2. Periksa elemen yang tampil:
   - Daftar case di sebelah kiri (dapat dicari dan dipilih manual).
   - Header/breadcrumb menunjukkan Case ID aktif, jumlah event, dan durasi case.
   - Tabel trace menampilkan **seluruh event** dalam case tersebut secara utuh (tidak terfilter), lengkap dengan kolom `_trace_pos` dan `_row_id`.
   - Jika dibuka dari tombol evidence panel analisis, baris event pembukti **ter-highlight warna kuning**.

---

## 8. F09 — Process Discovery: Alpha, Heuristics & Inductive Miner (`Ctrl+9`)

1. Muat `BPIC2012_A.xes` hasil filter A.1, lalu buka **Process Discovery** (`Ctrl+9`).
2. **Uji Alpha Miner:**
   - Pada **Konfigurasi Discovery**, pilih **`Alpha Miner`**.
   - Verifikasi label: Fungsi PM4Py = `pm4py.discover_petri_net_alpha`, Parameter aktif = `default PM4Py`.
   - Pastikan checkbox subset **tidak dicentang** (jalankan pada seluruh log dulu).
   - Klik **`Jalankan Discovery`**.
   - **Expected:**
     - Status banner menampilkan loading lalu sukses beserta durasi discovery.
     - Kartu metrik menampilkan **Waktu discovery** (murni waktu eksekusi fungsi PM4Py), **Case dievaluasi**, **Event dievaluasi**, dan **Place / Transition**.
     - Tabel **Metadata Eksekusi** menampilkan algoritma, fungsi PM4Py, parameter, versi PM4Py, struktur Petri net, *initial marking*, dan *final marking*.
     - Tabel **Riwayat Eksekusi** mencatat baris hasil Alpha Miner.
     - Badge sidebar `Process Discovery` berubah menjadi `Alpha`, badge `Visualisasi Model` memicu render SVG (`Ready` jika Graphviz tersedia), dan badge `Evaluasi Model` berubah menjadi `Ready`.
3. **Uji Heuristics Miner:**
   - Ubah pilihan algoritma menjadi **`Heuristics Miner`**.
   - Verifikasi label: Fungsi PM4Py = `pm4py.discover_petri_net_heuristics`, Parameter aktif memuat `dependency_threshold=0.5`, `and_threshold=0.65`, dan `loop_two_threshold=0.5`.
   - Klik **`Jalankan Discovery`**.
   - **Expected:**
     - Hasil baru menggantikan model aktif; tabel **Riwayat Eksekusi** kini berisi hasil Alpha dan Heuristics pada log serta urutan event yang sama.
     - Metadata struktur menampilkan jumlah *place*, *visible transition*, *silent transition*, dan *arc*, beserta *initial/final marking*.
     - Badge `Process Discovery` menjadi `Heuristics`.
4. **Uji Inductive Miner:**
   - Ubah pilihan algoritma menjadi **`Inductive Miner`**.
   - Verifikasi label: Fungsi PM4Py = `pm4py.discover_petri_net_inductive`, Parameter aktif = `noise_threshold=0.0`.
   - Klik **`Jalankan Discovery`**.
   - **Expected:**
     - Hasil baru menggantikan model aktif; tabel **Riwayat Eksekusi** kini berisi 3 baris (Alpha, Heuristics, dan Inductive Miner) pada log dan urutan event yang sama.
     - Badge `Process Discovery` menjadi `Inductive`.
5. **Uji opsi Subset & Reset Model:**
   - Centang **`Gunakan subset case`**, isi angka kecil (mis. `50`), jalankan discovery → verifikasi label subset tampil di metadata.
   - Klik **`Reset Model`** → model aktif dibersihkan, badge `Process Discovery` kembali `Idle`, `Visualisasi Model` kembali `Waiting`, dan `Evaluasi Model` kembali `Waiting`.

---

## 9. F10 — Visualisasi Petri Net & Ekspor Gambar (`Ctrl+Shift+9`)

> **Prasyarat:** Runtime **Graphviz (`dot`)** harus terpasang di sistem agar rendering SVG dan ekspor PNG/SVG berjalan.

1. Setelah menjalankan **Alpha Miner** pada **Process Discovery** (`Ctrl+9`), buka halaman **Visualisasi Model** (`Ctrl+Shift+9` atau lewat menu drawer).
   - **Expected:**
     - Status banner menampilkan `… siap. Gunakan zoom, fit, atau drag untuk menelusuri model.`
     - Label `Model aktif:` menampilkan nama model (mis. `Alpha Miner (default PM4Py)`).
     - Kanvas `PetriNetGraphicsView` menampilkan *place*, *transition*, *arc*, label aktivitas, *initial marking* (place awal bertanda), dan *final marking* (double circle) secara terbaca.
     - Tombol `Zoom Out`, `Zoom In`, `Fit to View`, `Reset 100%`, dan **`Ekspor Gambar`** dalam kondisi aktif.
2. **Uji kontrol interaktif:**
   - Klik **`Zoom In`**, **`Zoom Out`**, atau gunakan **`Ctrl + scroll`** mouse, lalu cek indikator persentase zoom berubah.
   - Klik dan geser (*drag*) pada kanvas untuk memastikan *panning* berjalan lancar.
   - Klik **`Reset 100%`**, lalu **`Fit to View`** untuk memastikan model kembali pas di viewport.
3. **Uji ekspor gambar (SVG & PNG):**
   - Klik **`Ekspor Gambar`** pada header kanan atas.
   - Simpan sebagai **SVG** (`.svg`) melalui dialog penyimpanan.
   - Klik **`Ekspor Gambar`** lagi, ubah filter ke **PNG** (`.png`), lalu simpan.
   - Buka kedua file hasil ekspor di explorer/viewer.
   - **Expected:** Kedua file tidak kosong dan menampilkan Petri net lengkap beserta marking-nya.
4. **Uji ulang pada Heuristics dan Inductive Miner:**
   - Kembali ke **Process Discovery** (`Ctrl+9`), jalankan **Heuristics Miner**, lalu **Inductive Miner** (`noise_threshold=0.0`), dan buka **Visualisasi Model** untuk masing-masing hasil.
   - **Expected:** Model aktif selalu terganti tanpa visualisasi *stale*. Gunakan zoom untuk memeriksa relasi `A_APPROVED`, `A_REGISTERED`, dan `A_ACTIVATED`, serta catat apakah struktur menunjukkan paralelisme atau pengurutan parsial.
5. **Uji state kosong / error:**
   - Klik **`Reset Model`** di Discovery (atau tekan **`Reset`** di action bar bawah).
   - **Expected:** Kanvas visualisasi kembali ke *EmptyState* (`Belum ada model`), tidak menampilkan gambar model lama, dan tombol `Ekspor Gambar` serta kontrol zoom menjadi nonaktif.

---

## 10. F11 & F12 — Evaluasi Model: Soundness & 4 Dimensi Kualitas (`Ctrl+0`)

1. Jalankan **Alpha Miner** di **Process Discovery** (`Ctrl+9`), lalu buka **Evaluasi Model** (`Ctrl+0`).
2. Klik **`Evaluasi Model`**.
   - **Expected:**
     - **F11 · Correctness (Soundness):** menampilkan status chip (`Sound`, `Not Sound`, atau `N/A`) beserta teks diagnostik dari `pm4py.check_soundness(net, im, fm)`.
     - **F12 · Empat Dimensi Kualitas Model:** menampilkan nilai numerik 4 desimal (atau `N/A` + keterangan penyebab jika gagal, **tidak pernah `0` palsu**) untuk:
       - `Fitness (log_fitness)` (`pm4py.fitness_token_based_replay`)
       - `Precision` (`pm4py.precision_token_based_replay`)
       - `Generalization` (`pm4py.generalization_tbr`)
       - `Simplicity` (`pm4py.simplicity_petri_net`)
     - **Ringkasan Interpretasi Hasil:** menampilkan narasi interpretasi dinamis sesuai skor aktual.
     - Badge sidebar `Evaluasi Model` menampilkan status soundness (`Sound` / `Not Sound` / `N/A`).
3. Kembali ke **Process Discovery**, jalankan **Heuristics Miner**, lalu kembali ke **Evaluasi Model** dan klik **`Evaluasi Model`**.
   - **Expected:** Kartu detail hanya menampilkan model aktif, sedangkan kolom Alpha pada tabel perbandingan tetap tersimpan untuk dataset yang sama.
4. Ulangi discovery dan evaluasi untuk **Inductive Miner**.
5. Verifikasi tabel **Perbandingan Tiga Model** memiliki kolom `Alpha Miner`, `Heuristics Miner`, dan `Inductive Miner`, dengan baris Soundness, Fitness, Precision, Generalization, dan Simplicity.
   - Nilai metrik ditampilkan empat desimal.
   - Status gagal ditampilkan sebagai `N/A` beserta alasan, bukan `0.0000` palsu.
   - Pergantian dataset atau reset global mengosongkan seluruh rekap.
6. Bandingkan angka aktual ketiga model. Jangan memakai angka statis sebelum hasil `BPIC2012_A.xes` diverifikasi dengan skrip UAS.

---

## 11. Uji Anti-Stale State & Aksi Global

1. **Reset hasil analisis:**
   - Klik tombol **`Reset`** pada action bar bawah (atau di halaman Export).
   - **Expected:** Semua hasil Tahap 1, Case Explorer, Discovery, Visualisasi Petri Net (F10), dan Evaluasi dibersihkan, **tetapi dataset aktif (`EventStore`) tetap dipertahankan**.
2. **Jalankan ulang semua (`Ctrl+R`):**
   - Klik **`Rerun All`** pada action bar bawah (atau tekan `Ctrl+R`).
   - **Expected:** Seluruh analisis Tahap 1 (Overview, 11.7, 11.15/11.18, 11.22) dihitung ulang dari `EventStore` aktif tanpa membaca/parse ulang file XES.
3. **Ganti dataset:**
   - Buka **Dataset & Status** (`Ctrl+1`) dan muat file XES lain (atau file invalid).
   - **Expected:** Seluruh hasil lama (Tahap 1, riwayat & model Discovery, Visualisasi Petri Net, hasil Evaluasi, dan Case Explorer) bersih total sebelum dataset baru aktif.

---

## 12. Export CSV (`Ctrl+7`)

1. Pastikan ke-8 analisis Tahap 1 sudah dijalankan (badge sidebar `Export` menunjukkan **`8/8`**).
   - *(Jika masih `< 8/8`, jalankan dulu analisis Outcome Kasus, Rework, dan Urutan Cancel-Accept).*
2. Buka **Export** (`Ctrl+7`).
3. Klik **`Pilih direktori`** dan tentukan folder output (uji juga folder dengan nama mengandung spasi).
4. Klik **`Export CSV`**.
   - **Expected:**
     - Badge sidebar `Export` berubah menjadi `Saved`.
     - Terbentuk 3 file UTF-8 di folder tujuan:
       1. `summary.csv` (8 baris hasil: kode, rule, count, denominator, mean, percentage, status, notes; status `unavailable` tidak menulis count placeholder sebagai jawaban valid).
       2. `selected_cases.csv` (daftar case ID per kode analisis).
       3. `evidence.csv` (event pembukti beserta `_row_id`, posisi, timestamp, lifecycle/resource, atau pasangan event).

---

## 13. About (`Ctrl+8` / `F1`)

1. Buka **About** (`Ctrl+8` atau tekan `F1`).
2. Periksa informasi yang ditampilkan:
   - Judul aplikasi: `Process Mining Desktop Workbench`.
   - **Environment:** versi `Python`, `PM4Py`, `pandas`, `PySide6`, dan `OS`.
   - **Reproduksibilitas dataset:** nama file, ukuran (byte), `SHA-256`, jumlah `Case`, dan jumlah `Event` sesuai dengan dataset yang sedang aktif (atau `"Dataset aktif: belum ada."` jika belum impor/impor gagal).
