# AUDIT, PANDUAN LENGKAP & KUNCI METODOLOGI

## UAS PRAKTIK PENAMBANGAN DATA — BPI CHALLENGE 2012

*Python · PM4Py · GUI Desktop · Pembagian 5 Anggota*

| **PARAMETER** | **KETERANGAN** |
| --- | --- |
| Mata Kuliah | Penambangan Data ( `MIK1624714` ) — S1 Informatika FSM UNDIP |
| Hari / Tanggal | Rabu, 16 Desember 2026 ( `08.00 – 23.59 WIB` ) |
| Dataset Wajib UAS | **BPI Challenge 2012** ( `BPI_Challenge_2012.xes` / `.xes.gz` ) |
| Sublog Turunan Wajib | `BPIC2012_A.xes` (disimpan dari hasil Soal A.1, dipakai kembali di Soal A.5, B, dan C) |

> **CATATAN**
>
> Dokumen ini memuat audit kesiapan aplikasi **bpic-workbench**, panduan pengerjaan Soal A, B, dan C, skrip verifikasi kunci jawaban PM4Py, serta pembagian tugas untuk 5 anggota.

## 1. Pemetaan Struktur Soal & Bobot Nilai (Total 100%)

| **Bagian** | **Topik Utama** | **Input Log** | **Cakupan Tugas & Analisis** | **Bobot** |
| --- | --- | --- | --- | --- |
| **A** | **Event Log Filtering & Analysis** | Log Asli (No. 1–4, 6, 7) & `BPIC2012_A.xes` (No. 5) | 7 fungsi filtering + tampilkan *(case, event, aktivitas unik, process variant, data tabel)* + simpan `BPIC2012_A.xes` + jawab 7 analisis lisan dengan bukti di aplikasi | **45%** |
| **B** | **Process Model Discovery** | `BPIC2012_A.xes` | Discovery & visualisasi Petri Net (*initial & final marking*) untuk **Alpha Miner**, **Heuristics Miner**, dan **Inductive Miner** + analisis struktur & relasi `A_APPROVED` , `A_REGISTERED` , `A_ACTIVATED` | **30%** |
| **C** | **Process Model Quality Evaluation** | `BPIC2012_A.xes` | Cek **Soundness** + 4 dimensi kualitas (**Fitness, Precision, Generalization, Simplicity**) ke dalam tabel perbandingan 3 algoritma + analisis kelebihan/kekurangan & model terbaik | **25%** |

## 2. Hasil Audit Kesiapan Aplikasi ( `bpic-workbench` ) Terhadap Soal UAS

> **PENTING**
>
> Soal meminta demonstrasi dilakukan **secara langsung melalui aplikasi process mining hasil proyek kelompok**. Hasil audit kode `bpic-workbench` saat ini menunjukkan fondasi *Discovery, Visualisasi Petri Net, dan Evaluasi Kualitas* sudah sangat kuat, **tetapi ada beberapa fitur khusus UAS yang BELUM ADA di GUI saat ini** dan wajib ditambahkan/disiapkan sebelum rekaman/demo!

### A. Tabel Gap Analysis (Fitur Saat Ini vs Kebutuhan UAS)

| **Kebutuhan Soal UAS** | **Status di** `bpic-workbench` **Saat Ini** | **Tindakan yang Diperlukan** |
| --- | --- | --- |
| Impor `.xes` / `.xes.gz` & hitung jumlah *case*, *event*, *aktivitas unik* | **SUDAH ADA** ( `Dataset & Status` & `Overview` ) | Siap dipakai. |
| Hitung & tampilkan jumlah **Process Variant** | **BELUM ADA** di GUI | Tambahkan penghitung jumlah variant unik (urutan `concept:name` per trace) pada ringkasan log/hasil filter. |
| **7 Fungsi Filtering (A.1 – A.7)** + tabel data event log hasil filter + jawaban bukti analisis | **BELUM ADA** panel filtering umum | Tambahkan panel `Event Log Filtering` yang memuat 7 mode filter sesuai Soal A.1–A.7 terhadap log aktif tanpa merusak log asli. |
| Simpan sublog hasil filter A.1 ke `BPIC2012_A.xes` | **BELUM ADA** tombol simpan XES | Tambahkan tombol ekspor sublog menggunakan `pm4py.write_xes(sublog, "BPIC2012_A.xes")` . |
| **Alpha Miner** & **Inductive Miner** (default PM4Py) | **SUDAH ADA** ( `src/core/discovery.py` ) | Siap dipakai ( `noise_threshold=0.0` pada aplikasi sudah sama persis dengan default PM4Py `2.7.23.13` ). |
| **Heuristics Miner** ( `pm4py.discover_petri_net_heuristics` ) | **BELUM ADA** di dropdown Discovery | Tambahkan konstanta `HEURISTICS = "heuristics"` di `discovery.py` & `discovery_panel.py` yang memanggil `pm4py.discover_petri_net_heuristics(log, **keys)` . |

| **Kebutuhan Soal UAS** | **Status di** `bpic-workbench` **Saat Ini** | **Tindakan yang Diperlukan** |
| --- | --- | --- |
| Visualisasi Petri Net + *Initial/Final Marking* + Hitungan `place`, `visible transition`, `silent transition`, `arc` | **SUDAH ADA LENGKAP** (`discovery_panel.py` & `petri_net_panel.py`) | Siap dipakai (pastikan Graphviz `dot -V` aktif). |
| Evaluasi **Soundness + 4 Metrik Kualitas** + status `Not Sound` / `N/A` beserta alasan | **SUDAH ADA LENGKAP** (`src/core/evaluation.py` & `evaluation_panel.py`) | Siap dipakai. |
| **Tabel Perbandingan Evaluasi 3 Algoritma** berdampingan (Format Soal C) | **PARSIAL** (saat ini baru tampil 1 model aktif) | Tambahkan tabel rekap perbandingan 3 kolom (`Alpha Miner` \| `Heuristics Miner` \| `Inductive Miner`) di `evaluation_panel.py`. |

### B. Empat Jebakan Teknis Fatal yang Wajib Dihindari!

> **PERINGATAN**
>
> Keempat detail di bawah ini adalah jebakan paling sering menyebabkan angka jawaban salah pada dataset **BPI Challenge 2012**:

