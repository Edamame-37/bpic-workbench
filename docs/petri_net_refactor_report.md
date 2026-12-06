# Laporan Refactoring Visualisasi Petri Net

## Ringkasan hasil

Pipeline visualisasi lama telah diganti pada layer layout tanpa mengubah framework PySide6, model PM4Py, alur process discovery, topologi Petri net, zoom/pan, maupun format ekspor. Renderer baru memakai Graphviz `dot` secara hierarkis, mengukur label sebelum layout, memvalidasi geometri dari output JSON Graphviz, mencoba profil layout secara terbatas, lalu merender dan mengekspor kandidat valid yang sama.

Sequence, XOR, AND, loop, optional branch, dan model gabungan memiliki **0 hard violation dan 0 crossing**. K3,3 tetap valid tanpa kehilangan node/arc, tetapi memiliki 9 crossing dan dilaporkan sebagai `pass_with_crossings`. File BPI Challenge 2017 asli juga telah diverifikasi end-to-end; Alpha dan Inductive Miner sama-sama menghasilkan layout dengan `hard=0`.

## Akar masalah hasil audit

Implementasi sebelumnya langsung menyerahkan model kepada visualizer PM4Py dengan parameter `rankdir=LR`, font tetap, dan output SVG mentah. Konsekuensinya:

- tidak ada kontrak ID stabil yang terpisah dari label;
- ukuran transition tidak dihitung dari label aktual;
- tidak ada validasi overlap, penetrasi edge, attachment, clipping, atau mapping semantik;
- tidak ada retry profile atau pemilihan kandidat berdasarkan crossing/bend/panjang;
- GUI hanya menerima byte SVG, sehingga tidak dapat menampilkan kualitas layout atau melakukan relayout terkontrol;
- ekspor menghitung ulang diagram secara terpisah dan tidak dijamin memakai kandidat yang sedang terlihat.

## Arsitektur setelah refactoring

```mermaid
flowchart LR
    A[PM4Py PetriNet dan markings] --> B[Semantic adapter]
    B --> C[Stable NetSpec dan fingerprint]
    C --> D[Text metrics dan LayoutConfig]
    D --> E[Graphviz hierarchical candidates]
    E --> F[JSON geometry parser]
    F --> G[Semantic dan geometry validator]
    G -->|hard violation| H[Bounded retry sampai 4.0x]
    H --> E
    G -->|valid| I[Soft-score selection]
    H -->|tidak ada kandidat valid| M{Semantik dan attachment aman?}
    M -->|ya| N[Best-effort preview dengan warning]
    M -->|tidak| O[Error terkontrol]
    I --> J[SVG renderer dan cache]
    N --> J
    J --> K[QGraphicsView]
    J --> L[SVG atau PNG export]
```

## Komponen yang berubah

| File | Perubahan |
| --- | --- |
| `src/core/petri_layout/model.py` | Adapter PM4Py, ID stabil, fingerprint, snapshot semantik, validasi arc/marking. |
| `src/core/petri_layout/config.py` | Sumber tunggal ukuran, spacing, warna, timeout, dan enam profil hingga fallback 4.0×. |
| `src/core/petri_layout/text_metrics.py` | Pengukuran/wrapping label Qt dengan fallback deterministik headless. |
| `src/core/petri_layout/graphviz_engine.py` | DOT LR deterministik, styling, port/routing Graphviz, eksekusi subprocess aman. |
| `src/core/petri_layout/geometry.py` | Parsing node, label, spline, arrowhead, dan konversi koordinat satu kali. |
| `src/core/petri_layout/validation.py` | Hard constraints, render blockers, preview eligibility, crossing/bend/length/area, serta broad-phase sweep. |
| `src/core/petri_layout/pipeline.py` | Retry terbatas, pemilihan kandidat valid/preview, cache, dan hasil render terstruktur. |
| `src/core/petri_net_viz.py` | Facade kompatibel untuk API render/export lama dan ekspor kandidat aktif. |
| `src/gui/panels/petri_net_panel.py` | Relayout, progress, stale-result guard, diagnostik, zoom 10–400%, dan ekspor konsisten. |
| `tests/petri_net_layout_fixtures.py` | Fixture wajib, edge cases, K3,3, dense Alpha-style 12/26/55, dan stress chain. |
| `tests/test_petri_net_*.py` | Regression semantik, geometri, GUI, ekspor, determinisme, trace, dan stress. |
| `scripts/benchmark_petri_layout.py` | Benchmark median/p95 dan peak memory Python. |
| `scripts/capture_petri_refactor_screenshots.py` | Screenshot baseline dan hasil baru pada viewport yang sama. |
| `scripts/verify_bpi2017_petri_layout.py` | Verifikasi loader, discovery, layout, GUI, dan ekspor pada XES nyata. |

Tidak ada dependency Python baru. Graphviz tetap menjadi runtime eksternal yang wajib tersedia.

## Hasil fixture terstruktur

Pengukuran dilakukan pada Windows 11, Python 3.13.7, Graphviz 16.1.2, PM4Py 2.7.23.13.

| Fixture | Place | Transition | Arc | Hard | Crossing | Scene logical px | Profile |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Sequence | 4 | 3 | 6 | 0 | 0 | 904.0 × 42.0 | polyline-balanced |
| XOR | 4 | 4 | 8 | 0 | 0 | 904.0 × 128.7 | polyline-balanced |
| AND | 6 | 4 | 10 | 0 | 0 | 904.0 × 128.7 | polyline-balanced |
| Loop | 4 | 4 | 8 | 0 | 0 | 904.0 × 130.0 | polyline-balanced |
| Optional | 4 | 4 | 8 | 0 | 0 | 904.0 × 128.7 | polyline-balanced |
| Combined | 8 | 8 | 18 | 0 | 0 | 1518.0 × 215.3 | polyline-balanced |
| K3,3 | 3 | 3 | 9 | 0 | 9 | 239.3 × 242.0 | polyline-feedback |

Hard constraints yang diperiksa: mapping node/arc, node overlap, label overlap, edge–node/label penetration, attachment source/target, ambiguous shared segment, dan clipping. Test tambahan mencakup duplicate label, silent transition, Unicode/long label, weighted arc, multi-token, reciprocal arc, tiga branch berbeda panjang, multiple initial/final places, disconnected/isolated component, error model, cache, serta determinisme.

Trace model gabungan juga diuji melalui firing semantics PM4Py. Empat trace valid diterima dan tiga trace invalid yang diwajibkan spesifikasi ditolak.

## Verifikasi BPI Challenge 2017

File yang diuji:

`C:\Users\ra07z\Downloads\BPI Challenge 2017_1_all\BPI Challenge 2017.xes.gz`

- SHA-256: `183c5e5189282779c811c78c33ff936351b3dd201165d612211fc220936f8249`
- Case: 31.509
- Event: 1.202.267
- Waktu load dan validasi aplikasi: 65,349 detik

| Miner | Place | Transition | Arc | Profile | Hard | Blocker | Crossing | Preview | Panel |
| --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | --- | --- |
| Alpha | 12 | 26 | 55 | spline-extra-wide-feedback | 0 | 0 | 41 | tidak | ok |
| Inductive | 55 | 87 | 184 | polyline-wide | 0 | 0 | 0 | tidak | ok |

Alpha Miner membutuhkan 32,755 detik untuk discovery dan 3,715 detik untuk layout. Verifikasi Inductive terbaru membutuhkan 110,049 detik untuk discovery dan 3,283 detik untuk layout. Ekspor SVG/PNG keduanya tervalidasi; Alpha menghasilkan 79.306/367.815 byte dan Inductive 175.629/908.659 byte. Crossing Alpha tetap dilaporkan sebagai soft metric dan tidak menyebabkan diagram disembunyikan.

Viewport Inductive 1600×900 dibuka pada skala 20%, bukan lagi overview sangat kecil. `Fit to View` menghasilkan overview 12,66% pada run aktual dan Zoom In menaikkannya menjadi 15,19%. Unit test tambahan mencakup scene 24.000×6.500 dengan overview di bawah 10% dan membuktikan Zoom In pertama kembali ke 10%.