1. **Jebakan #1 — Atribut** `AMOUNT_REQ` **Berada di Level Trace (** `<trace>` **), Bukan Event (** `<event>` **)!**

    - Pada file XES `BPI Challenge 2012` , nominal pinjaman `AMOUNT_REQ` disimpan di `trace.attributes["AMOUNT_REQ"]` (atau kolom `case:AMOUNT_REQ` pada DataFrame konversi PM4Py), **bukan** di dalam objek `event` .

    - Di `src/core/loader.py` saat ini (baris 109–147), loader baru menyalin `case:concept:name` dari `trace.attributes` . Pastikan `trace.attributes` lainnya (seperti `AMOUNT_REQ` dan `REG_DATE` ) ikut disimpan, dan **wajib dikonversi ke angka (** `float` **/** `int` **)** saat menguji syarat `10000 <= AMOUNT_REQ <= 20000` (jangan dibandingkan sebagai teks/string karena `"150000"` secara abjad berada di antara `"10000"` dan `"20000"` !).

2. **Jebakan #2 — Konversi** `UTC` **Menggeser Bulan pada Soal A.6 (November 2011 Zona Waktu Asli)!**

    - Soal A.6 secara tegas menulis: *"berdasarkan timestamp event pertama dan* <strong><em>zona waktu asli</em></strong>*"*.

    - File `BPI Challenge 2012` berasal dari Belanda dengan zona waktu `+01:00` **(CET)** di bulan November (dan `+02:00` CEST di bulan Oktober).

    - Di `src/core/loader.py` baris 91 saat ini, `pd.to_datetime(..., utc=True)` mengubah seluruh jam ke UTC ( `+00:00` ). Akibatnya, case yang dimulai `1 November 2011 pukul 00:30:00+01:00` jika diubah ke UTC akan mundur menjadi `31 Oktober 2011 pukul 23:30:00+00:00` (salah terbuang ke bulan Oktober!).

    - **Aturan Wajib A.6:** Cek `.year == 2011` dan `.month == 11` (serta event setelah November 2011: `year > 2011` atau `(year == 2011 and month == 12)` ) **langsung dari timestamp zona waktu asli XES (** `trace[0]["time:timestamp"]` **) sebelum diubah ke UTC!**

3. **Jebakan #3 — Jangan Memakai** `pm4py.filter_time_range` **Mode Default untuk Soal A.6!**

    - `pm4py.filter_time_range(..., mode="events")` akan memotong/menghapus event bulan Desember dari case yang mulai di bulan November (melanggar perintah *"mempertahankan semua event pada case tersebut"* dan membuat jawaban *"berapa case memiliki event setelah November 2011"* selalu 0!).

    - Mode `"traces_contained"` juga membuang case yang menyeberang ke Desember, dan `"traces_intersecting"` ikut mengambil case yang mulai di Oktober.

    - **Cara yang 100% benar:** Ambil seluruh `trace` secara utuh apabila `trace[0]["time:timestamp"]` (event pertama) berada di bulan November 2011 pada zona waktu aslinya.

4. **Jebakan #4 — Independensi Filter & Larangan Menimpa** `BPIC2012_A.xes` **!**

    - Filter **No. 1, 2, 3, 4, 6, dan 7** semuanya wajib dijalankan dari **Event Log Asli (** `BPI_Challenge_2012.xes` **)**, bukan berantai dari hasil filter sebelumnya!

    - Hanya **No. 5** (serta **Soal B** dan **Soal C**) yang menggunakan `BPIC2012_A.xes` (hasil simpanan No. 1).

    - Jangan pernah menimpa `BPIC2012_A.xes` saat mendemonstrasikan nomor 2–7.

## 3. Memahami Dataset BPI Challenge 2012 (Konteks Domain Bisnis)

Sebelum menjawab soal analisis secara lisan di depan dosen, pahami struktur **BPI Challenge 2012**:

- Dataset nyata proses pengajuan kredit (*personal loan / overdraft*) di bank Belanda (Oktober 2011 – Maret 2012), terdiri dari **13.087 case**, **262.200 event**, dan **24 aktivitas unik** (dengan **36 kombinasi** `aktivitas + lifecycle` ).

- Memiliki atribut level-case: `concept:name` (ID kasus), `AMOUNT_REQ` (jumlah uang pinjaman yang diminta dalam Euro), dan `REG_DATE` (waktu registrasi).

- Tiga kelompok awalan nama aktivitas:

    1. `A_*` **(**<strong><em>Application states</em></strong> **— 10 aktivitas)**: Status resmi pengajuan kredit ( `A_SUBMITTED` , `A_PARTLYSUBMITTED` , `A_PREACCEPTED` , `A_ACCEPTED` , `A_FINALIZED` , `A_APPROVED` , `A_REGISTERED` , `A_ACTIVATED` , `A_CANCELLED` , `A_DECLINED` ). Seluruh aktivitas `A_*` **hanya memiliki lifecycle** `COMPLETE` .

    2. `O_*` **(**<strong><em>Offer states</em></strong> **— 7 aktivitas)**: Status surat tawaran kredit ( `O_SELECTED` , `O_CREATED` , `O_SENT` , `O_SENT_BACK` , `O_ACCEPTED` , `O_CANCELLED` , `O_DECLINED` ). Seluruh aktivitas `O_*` juga **hanya memiliki lifecycle** `COMPLETE` .

    3. `W_*` **(**<strong><em>Work items</em></strong> **— 7 aktivitas)**: Pekerjaan manual pegawai bank ( `W_Afhandelen leads` , `W_Completeren aanvraag` , `W_Nabellen offertes` , `W_Valideren aanvraag` , `W_Nabellen incomplete dossiers` , `W_Wijzigen contractgegevens` , `W_Beoordelen fraude` ). Aktivitas `W_*` memiliki tahapan lifecycle `SCHEDULE` , `START` , dan `COMPLETE` .

## 4. Panduan Lengkap Pengerjaan & Jawaban per Nomor Soal

> **CATATAN**
>
> Untuk **setiap** nomor pada Soal A (1 s.d. 7), pastikan layar aplikasi selalu menunjukkan **5 informasi wajib** sebelum menjawab pertanyaan analisis:
>
> 1. **Jumlah Case**
>
> 2. **Jumlah Event**
>
> 3. **Jumlah Aktivitas Unik**
>
> 4. **Jumlah Process Variant**
>
> 5. **Tabel Data Event Log hasil filtering**

### Bagian A — Event Log Filtering and Analysis (Bobot 45%)

#### Soal A.1 — Activity Filtering ( `A_*` & Simpan `BPIC2012_A.xes` )

- **Sumber Log:** Event log asli ( `BPI_Challenge_2012.xes` ).

- **Aturan Filter:** Pertahankan hanya **event** yang `concept:name` -nya berawalan `"A_"` ( `level="event"` ). Trace yang masih memiliki *≥ 1* event dipertahankan, lalu simpan sublog hasil filter menjadi `BPIC2012_A.xes` menggunakan `pm4py.write_xes` .

- **Pertanyaan Analisis:** *Berapa jumlah pengajuan yang dibatalkan (* `A_CANCELLED` *)?*

- **Metode & Jawaban Analisis:**

    - Karena setiap pengajuan ( `case` ) di BPI 2012 selalu diawali `A_SUBMITTED` , seluruh 13.087 case tetap bertahan pada `BPIC2012_A.xes` , sedangkan aktivitas unik menyusut menjadi tepat **10 aktivitas** `A_*` .

    - `A_CANCELLED` adalah status akhir pembatalan pengajuan (muncul paling banyak 1 kali per case).

    - **Rumus Jawaban:** Hitung jumlah case unik pada `BPIC2012_A.xes` yang mengandung event `A_CANCELLED` (nilainya sama persis dengan jumlah frekuensi event `A_CANCELLED` di tabel frekuensi aktivitas sublog A.1!).

    - **Cara Menunjukkan Bukti di Aplikasi:** Tunjuk angka `A_CANCELLED` pada tabel frekuensi aktivitas hasil filter A.1 (atau filter bukti case `A_CANCELLED` ) dan sebutkan angkanya secara lisan.

#### Soal A.2 — Lifecycle Filtering ( `COMPLETE` )

- **Sumber Log:** Event log asli ( `BPI_Challenge_2012.xes` ) — *reset dulu dari A.1 ke log asli!*

- **Aturan Filter:** Pertahankan hanya **event** dengan `lifecycle:transition == "COMPLETE"` (pencocokan *case-insensitive* / nilai `"COMPLETE"` pada XES BPI 2012).

- **Pertanyaan Analisis:** *Aktivitas apa yang tidak lagi muncul setelah filtering?*

- **Metode & Jawaban Analisis:**

    - Bandingkan himpunan aktivitas unik pada log asli (*S*<sub>asli</sub>) dengan himpunan aktivitas unik setelah difilter `COMPLETE` (*S*<sub>complete</sub>): *Aktivitas Hilang = S*<sub>asli</sub> ∖ *S*<sub>complete</sub>

    - **Penjelasan Konsep Bisnis:** Seluruh aktivitas `A_*` dan `O_*` hanya dicatat saat `COMPLETE` , sehingga tidak ada yang hilang. Sebaliknya, pada aktivitas kerja staf ( `W_*` ), aktivitas yang di dalam log **hanya pernah dijadwalkan (** `SCHEDULE` **) atau dimulai (** `START` **) tetapi tidak pernah memiliki event** `COMPLETE` (pada log BPI 2012 perlu dicek terhadap `W_Wijzigen contractgegevens` / `W_Beoordelen fraude` dari output selisih himpunan di aplikasi) otomatis lenyap setelah disaring hanya `COMPLETE` .

    - **Cara Menunjukkan Bukti di Aplikasi:** Perlihatkan bahwa angka kartu **Aktivitas Unik** berkurang dibanding log asli, lalu tunjukkan nama aktivitas yang hilang pada panel hasil analisis filter A.2.

#### Soal A.3 — Case Attribute Filtering ( `10.000 <= AMOUNT_REQ <= 20.000` , Inklusif)

- **Sumber Log:** Event log asli ( `BPI_Challenge_2012.xes` ).

- **Aturan Filter:** Ambil seluruh **case utuh** (semua event di dalamnya dipertahankan) yang memiliki atribut trace `AMOUNT_REQ` bernilai numerik `10000 <= float(AMOUNT_REQ) <= 20000` (batas `10.000` dan `20.000` **ikut masuk / inklusif**).

- **Pertanyaan Analisis:** *Berapa persentase pengajuan yang disetujui (* `A_APPROVED` *) pada kelompok ini?*

- **Metode & Jawaban Analisis:**

    - Hitung berapa case di dalam sublog hasil filter A.3 yang mengandung minimal satu event `A_APPROVED` (*N*<sub>approved</sub>), dibagi total case hasil filter A.3 (*N*<sub>kelompok</sub>): *Persentase A_APPROVED = (N*<sub>approved</sub>*) / (N*<sub>kelompok</sub>) *× 100%*

    - **Cara Menunjukkan Bukti di Aplikasi:** Tunjukkan total `Case` hasil filter A.3 sebagai penyebut (*denominator*), jumlah case yang mengandung `A_APPROVED` sebagai pembilang, dan sebutkan nilai persentasenya (misal 2 desimal).

#### Soal A.4 — Case Activity Filtering (Case Mengandung `A_APPROVED` , Pertahankan Semua Event)

- **Sumber Log:** Event log asli ( `BPI_Challenge_2012.xes` ) — **WAJIB log asli** karena kita perlu mengecek keberadaan `O_ACCEPTED` !

- **Aturan Filter:** Ambil seluruh **case** yang di dalam trace-nya terdapat minimal 1 event `A_APPROVED` , dengan **mempertahankan seluruh event (** `A_*` **,** `O_*` **,** `W_*` **)** milik case tersebut ( `pm4py.filter_event_attribute_values(log, "concept:name", ["A_APPROVED"], level="case", retain=True)` ).

- **Pertanyaan Analisis:** *Berapa case yang tidak mengandung* `O_ACCEPTED` *? Sebutkan case ID-nya.*

- **Metode & Jawaban Analisis:**

    - Dari seluruh case yang disetujui ( `A_APPROVED` ), periksa setiap trace apakah memiliki minimal satu event `concept:name == "O_ACCEPTED"` .

    - Secara aturan bisnis bank, persetujuan kredit ( `A_APPROVED` ) seharusnya mensyaratkan adanya tawaran yang diterima nasabah ( `O_ACCEPTED` ). Jika hasilnya `0` case, sebutkan tegas bahwa **0 case (seluruh pengajuan yang** `A_APPROVED` **terbukti selalu mengandung** `O_ACCEPTED` **)**; jika ditemukan case anomali (mis. *k* case), sebutkan jumlahnya beserta nomor `case:concept:name` **(Case ID)**-nya satu per satu dan buka salah satunya di *Case Explorer* sebagai bukti langsung!

#### Soal A.5 — Start dan End Activity Filtering (Pada `BPIC2012_A.xes` )

- **Sumber Log:** `BPIC2012_A.xes` *(sublog hasil simpanan Soal A.1 — satu-satunya nomor di Bagian A yang TIDAK memakai log asli!)*.

- **Aturan Filter:**

    1. Muat `BPIC2012_A.xes` .

    2. Saring case yang **event pertamanya** adalah `A_SUBMITTED` ( `filter_start_activities` ) **DAN event terakhirnya** adalah `A_DECLINED` ( `filter_end_activities` ).

- **Pertanyaan Analisis:** *Berapa jumlah case yang mengandung* `A_PREACCEPTED` *?*

- **Metode & Jawaban Analisis:**

    - Di antara semua pengajuan yang berakhir ditolak ( `A_DECLINED` ), sebagian besar ditolak langsung secara otomatis setelah `A_PARTLYSUBMITTED` (tanpa pernah di-*pre-accept*), sedangkan sebagian lagi sempat lolos tahap awal ( `A_PREACCEPTED` ) sebelum akhirnya ditolak kemudian.

    - Hitung jumlah case unik pada hasil filter A.5 yang memiliki event `A_PREACCEPTED` .

    - **Cara Menunjukkan Bukti di Aplikasi:** Tunjukkan angka frekuensi case/event `A_PREACCEPTED` pada hasil filter A.5 (di `BPIC2012_A.xes` , `A_PREACCEPTED` muncul maksimal 1× per case sehingga jumlah case = jumlah event `A_PREACCEPTED` pada sublog tersebut).

#### Soal A.6 — Time Filtering (Case Dimulai November 2011 pada Zona Waktu Asli)

- **Sumber Log:** Event log asli ( `BPI_Challenge_2012.xes` ).

- **Aturan Filter:**

    - Ambil timestamp event pertama dari masing-masing case ( `ts_start = trace[0]["time:timestamp"]` ) dalam **zona waktu aslinya** (tanpa konversi ke UTC).

    - Pilih seluruh case dengan `ts_start.year == 2011` dan `ts_start.month == 11` , lalu **pertahankan seluruh event** di dalam case tersebut dari awal sampai selesai.

- **Pertanyaan Analisis:** *Berapa case yang memiliki event setelah November 2011?*

- **Metode & Jawaban Analisis:**

    - Dari kumpulan case yang dimulai pada November 2011 tersebut, periksa berapa case yang memiliki minimal 1 event dengan timestamp (zona waktu asli) **setelah 30 November 2011 pukul 23:59:59** — yaitu `(ts.year == 2011 and ts.month == 12) or (ts.year > 2011)` .

    - Ini merepresentasikan pengajuan kredit akhir/pertengahan November 2011 yang proses tindak lanjutnya (*follow-up* tawaran atau validasi dokumen) masih berjalan menyeberang ke bulan Desember 2011 atau awal 2012.

    - **Cara Menunjukkan Bukti di Aplikasi:** Tunjukkan rentang waktu maksimum hasil filter (yang melewati `2011-11-30` ), jumlah case yang melintasi bulan November 2011, dan buka 1 contoh case-nya di *Case Explorer* untuk memperlihatkan event awalnya di `2011-11-...` dan event akhirnya di `2011-12-...` !

#### Soal A.7 — Variant Filtering (Top 5 Process Variants Tertinggi)

- **Sumber Log:** Event log asli ( `BPI_Challenge_2012.xes` ).

- **Aturan Filter:** Hitung frekuensi setiap *process variant* (urutan tuple aktivitas `concept:name` dari awal hingga akhir trace), ambil **5 process variant dengan jumlah case terbanyak** ( `pm4py.filter_variants_top_k(log, k=5)` ).

- **Pertanyaan Analisis:** *Berapa persentase case yang ditolak (* `A_DECLINED` *) pada hasil filtering?*

- **Metode & Jawaban Analisis:**

    - Rumus: *Persentase A_DECLINED = (Jumlah case pada hasil Top-5 Variant yang mengandung A_DECLINED) / (Total case pada hasil Top-5 Variant) × 100%*

    - **Penjelasan Konsep Bisnis:** Pada BPI 2012, kasus yang disetujui melalui banyak langkah telepon dan validasi berulang ( `W_*` ) sehingga pecah menjadi ribuan variasi unik berfrekuensi kecil. Sebaliknya, kasus yang **ditolak cepat di awal** memiliki jejak yang sangat pendek dan seragam (misalnya `A_SUBMITTED → A_PARTLYSUBMITTED → A_DECLINED` ), sehingga mendominasi 5 varian teratas!

### Bagian B — Process Model Discovery pada `BPIC2012_A.xes` (Bobot 30%)

1. **Persiapan Input:** Muat kembali file `BPIC2012_A.xes` (sublog hasil Soal A.1 yang hanya memuat 10 aktivitas `A_*` ).

2. **Parameter Default PM4Py (** `v2.7.23.13` **) yang Digunakan & Disampaikan Lisan:**

    - **Alpha Miner:** `pm4py.discover_petri_net_alpha(log)` — parameter default penuh (tanpa threshold).

    - **Heuristics Miner:** `pm4py.discover_petri_net_heuristics(log)` — parameter default penuh ( `dependency_threshold=0.5` , `and_threshold=0.65` , `loop_two_threshold=0.5` ).

    - **Inductive Miner:** `pm4py.discover_petri_net_inductive(log)` — parameter default penuh ( `noise_threshold=0.0` , `multi_processing=False` , `disable_fallthroughs=False` ).

3. **Poin Analisis B.1 — Perbandingan Struktur Ketiga Petri Net:** Catat dan bandingkan 4 komponen struktur dari tabel Metadata Eksekusi aplikasi untuk ketiga algoritma:

    - `Visible Transition` : Ketiga algoritma sama-sama menghasilkan tepat **10 visible transition** (karena ke-10 aktivitas unik `A_*` di `BPIC2012_A.xes` seluruhnya dipertahankan tanpa pembuangan noise).

    - `Silent Transition` **(**<strong><em>τ</em></strong>**)**:

        - **Alpha Miner**: selalu `0` **silent transition** (keterbatasan desain Alpha Miner klasik yang tidak mengenal transisi tak berlabel).

        - **Heuristics Miner**: menghasilkan **transisi** <strong><em>silent</em></strong> tambahan saat konversi *Heuristics Net* ke *Petri Net* untuk merangkai gerbang *split/join* kompleks.

        - **Inductive Miner**: menghasilkan **transisi** <strong><em>silent</em></strong> terstruktur untuk memfasilitasi jalur *skip* (melewati tahap persetujuan ketika pengajuan langsung `A_DECLINED` / `A_CANCELLED` ) serta pembuka/penutup blok paralel (*AND-split / AND-join*).

    - `Place` **&** `Arc` : Alpha Miner memiliki jumlah *place* dan *arc* paling sedikit/kompak; Heuristics Miner dan Inductive Miner memiliki *place* dan *arc* lebih banyak seiring adanya *silent transitions* pengatur kontrol alur.

4. **Poin Analisis B.2 — Hubungan Aktivitas** `A_APPROVED` **,** `A_REGISTERED` **, dan** `A_ACTIVATED` **:**

    - **Fakta Empiris pada Data** `BPIC2012_A.xes` **:** Ketika pengajuan kredit disetujui di tahap akhir (setelah `A_FINALIZED` ), ketiga aktivitas penutup `A_APPROVED` , `A_REGISTERED` , dan `A_ACTIVATED` dapat terekam dalam **berbagai urutan permutasi** di dalam log (ketiganya memiliki relasi saling mengikuti dua arah / konkuren).

    - **Representasi pada Masing-Masing Model Petri Net (Tunjukkan sambil Zoom In ke area kanan diagram!):**

        - **Pada Inductive Miner:** Ketiganya direpresentasikan secara sangat jelas sebagai **hubungan PARALEL (**<strong><em>AND-split</em></strong> **diikuti** <strong><em>AND-join</em></strong>**)** menggunakan transisi *silent* pembuka yang memecah token ke **3 cabang paralel** ( `A_APPROVED` , `A_REGISTERED` , `A_ACTIVATED` ), lalu ketiganya disinkronkan kembali oleh *AND-join* sebelum menuju *final marking*. Artinya ketiga aktivitas wajib dieksekusi semuanya tepat satu kali, namun boleh dalam urutan mana pun.

        - **Pada Alpha Miner:** Alpha Miner juga mendeteksi hubungan paralel (*a* ∥ *b*) di antara ketiganya sehingga ketiganya diletakkan pada **jalur bercabang/paralel** (bukan satu garis lurus sekuensial tunggal), namun interaksi *place* dengan aktivitas pembatalan/penolakan di sekitarnya sering menciptakan koneksi *non-free-choice* atau struktur yang kurang bersih dibanding blok pohon Inductive Miner.

        - **Pada Heuristics Miner:** Bergantung pada skor *dependency measure* (*≥ 0.5*) dan `and_threshold=0.65` antar ketiga aktivitas tersebut saat konversi ke Petri Net, tunjukkan langsung pada visualisasi apakah ketiganya dipecah menjadi gerbang **paralel (**<strong><em>AND-split/join</em></strong>**)** melalui transisi *silent* pembantu atau terdapat pengurutan parsial akibat ambang *dependency*.

### Bagian C — Process Model Quality Evaluation pada `BPIC2012_A.xes` (Bobot 25%)

1. **Format Tabel Perbandingan Wajib:** Pastikan menampilkan seluruh angka hasil `BPIC2012_A.xes` dalam tabel 3 kolom sesuai soal:

| **Parameter** | **Alpha Miner** | **Heuristics Miner** | **Inductive Miner** |
| --- | --- | --- | --- |
| **Soundness** | *(Sound / Not Sound + ket.)* | *(Sound / Not Sound + ket.)* | **Sound** |
| **Fitness** | *(0.xxxx)* | *(0.xxxx)* | **1.0000** |
| **Precision** | *(0.xxxx)* | *(0.xxxx)* | *(0.xxxx)* |
| **Generalization** | *(0.xxxx)* | *(0.xxxx)* | *(0.xxxx)* |
| **Simplicity** | *(0.xxxx)* | *(0.xxxx)* | *(0.xxxx)* |

*(Gunakan metode konsisten bawaan PM4Py:* `check_soundness` *,* `fitness_token_based_replay` *[* `log_fitness` *],* `precision_token_based_replay` *,* `generalization_tbr` *, dan* `simplicity_petri_net` *. Bila model* `Not Sound` *atau ada metrik* `N/A` *, tampilkan status beserta keterangannya apa adanya).*

1. **Analisis Kelebihan & Kekurangan Ketiga Algoritma:**

    - **Alpha Miner:**

        - *Kelebihan:* Eksekusi paling cepat dan struktur graf paling ringkas (**Simplicity** biasanya paling tinggi karena `0` *silent transition*).

        - *Kekurangan:* Tidak tahan terhadap *noise*, perulangan pendek, dan pola *non-free-choice* (misalnya `A_CANCELLED` yang bisa keluar dari berbagai tahap berbeda). Sangat rawan menghasilkan model **Not Sound** (*deadlock*, *dead transition*, atau menyisakan token di tengah saat proses berakhir) serta **Fitness** / **Precision** yang tidak optimal.

    - **Heuristics Miner:**

        - *Kelebihan:* Memanfaatkan frekuensi kemunculan (*dependency* & *AND threshold*), sehingga mampu menyaring jalur anomali/jarang dengan baik dan umumnya memberikan **Precision** tinggi.

        - *Kekurangan:* Tidak memberikan jaminan matematis **Soundness** saat dikonversi menjadi Petri Net (masih dapat berstatus **Not Sound** pada struktur sinkronisasi cabang yang rumit) dan tidak menjamin 100% trace langka ter-*replay* sempurna (*Fitness* *&lt; 1.0*).

    - **Inductive Miner (Default** `noise_threshold=0.0` **):**

        - *Kelebihan:* **Dijamin 100% Sound** secara konstruksi matematis (bebas *deadlock* dan selalu mencapai *final marking* secara bersih), mencapai **Fitness sempurna (** `1.0000` **)** karena mampu mereproduksi seluruh perilaku pada `BPIC2012_A.xes` , serta memiliki **Generalization** yang sangat kuat.

        - *Kekurangan:* Penambahan *silent transitions* (*τ*) membuat jumlah node/busur lebih banyak (**Simplicity** sedikit di bawah Alpha Miner) dan terkadang memberi sedikit kelonggaran kombinasi jalur (**Precision** bisa sedikit di bawah model berbasis threshold ketat, meskipun pada sublog `BPIC2012_A.xes` nilainya tetap tinggi).

2. **Kesimpulan Pemilihan Algoritma Terbaik (Jawaban Lisan):**

    - Pilih **Inductive Miner** sebagai penghasil model terbaik (atau sampaikan perbandingan berbasis angka aktual tabel dengan menekankan **Soundness** sebagai syarat utama):

    - **Alasan Utama:**

        1. **Soundness:** Dalam pemodelan proses bisnis formal, model yang *Not Sound* cacat secara perilaku (bisa macet/*deadlock* atau menyisakan token sampah), sehingga **Soundness** merupakan kriteria kelayakan paling krusial—dan **Inductive Miner** menjamin model yang **Sound**.

        2. **Keseimbangan 4 Dimensi Kualitas:** Pada `BPIC2012_A.xes` , Inductive Miner memberikan **Fitness sempurna (** `1.0000` **)**, **Generalization tinggi**, serta tetap mempertahankan **Precision** dan **Simplicity** yang baik karena sublog `A_*` hanya terdiri dari 10 aktivitas status aplikasi yang terstruktur jelas (termasuk berhasil memodelkan paralelisme `A_APPROVED` , `A_REGISTERED` , dan `A_ACTIVATED` secara akurat).

## 5. Skrip Python Verifikasi Kunci Jawaban Eksak ( `PM4Py 2.7.23.13` )

Begitu file `BPI_Challenge_2012.xes` (atau `.xes.gz` ) sudah diletakkan di komputer Anda, jalankan skrip verifikasi berikut dengan `.venv\Scripts\python.exe` untuk mencetak **seluruh angka kunci jawaban eksak Soal A.1–A.7, Soal B, dan Soal C** sebagai pegangan validasi angka GUI tim Anda:

```python
"""Skrip verifikasi kunci jawaban eksak UAS Penambangan Data (BPI Challenge 2012)."""
from pathlib import Path
import sys
import pm4py
from pm4py.objects.log.obj import EventLog, Trace

def log_stats(log: EventLog) -> dict:
    cases = len(log)
    events = sum(len(t) for t in log)
    acts = {e["concept:name"] for t in log for e in t}
    variants = pm4py.get_variants_as_tuples(log)
    return {
        "cases": cases,
        "events": events,
        "unique_activities": len(acts),
        "activities_set": acts,
        "variants": len(variants),
    }

def clone_trace(trace: Trace, events_subset: list | None = None) -> Trace:
    evs = list(trace) if events_subset is None else events_subset
    return Trace(evs, attributes=dict(trace.attributes))

def sublog_from_traces(orig: EventLog, traces: list[Trace]) -> EventLog:
    return EventLog(
        traces,
        attributes=dict(orig.attributes),
        extensions=dict(orig.extensions),
        omni_present=dict(orig.omni_present),
        classifiers=dict(orig.classifiers),
        properties=dict(orig.properties),
    )

def main(xes_path: str) -> None:
    print(f"Memuat {xes_path} dengan PM4Py {pm4py.__version__}...")
    log = pm4py.read_xes(xes_path, return_legacy_log_object=True)
    base = log_stats(log)
    print("LOG ASLI:", {k: v for k, v in base.items() if k != "activities_set"})

    # A.1: Activity filtering A_* -> simpan BPIC2012_A.xes
    traces_a1 = []
    for t in log:
        evs = [e for e in t if str(e.get("concept:name", "")).startswith("A_")]
        if evs:
            traces_a1.append(clone_trace(t, evs))
    log_a1 = sublog_from_traces(log, traces_a1)
    out_a1 = Path(xes_path).resolve().parent / "BPIC2012_A.xes"
    pm4py.write_xes(log_a1, str(out_a1))
    cancelled_cases = sum(1 for t in log_a1 if any(e["concept:name"] == "A_CANCELLED" for e in t))
    print("\n[A.1] Stats:", {k: v for k, v in log_stats(log_a1).items() if k != "activities_set"})
    print(f"[A.1] Disimpan ke: {out_a1}")
    print(f"[A.1] Jumlah pengajuan dibatalkan (A_CANCELLED): {cancelled_cases} case")

    # A.2: Lifecycle filtering COMPLETE
    traces_a2 = []
    for t in log:
        evs = [e for e in t if str(e.get("lifecycle:transition", "")).strip().upper() == "COMPLETE"]
        if evs:
            traces_a2.append(clone_trace(t, evs))
    log_a2 = sublog_from_traces(log, traces_a2)
    st_a2 = log_stats(log_a2)
    disappeared = sorted(base["activities_set"] - st_a2["activities_set"])
    print("\n[A.2] Stats:", {k: v for k, v in st_a2.items() if k != "activities_set"})
    print(f"[A.2] Aktivitas yang tidak lagi muncul: {disappeared}")

    # A.3: Case attribute AMOUNT_REQ 10000..20000 inklusif
    traces_a3 = []
    for t in log:
        raw_amt = t.attributes.get("AMOUNT_REQ")
        if raw_amt is not None and str(raw_amt).strip() != "":
            amt = float(raw_amt)
            if 10000.0 <= amt <= 20000.0:
                traces_a3.append(clone_trace(t))
    log_a3 = sublog_from_traces(log, traces_a3)
    approved_a3 = sum(1 for t in log_a3 if any(e["concept:name"] == "A_APPROVED" for e in t))
    pct_a3 = (100.0 * approved_a3 / len(log_a3)) if len(log_a3) else 0.0
    print("\n[A.3] Stats:", {k: v for k, v in log_stats(log_a3).items() if k != "activities_set"})
    print(f"[A.3] Disetujui (A_APPROVED): {approved_a3}/{len(log_a3)} ({pct_a3:.2f}%)")

    # A.4: Case activity filtering mengandung A_APPROVED (semua event dipertahankan)
    traces_a4 = [clone_trace(t) for t in log if any(e["concept:name"] == "A_APPROVED" for e in t)]
    log_a4 = sublog_from_traces(log, traces_a4)
    no_o_accepted = [
        str(t.attributes.get("concept:name"))
        for t in log_a4
        if not any(e["concept:name"] == "O_ACCEPTED" for e in t)
    ]
    print("\n[A.4] Stats:", {k: v for k, v in log_stats(log_a4).items() if k != "activities_set"})
    print(f"[A.4] Case tanpa O_ACCEPTED ({len(no_o_accepted)}): {no_o_accepted}")

    # A.5: Start=A_SUBMITTED & End=A_DECLINED pada BPIC2012_A.xes
    log_a_reloaded = pm4py.read_xes(str(out_a1), return_legacy_log_object=True)
    traces_a5 = [
        clone_trace(t)
        for t in log_a_reloaded
        if len(t) > 0 and t[0]["concept:name"] == "A_SUBMITTED" and t[-1]["concept:name"] == "A_DECLINED"
    ]
    log_a5 = sublog_from_traces(log_a_reloaded, traces_a5)
    preaccepted_a5 = sum(1 for t in log_a5 if any(e["concept:name"] == "A_PREACCEPTED" for e in t))
    print("\n[A.5] Stats:", {k: v for k, v in log_stats(log_a5).items() if k != "activities_set"})
    print(f"[A.5] Case mengandung A_PREACCEPTED: {preaccepted_a5}")

    # A.6: Time filtering mulai November 2011 (timestamp event pertama & zona waktu asli!)
    traces_a6 = []
    after_nov_count = 0
    for t in log:
        if not len(t):
            continue
        ts0 = t[0]["time:timestamp"]  # datetime asli dengan tzinfo asli dari XES
        if ts0.year == 2011 and ts0.month == 11:
            traces_a6.append(clone_trace(t))
            has_after = any(
                (e["time:timestamp"].year > 2011)
                or (e["time:timestamp"].year == 2011 and e["time:timestamp"].month == 12)
                for e in t
            )
            if has_after:
                after_nov_count += 1
    log_a6 = sublog_from_traces(log, traces_a6)
    print("\n[A.6] Stats:", {k: v for k, v in log_stats(log_a6).items() if k != "activities_set"})
    print(f"[A.6] Case dengan event setelah November 2011: {after_nov_count}")

    # A.7: Top 5 process variants tertinggi pada log asli
    log_a7 = pm4py.filter_variants_top_k(log, k=5)
    declined_a7 = sum(1 for t in log_a7 if any(e["concept:name"] == "A_DECLINED" for e in t))
    pct_a7 = (100.0 * declined_a7 / len(log_a7)) if len(log_a7) else 0.0
    print("\n[A.7] Stats:", {k: v for k, v in log_stats(log_a7).items() if k != "activities_set"})
    print(f"[A.7] Case ditolak (A_DECLINED): {declined_a7}/{len(log_a7)} ({pct_a7:.2f}%)")

    # Bagian B & C pada BPIC2012_A.xes
    print("\n=== BAGIAN B & C (Input: BPIC2012_A.xes) ===")
    miners = [
        ("Alpha Miner", pm4py.discover_petri_net_alpha),
        ("Heuristics Miner", pm4py.discover_petri_net_heuristics),
        ("Inductive Miner", pm4py.discover_petri_net_inductive),
    ]
    for name, fn in miners:
        net, im, fm = fn(log_a_reloaded)
        vis = sum(1 for tr in net.transitions if tr.label is not None)
        sil = len(net.transitions) - vis
        snd = pm4py.check_soundness(net, im, fm)
        is_sound = snd[0] if isinstance(snd, tuple) else bool(snd)
        fit = pm4py.fitness_token_based_replay(log_a_reloaded, net, im, fm)["log_fitness"]
        prec = pm4py.precision_token_based_replay(log_a_reloaded, net, im, fm)
        gen = pm4py.generalization_tbr(log_a_reloaded, net, im, fm)
        simp = pm4py.simplicity_petri_net(net, im, fm)
        print(
            f"\n[{name}]\n"
            f"  Struktur : places={len(net.places)}, visible={vis}, silent={sil}, arcs={len(net.arcs)}\n"
            f"  Soundness: {'Sound' if is_sound else 'Not Sound'} ({snd[1] if isinstance(snd, tuple) else ''})\n"
            f"  Fitness={fit:.4f} | Precision={prec:.4f} | Generalization={gen:.4f} | Simplicity={simp:.4f}"
        )

if __name__ == "__main__":
    main(sys.argv[1])
```

## 6. Pembagian Tugas Lengkap untuk 5 Orang ( `Anggota 1` – `Anggota 5` )

Pembagian ini dirancang **dua lapis**: (1) **Pembagian Persiapan/Upgrade Fitur Aplikasi** agar tim bisa melengkapi fitur UAS tanpa konflik kode, dan (2) **Pembagian Giliran Demonstrasi & Jawaban Lisan UAS** secara merata.

### Lapis 1 — Pembagian Persiapan Teknis & Upgrade Aplikasi (Sebelum Rekaman/Demo)

| **Anggota** | **Fokus Persiapan Teknis di Repository** | **File yang Dipegang** |
| --- | --- | --- |
| **Anggota 1 (** `A1` **)** | **Data Layer, Atribut Trace & Zona Waktu Asli:** Pastikan `loader.py` menyimpan atribut trace ( `AMOUNT_REQ` , `REG_DATE` ), timestamp asli ber-timezone ( `_raw_timestamp` untuk A.6), penghitung `variant_count` , dan fungsi ekspor `write_xes` ( `BPIC2012_A.xes` ). | `src/core/loader.py` , `src/core/overview.py` |
| **Anggota 2 (** `A2` **)** | **Core Engine Filtering (A.1 – A.7):** Buat modul `src/core/filtering.py` yang mengimplementasikan ke-7 fungsi filter beserta perhitungan otomatis jawaban analisis A.1–A.7 & bukti Case ID-nya. | `src/core/filtering.py` *(file baru)* |
| **Anggota 3 (** `A3` **)** | **GUI Panel Event Log Filtering:** Buat panel `src/gui/panels/filtering_panel.py` yang menampilkan pemilih 7 filter, 4 kartu metrik wajib (*Case, Event, Aktivitas Unik, Process Variant*), tabel event log hasil filter, tombol `Simpan XES` , dan kotak bukti jawaban analisis. | `src/gui/panels/filtering_panel.py` *(file baru)* |
| **Anggota 4 (** `A4` **)** | **Heuristics Miner & Tabel Perbandingan Evaluasi 3 Model:** Tambahkan `HEURISTICS` ( `pm4py.discover_petri_net_heuristics` ) di `discovery.py` & `discovery_panel.py` , serta tambahkan tabel perbandingan 3 kolom ( `Alpha \| Heuristics \| Inductive` ) di `evaluation_panel.py` . | `src/core/discovery.py` , `src/gui/panels/discovery_panel.py` , `src/gui/panels/evaluation_panel.py` |
| **Anggota 5 (** `A5` **)** | **Integrasi Navigasi, Verifikasi Angka & Koordinator Demo:** Sambungkan `FilteringPanel` ke `MainWindow` & `navigation.py` , jalankan skrip verifikasi pada `BPI_Challenge_2012.xes` , pastikan semua angka GUI 100% cocok, dan pimpin alur rekaman/demo. | `src/gui/main_window.py` , `src/gui/common/navigation.py` |

### Lapis 2 — Pembagian Giliran Bicara & Demonstrasi UAS (5 Anggota Seimbang)

```mermaid
flowchart LR
    A1["1. Anggota 1<br/>Pembukaan + Impor<br/>Log Asli<br/>Soal A.1 & A.2"] --> A2["2. Anggota 2<br/>Soal A.3, A.4<br/>& A.5<br/>(Bukti Case ID)"] --> A3["3. Anggota 3<br/>Soal A.6 & A.7<br/>+ Alpha Miner<br/>(Soal B)"] --> A4["4. Anggota 4<br/>Soal B:<br/>Heuristics &<br/>Inductive Miner"] --> A5["5. Anggota 5<br/>Soal C:<br/>Evaluasi 3 Model<br/>+ Kesimpulan"]
```

#### 1. Anggota 1 ( `A1` ) — Pembukaan, Impor Dataset Asli, Soal A.1 & Soal A.2 (~3–4 menit)

- **Aksi di Aplikasi:**

    1. Buka aplikasi, perkenalkan kelompok, lalu impor file asli `BPI_Challenge_2012.xes` . Tunjukkan ringkasan awal (*13.087 case, 262.200 event, 24 aktivitas unik, jumlah variant*).

    2. Buka fitur **Filtering → No. 1 (Activity Filtering** `A_` **)**: jalankan filter awalan `A_` , tunjukkan *jumlah case, event, 10 aktivitas unik, process variant, dan tabel event log*.

    3. Klik **Simpan Sublog XES** dengan nama tepat `BPIC2012_A.xes` (pastikan tidak ditimpa lagi!).

    4. Tunjukkan bukti frekuensi/case `A_CANCELLED` dan jawab lisan **Analisis A.1**.

    5. Reset kembali ke **Event Log Asli**, jalankan **No. 2 (Lifecycle Filtering** `COMPLETE` **)**, tunjukkan 5 metrik/tabel wajib, lalu tunjukkan bukti aktivitas yang hilang dan jawab lisan **Analisis A.2**.

#### 2. Anggota 2 ( `A2` ) — Soal A.3, Soal A.4, & Soal A.5 (~3,5–4 menit)

- **Aksi di Aplikasi:**

    1. Pastikan sumber adalah **Event Log Asli**, jalankan **No. 3 (Case Attribute Filtering** `AMOUNT_REQ` **10.000 s.d. 20.000 inklusif)**. Tunjukkan jumlah case, event, aktivitas unik, variant, dan tabel data. Tunjukkan bukti proporsi `A_APPROVED` di kelompok tersebut dan sampaikan **persentase Analisis A.3**.

    2. Reset ke **Event Log Asli**, jalankan **No. 4 (Case Activity Filtering mengandung** `A_APPROVED` **, semua event dipertahankan)**. Tunjukkan 5 output wajib, lalu tampilkan hasil pemeriksaan case yang **tidak mengandung** `O_ACCEPTED` , sebutkan jumlah beserta **Case ID**-nya secara lisan (buka salah satu di *Case Explorer* bila ada).

    3. Muat sublog `BPIC2012_A.xes` khusus untuk **No. 5 (Start =** `A_SUBMITTED` **& End =** `A_DECLINED` **)**. Tunjukkan 5 output wajib, lalu tunjukkan bukti dan sebutkan jumlah case yang mengandung `A_PREACCEPTED` (**Analisis A.5**).

#### 3. Anggota 3 ( `A3` ) — Soal A.6, Soal A.7, & Pengantar Soal B (Alpha Miner) (~3,5–4 menit)

- **Aksi di Aplikasi:**

    1. Muat kembali **Event Log Asli (** `BPI_Challenge_2012.xes` **)**.

    2. Jalankan **No. 6 (Time Filtering: case dimulai November 2011 pada zona waktu asli, semua event dipertahankan)**. Jelaskan singkat bahwa zona waktu asli dipertahankan agar pergantian bulan akurat. Tunjukkan 5 output wajib, lalu sampaikan jumlah case yang masih memiliki event **setelah November 2011** beserta contoh trace-nya (**Analisis A.6**).

    3. Reset ke **Event Log Asli**, jalankan **No. 7 (Variant Filtering: Top 5 Process Variants tertinggi)**. Tunjukkan 5 output wajib (variant = `5` ), lalu tunjukkan bukti dan sebutkan **persentase case yang ditolak (** `A_DECLINED` **)** pada Top-5 variant tersebut (**Analisis A.7**).

    4. **Masuk ke Soal B:** Muat kembali `BPIC2012_A.xes` , buka halaman **Process Discovery**, jalankan **Alpha Miner** (parameter default PM4Py), lalu tampilkan visualisasi Petri Net beserta penanda *initial marking* dan *final marking*-nya.

#### 4. Anggota 4 ( `A4` ) — Soal B Lengkap: Heuristics & Inductive Miner + Analisis Struktur & Relasi Aktivitas (~4 menit)

- **Aksi di Aplikasi:**

    1. Masih menggunakan `BPIC2012_A.xes` , jalankan **Heuristics Miner** (parameter default PM4Py: `dependency_threshold=0.5, and_threshold=0.65, loop_two_threshold=0.5` ) dan tampilkan visualisasi Petri Net + *initial/final marking*-nya.

    2. Jalankan **Inductive Miner** (parameter default PM4Py: `noise_threshold=0.0` ) dan tampilkan visualisasi Petri Net + *initial/final marking*-nya.

    3. **Jawab Analisis B.1:** Bandingkan tabel struktur ketiga model (**jumlah** `place` **,** `visible transition` **= 10,** `silent transition` **, dan** `arc` ) dan jelaskan mengapa Alpha Miner memiliki `0` *silent transition* sedangkan Heuristics & Inductive Miner memakai *silent transition* untuk percabangan/loop/skip.

    4. **Jawab Analisis B.2:** Zoom ke bagian kanan ketiga diagram Petri Net dan tunjukkan langsung bagaimana hubungan `A_APPROVED` , `A_REGISTERED` , dan `A_ACTIVATED` direpresentasikan pada masing-masing model (jelaskan bahwa di data ketiganya saling konkuren/paralel, dan tunjukkan struktur gerbang paralel *AND-split/join* pada Inductive Miner vs representasi pada Alpha & Heuristics Miner).

#### 5. Anggota 5 ( `A5` ) — Soal C Lengkap: Evaluasi Soundness, 4 Dimensi Kualitas, Tabel Perbandingan & Kesimpulan (~4 menit)

- **Aksi di Aplikasi:**

    1. Pada halaman **Evaluasi Model** (dengan log evaluasi tetap `BPIC2012_A.xes` ), tunjukkan hasil pemeriksaan **Soundness** dan keempat metrik kualitas (**Fitness, Precision, Generalization, Simplicity**) menggunakan metode bawaan PM4Py secara konsisten untuk ketiga model.

    2. Tampilkan **Tabel Perbandingan 3 Algoritma** ( `Alpha Miner` vs `Heuristics Miner` vs `Inductive Miner` ), termasuk penjelasan status/diagnostik jika ada model yang `Not Sound` atau metrik `N/A` .

    3. **Jawab Analisis C.1:** Bandingkan kelebihan dan kekurangan ketiga algoritma berdasarkan angka aktual di tabel (kecepatan & keringkasan *Simplicity* Alpha Miner vs ketahanan frekuensi/*Precision* Heuristics Miner vs jaminan *Soundness* & *Fitness = 1.0* Inductive Miner).

    4. **Jawab Analisis C.2 & Penutup:** Simpulkan algoritma terbaik (**Inductive Miner**) dengan alasan komprehensif yang mempertimbangkan *Soundness* dan keempat dimensi kualitas model, lalu tutup sesi demonstrasi kelompok.

## 7. Checklist Pra-Demonstrasi (Wajib Centang Sebelum Tampil / Rekam)

- [ ] File asli `BPI_Challenge_2012.xes` (atau `.xes.gz` ) sudah siap di folder lokal dan berhasil dimuat tanpa error.

- [ ] Graphviz ( `dot -V` ) aktif sehingga ketiga Petri Net pada Soal B ter-render mulus dengan *initial* & *final marking*.

- [ ] Saat Soal A.1 selesai, file `BPIC2012_A.xes` tersimpan di folder kerja dan **tidak pernah ditimpa** oleh langkah A.2–A.7.

- [ ] Setiap nomor A.1–A.7 sudah menampilkan **5 elemen wajib**: *Case, Event, Aktivitas Unik, Process Variant, dan Tabel Event Log*.

- [ ] Soal A.5, Soal B, dan Soal C semuanya terbukti menggunakan `BPIC2012_A.xes` , sedangkan A.1, A.2, A.3, A.4, A.6, dan A.7 menggunakan **Event Log Asli**.

- [ ] Angka di layar aplikasi sudah dicocokkan dengan hasil skrip verifikasi PM4Py pada Bagian 5 dokumen ini.