## Benchmark aktual

Perintah:

```powershell
python scripts/benchmark_petri_layout.py --repeats 3
```

| Node | Arc | Median | P95 | Peak Python | Hard | Crossing |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 50 | 49 | 0.9690 s | 1.0461 s | 0.874 MiB | 0 | 0 |
| 100 | 99 | 1.0608 s | 1.1329 s | 1.702 MiB | 0 | 0 |
| 250 | 249 | 1.4100 s | 1.4299 s | 4.292 MiB | 0 | 0 |
| 500 | 499 | 2.1068 s | 2.1807 s | 8.621 MiB | 0 | 0 |

Peak memory berasal dari `tracemalloc` pada proses Python dan tidak memasukkan memori subprocess Graphviz. Stress fixture berbentuk chain untuk mengukur scaling validator/layout; angka ini bukan jaminan untuk graf 500 node yang sangat padat.

## Perbandingan visual

| Kasus | Sebelum | Sesudah |
| --- | --- | --- |
| Loop | ![Loop sebelum](screenshots/petri-refactor-before-loop.png) | ![Loop sesudah](screenshots/petri-refactor-after-loop.png) |
| AND + loop + XOR | ![Combined sebelum](screenshots/petri-refactor-before-combined.png) | ![Combined sesudah](screenshots/petri-refactor-after-combined.png) |

Hasil Alpha Miner pada sumber BPI Challenge 2017 yang sama:

![BPI Challenge 2017 Alpha setelah perbaikan](screenshots/petri-refactor-bpi2017-alpha-after.png)

Inductive Miner pada skala awal terbaca 20%:

![BPI Challenge 2017 Inductive setelah perbaikan](screenshots/petri-refactor-bpi2017-inductive-after.png)

Perubahan yang terlihat:

- transition visible mempunyai ukuran minimum dan padding konsisten;
- label aktivitas panjang tetap berada di dalam transition;
- place, silent transition, token, final double ring, stroke, dan arrowhead konsisten;
- branch AND/XOR tersusun simetris dan dapat ditelusuri kiri-ke-kanan;
- feedback loop ditempatkan terpisah dari baseline utama;
- viewport menampilkan tombol Relayout dan footer jumlah elemen/profile/status/crossing;
- diagram tidak dipadatkan untuk memaksa seluruh node selalu terlihat pada skala 100%; fit/zoom/pan tetap tersedia.

## Verifikasi

```powershell
python manage.py test -q
python scripts/benchmark_petri_layout.py --repeats 3
python scripts/capture_petri_refactor_screenshots.py
python scripts/verify_bpi2017_petri_layout.py "C:\Users\ra07z\Downloads\BPI Challenge 2017_1_all\BPI Challenge 2017.xes.gz" --require-hard-valid --screenshot-directory docs\screenshots
```

Hasil full suite: `287 passed, 1 warning in 57.60s`. Warning berasal dari dependency opsional PM4Py `r4pm`; fallback `rustxes` tetap digunakan dan tidak memengaruhi hasil layout.

## Keterbatasan

- K3,3 tidak planar; 9 crossing tetap ada pada drawing hierarkis dua-layer dan dilaporkan, bukan disembunyikan.
- Engine masih bergantung pada executable Graphviz `dot`; aplikasi memberi error terkontrol bila runtime tidak tersedia.
- Peak memory Graphviz tidak termasuk dalam benchmark karena pengukuran saat ini hanya mencakup proses Python.
- Extended arc seperti inhibitor/reset/read ditolak dengan pesan jelas karena aplikasi hanya mendukung ordinary Petri net.
- Layout graf sangat padat dapat mencapai fallback spacing 4.0×; viewport mengandalkan fit/zoom/pan dan tidak memadatkan node kembali.
- Jika tidak ada kandidat hard-valid tetapi mapping, attachment, dan bounds tetap aman, GUI menampilkan best-effort preview berwarna kuning. Hard violation tetap dilaporkan dan tidak diklaim sebagai sukses.
