# Petri Net GUI — Spesifikasi Refactoring Visualisasi

**Status:** pedoman implementasi untuk Codex / developer Python  
**Lingkup:** perbaikan visualisasi Petri net pada GUI yang sudah ada, bukan pembuatan ulang aplikasi.  
**Target:** diagram benar secara semantik, konsisten, tidak memiliki overlap yang tidak disengaja, mudah dibaca, dan dapat dinavigasi pada model kompleks.

> Instruksi utama untuk Codex: baca seluruh dokumen ini, audit repository terlebih dahulu, lalu implementasikan perbaikan pada kode yang sudah ada. Jangan hanya menjelaskan solusi atau mengganti warna. Pertahankan fitur, data, dan framework GUI yang sudah berjalan. Jangan mengubah topologi Petri net demi mempercantik diagram.

## 1. Tujuan dan batasan

Masalah yang hendak diatasi: node saling menutupi, label terpotong atau bertabrakan, panah melintasi node, jalur bolak-balik tidak teratur, percabangan tidak jelas, diagram terlalu padat, serta zoom/pan atau resize yang buruk.

Prioritas, dari tertinggi ke terendah:

1. Kebenaran struktur dan semantik Petri net.
2. Tidak ada overlap node–node, label–node (kecuali label internal miliknya), label–label, dan edge–node yang tidak terkait.
3. Semua arc dapat ditelusuri dari sumber ke tujuan, dengan arah yang jelas.
4. Minimalkan crossing, penumpukan arc, belokan, dan panjang jalur yang tidak perlu.
5. Alur utama konsisten dari kiri ke kanan, branch tertata, loop mudah diikuti.
6. Diagram tetap dapat dibaca pada ukuran layar berbeda; utamakan scroll/zoom daripada memadatkan node secara berlebihan.
7. Visual profesional, sederhana, tanpa dekorasi berlebih.

**Catatan:** Petri net umum dapat berupa graf nonplanar. Tidak semua crossing dapat dihilangkan. Target zero-overlap adalah persyaratan geometri, sedangkan zero-crossing adalah target untuk graf yang memungkinkan. Crossing yang tersisa harus jelas, tidak menyerupai junction, dan dilaporkan. Jangan menyembunyikan arc atau mengubah model untuk memaksakan target.

## 2. Audit repository sebelum perubahan

- [ ] Identifikasi entry point aplikasi dan framework: PySide/PyQt, Tkinter, Matplotlib, webview, atau lainnya.
- [ ] Temukan sumber model Petri net: PM4Py, PNML, struktur data sendiri, atau hasil process discovery.
- [ ] Temukan fungsi pembentukan graf, pengukuran node, layout, edge routing, rendering, zoom/pan, dan ekspor.
- [ ] Periksa apakah layout sekarang memakai `spring_layout`, posisi manual, Graphviz, atau algoritma lain.
- [ ] Periksa apakah place dan transition mempunyai ID unik atau masih menggunakan label sebagai key.
- [ ] Periksa dukungan arc weight, silent transition, initial/current/final marking, dan fitur simulasi yang sudah ada.
- [ ] Buat baseline screenshot dan hitung node, arc, overlap, serta crossing pada contoh kecil dan model nyata yang bermasalah.
- [ ] Catat dependency/versi yang sudah terpasang, termasuk `dot` bila menggunakan Graphviz.

Pertahankan API yang dipakai GUI sebisa mungkin. Jangan mengasumsikan nama file atau library sebelum inspeksi. Implementasikan dalam perubahan bertahap; jangan rewrite total jika perbaikan layer layout cukup.

## 3. Standar semantik Petri net

Model dasar: `PN = (P, T, F, W)` dengan place `P`, transition `T`, arc `F ⊆ (P × T) ∪ (T × P)`, dan bobot arc positif `W`. Marking menyatakan jumlah token pada setiap place. Model process mining biasanya juga memiliki fungsi label transition (aktivitas terlihat atau silent), initial marking, dan final marking.

| Elemen | Bentuk | Aturan |
| --- | --- | --- |
| Place | Lingkaran | Tidak dihubungkan langsung ke place lain. |
| Visible transition | Persegi panjang | Label aktivitas diletakkan di dalam bentuk. |
| Silent transition (`label is None`) | Persegi panjang solid gelap | Simbol τ boleh menjadi label visual tambahan; tidak tercatat sebagai aktivitas event log. |
| Arc | Garis berarah dengan satu kepala panah di ujung | Hanya P→T atau T→P untuk ordinary Petri net. |
| Token | Titik solid di dalam place | Jumlah sesuai marking; bukan dekorasi. |
| Arc weight | Angka di dekat arc | Bobot 1 tidak perlu ditulis; bobot >1 harus dapat dibaca. |
| Initial marking | Penanda dan token sesuai data | Jangan mengasumsikan selalu satu token/satu place. |
| Final marking | Penanda target, misalnya double ring | Jangan menggambar token target seolah-olah token saat ini. |

### 3.1 Invarian yang tidak boleh berubah

- Identitas place, transition, label, arc, arah, bobot, initial/final marking harus sama sebelum dan sesudah layout.
- Transition dengan label sama tetap menjadi objek berbeda jika ID berbeda.
- Jangan menyimpulkan jenis node dari label; gunakan tipe pada model asli.
- Jangan menyisipkan place atau transition baru untuk kebutuhan layout. Dummy node/waypoint hanya boleh ada pada graf layout dan tidak boleh dirender sebagai komponen Petri net.
- Jangan menghapus silent transition, loop, arc, atau disconnected component tanpa persetujuan eksplisit.
- Untuk extended Petri net (inhibitor/reset/read arc), gunakan notasi dan semantik yang memang didukung aplikasi; jangan mengubahnya diam-diam menjadi ordinary arc. Jika unsupported, tampilkan pesan yang jelas.

### 3.2 Pola proses yang wajib dapat ditampilkan

Notasi contoh dalam dokumen ini: `(p)` = place, `[A]` = transition, `[*]` = silent transition, `●` = token. Panah ASCII hanya ilustrasi; GUI wajib memakai bentuk grafis sebenarnya.

**Sequence** — linear, satu baseline:

```text
(i●) --> [A] --> (p1) --> [B] --> (p2) --> [C] --> (o)
```

Trace: `A B C`.

**XOR** — satu token pada place pilihan; kedua alternatif berbagi input place dan/atau output place pada pola sederhana:

```text
                         +--> [B] --+
(i●) --> [A] --> (p1) ---+           +--> (p2) --> [D] --> (o)
                         +--> [C] --+
```

Trace: `A B D` atau `A C D`, bukan `A B C D` pada model ini.

**AND** — split transition menghasilkan token di dua place; join transition membutuhkan kedua input token:

```text
                    +--> (p1) --> [B] --> (p3) --+
(i●) --> [A] -------+                             +--> [D] --> (o)
                    +--> (p2) --> [C] --> (p4) --+
```

Trace: `A B C D` atau `A C B D`. B dan C tidak harus terjadi pada waktu identik.

**Loop/rework** — edge balik memakai jalur luar, bukan menabrak jalur maju:

```text
(i●) --> [A] --> (p1) --> [B] --> (p2) --> [D] --> (o)
                   ^               |
                   +------ [C] <---+
```

Trace: `A B D`, `A B C B D`, dst. Return arc tetap berarah ke `(p1)`.

**Optional activity** — alternatif silent dan aktivitas berbagi place pilihan:

```text
                         +--> [B] --+
(i●) --> [A] --> (p1) ---+           +--> (p2) --> [D] --> (o)
                         +--> [*] --+
```

Trace: `A B D` atau `A D` (τ diabaikan pada trace).

## 4. Arsitektur yang disarankan

Pisahkan model, layout, routing, validasi geometri, dan renderer. Jangan mencampur perhitungan posisi dengan event handler GUI.

```text
Process discovery / PNML / existing model
                  |
                  v
           Model adapter
                  |
                  v
         Semantic validation
                  |
                  v
         Node & label metrics
                  |
                  v
            Layout engine
                  |
                  v
             Edge routing
                  |
                  v
        Geometry quality checks
                  |
                  v
       GUI renderer + interaction
```

Contoh struktur konseptual (adaptasikan ke repository, bukan wajib membuat folder baru):

```text
visualization/
    model_adapter.py
    geometry.py
    layout.py
    routing.py
    validation.py
    renderer.py
    controller.py
    style.py
    tests/
        test_semantics.py
        test_geometry.py
        test_layout_cases.py
        test_rendering.py
```

Gunakan satu sumber style/config. Jangan menyebarkan konstanta jarak dan ukuran pada banyak file.

### 4.1 Kontrak data antar-layer

```python
@dataclass(frozen=True)
class NodeSpec:
    id: str
    kind: Literal['place', 'transition']
    label: str | None
    is_silent: bool

@dataclass(frozen=True)
class ArcSpec:
    id: str
    source_id: str
    target_id: str
    weight: int = 1

@dataclass
class NetSpec:
    nodes: dict[str, NodeSpec]
    arcs: list[ArcSpec]
    initial_marking: dict[str, int]
    final_marking: dict[str, int]

@dataclass
class NodeGeometry:
    id: str
    center: tuple[float, float]
    width: float
    height: float
    label_rect: Rect | None

@dataclass
class EdgeGeometry:
    id: str
    source_id: str
    target_id: str
    path: PathGeometry  # polyline atau cubic Bezier; satu kontrak eksplisit
    label_rect: Rect | None
    arrowhead: Polygon

@dataclass
class LayoutResult:
    nodes: dict[str, NodeGeometry]
    edges: dict[str, EdgeGeometry]
    bounds: Rect
    diagnostics: LayoutDiagnostics
```

Ini pseudocode kontrak, bukan modul siap impor; definisikan tipe geometri sesuai framework. Pisahkan current marking dan selection state dari layout. Jika extended arc didukung, perluas `ArcSpec` secara eksplisit.

## 5. Pemilihan layout engine

### 5.1 Default: Graphviz `dot` (hierarchical / layered)

Gunakan `dot` sebagai baseline apabila aplikasi sudah memakai Graphviz/PM4Py atau dependency tambahan dapat diterima. Algoritma layered lebih cocok untuk alur proses terarah daripada force-directed layout (`spring_layout`, `kamada_kawai_layout`) sebagai default.

- Gunakan `rankdir=LR`.
- Gunakan node berukuran sesuai teks yang telah diukur; hindari koordinat manual per index.
- Urutkan input node dan arc secara deterministik menggunakan ID stabil.
- Biarkan `dot` menangani ranking dan crossing minimization awal.
- Default `splines=polyline` untuk rute yang relatif sederhana serta kompatibilitas label/port; `splines=spline` dapat menjadi alternatif jika kualitas lebih baik.
- `splines=ortho` hanya menjadi opsi setelah diuji: dokumentasi Graphviz menyatakan keterbatasan pada ports dan edge labels untuk `dot`. Jangan mengaktifkannya dan menganggap routing pasti benar.
- Jangan mengandalkan `overlap=false` sebagai solusi universal untuk `dot`. Atur ukuran node, `ranksep`, `nodesep`, dan validasi hasil.
- Jangan aktifkan `concentrate=true`: penggabungan arc berpotensi mengaburkan konektivitas Petri net.

Baseline konfigurasi Python:

```python
from graphviz import Digraph


def create_layout_graph():
    g = Digraph('petri_net', engine='dot')
    g.attr('graph', rankdir='LR', nodesep='0.50', ranksep='0.75',
           splines='polyline', concentrate='false', pad='0.25',
           bgcolor='transparent', outputorder='edgesfirst')
    g.attr('node', fontname='Arial', fontsize='11', penwidth='1.4',
           color='#334155', fontcolor='#111827')
    g.attr('edge', color='#475569', penwidth='1.1', arrowsize='0.75')
    return g
```

Set bentuk per node: `circle` untuk place, `box` untuk transition. Place dan silent transition dapat menggunakan `fixedsize=true` jika label berada di luar/kosong; visible transition harus mempunyai ruang cukup untuk teks. Jangan memakai `strict=True` jika model dapat memiliki beberapa arc dengan endpoint sama. Beri ID unik pada setiap arc dan node, bukan hanya nama aktivitas. Nilai `nodesep` dan `ranksep` dalam inci, bukan pixel.

Gunakan `dot -V` untuk memeriksa executable. Paket Python `graphviz` saja tidak memasang executable Graphviz. Tangani kegagalan layout dengan pesan actionable, bukan crash atau fallback diam-diam ke gambar berantakan.

### 5.2 Integrasi output ke GUI

Pilih sesuai kebutuhan aplikasi:

- **SVG native:** cocok untuk viewer statis, zoom, pan, dan ekspor. Render menggunakan SVG viewer yang sesuai framework; jangan render PNG kecil lalu memperbesarnya.
- **Geometry extraction:** untuk GUI interaktif dan firing token, ambil posisi/path dari `dot -Tjson`/xdot atau format layout lain yang memiliki identitas arc. Gunakan hasil tersebut pada native canvas/scene.
- **Plain output:** hanya fallback bila format sederhana mencukupi. `-Tplain` memakai satuan inci; edge points merepresentasikan control points B-spline, bukan selalu polyline yang boleh langsung disambung. Endpoint saja tidak cukup untuk membedakan parallel arc beridentitas berbeda. Jangan mengandalkannya untuk arc kompleks tanpa pemetaan yang dapat diverifikasi.

Konversi koordinat pada satu adapter: Graphviz JSON umumnya menggunakan point (72 pt/in) dengan sumbu Y ke atas, sedangkan canvas GUI sering Y ke bawah. Gunakan bounding box aktual dan faktor unit konsisten; konversi node, control points, label, dan arrowhead bersama-sama. Jangan invert Y dua kali jika SVG renderer sudah menangani transformasi.

Jangan menggabungkan posisi node Graphviz dengan routing garis lurus buatan sendiri yang mengabaikan path Graphviz. Jika melakukan perubahan posisi pasca-layout, hitung ulang semua arc dan bounding box yang terdampak.

### 5.3 Alternatif: ELK Layered atau custom layered layout

ELK Layered menyediakan crossing minimization, port constraints dan orthogonal routing. Pertimbangkan hanya jika hasil Graphviz yang telah dituning belum memenuhi kriteria atau GUI membutuhkan port/orthogonal routing yang lebih ketat. Integrasi ELK/elkjs dapat menambah runtime Java/JavaScript atau bridge; evaluasi deployment sebelum menambahkannya. Jangan mewajibkan dua engine.

Jika dependency eksternal dilarang, gunakan layered layout custom berbasis NetworkX untuk analisis graf dan native renderer untuk gambar. Implementasikan ranking, crossing minimization, obstacle routing, dan validasi secara eksplisit. NetworkX saja tidak menyediakan jaminan rute Petri net yang rapi.

## 6. Pipeline layout otomatis

### 6.1 Ukur node sebelum menempatkan

- Ukur teks dengan font metrics renderer yang sebenarnya (misalnya `QFontMetricsF` untuk Qt atau `tkinter.font.Font.measure` untuk Tkinter).
- Word wrap berdasarkan lebar terukur, bukan jumlah karakter saja. Pecah kata tanpa spasi secara aman; dukung Unicode.
- Ukur kembali lebar/tinggi setelah wrapping, termasuk padding.
- Sertakan bounding box label eksternal, token, dan marker visual pada collision footprint.
- Jangan mengecilkan semua node/font agar pas dengan viewport. Perluas scene.

### 6.2 Ranking dan penataan branch

- Jadikan alur kiri→kanan sebagai default. Tempat awal di sisi kiri dan akhir di kanan sejauh struktur memungkinkan. Untuk beberapa komponen, tata masing-masing pada area terpisah dan beri peringatan bila model seharusnya workflow net yang terhubung.
- Jangan paksa place dan transition bergantian kolom secara global: graf bipartit tidak selalu mempunyai ranking global yang membuat semua place/transition satu jenis per kolom pada setiap model.
- Untuk custom engine: identifikasi strongly connected components (SCC); tentukan feedback edges secara deterministik dengan mempertimbangkan arah dari initial menuju final marking. Putus siklus hanya untuk ranking sementara; jangan menghapus edge asli. Atur ranking pada DAG sementara, dan gunakan dummy points untuk long edges bila perlu.
- Urutkan node dalam layer menggunakan barycenter/median sweeps maju-mundur dan local swaps. Pilih susunan dengan crossing lebih rendah.
- Bila split/join yang terstruktur berhasil dikenali secara aman, sejajarkan branch dan gunakan baseline tengah untuk split/join; branch dengan panjang berbeda dapat memiliki ruang kosong. Jangan menyimpulkan XOR/AND hanya dari tampilan atau mengelompokkan graf tak terstruktur secara paksa.
- Untuk custom layout, perlebar rank/lane mengikuti ukuran node dan label terbesar pada rank/lane terkait. Pisahkan komponen dengan margin yang cukup.
- Jangan menimpa posisi Graphviz secara agresif setelah routing. Alignment tambahan harus menjadi constraint saat layout atau diikuti rerouting dan validation.

### 6.3 Loop dan jalur balik

- Tandai feedback edge untuk keperluan layout saja; arah asli tetap digunakan pada rendering.
- Jika diperlukan custom routing, gunakan jalur di bagian luar region SCC (atas/bawah), pilih lane yang tersedia, lalu kembali ke node target.
- Beri beberapa loop lane terpisah dengan jarak memadai; gunakan interval span agar loop bersarang tidak saling menimpa.
- Untuk Graphviz, gunakan `constraint=false` hanya pada feedback edge yang telah diidentifikasi dan jika meningkatkan layout; jangan menerapkannya ke semua edge.
- Petri net self-loop yang valid biasanya berupa dua arc `p→t` dan `t→p`; render keduanya dengan jalur berbeda. Arc langsung `t→t` atau `p→p` bukan ordinary Petri net yang valid.

## 7. Edge routing dan collision avoidance

Sumber masalah paling penting setelah node placement adalah rute panah. Jangan menggambar arc sebagai `line(source.center, target.center)` untuk semua hubungan.

### 7.1 Aturan wajib

1. Arc dimulai dan berakhir pada perimeter bentuk, bukan titik tengah.
2. Kepala panah berada pada ujung target dengan orientasi mengikuti segmen/tangen terakhir, tidak tertutup node.
3. Arc tidak boleh melewati interior node atau label yang tidak terkait. Gunakan obstacle yang diperluas sesuai clearance.
4. Jangan membuat garis balik berimpit dengan garis maju. Parallel arc harus bisa dibedakan.
5. Pada crossing non-junction, tidak boleh ada titik sambungan. Junction visual hanya sah jika merupakan node model yang nyata; crossing yang tak dapat dihindari bisa diberi line gap/bridge secara hati-hati tanpa menghilangkan jejak arc.
6. Bobot arc ditempatkan pada segmen yang cukup panjang dan tidak menabrak node, label, atau panah. Jika tidak ada ruang, rute ulang atau tambah jarak.
7. Render arc di bawah node, label dan token di atasnya; z-order bukan pengganti collision avoidance.
8. Jangan gunakan bundling/merge sebagai default. Jika kelak ada mode overview, topologi tiap arc tetap harus dapat diinspeksi.

### 7.2 Clipping geometris (untuk custom renderer/router)

Untuk lingkaran pusat `c`, radius `r`, dan arah keluar `d` dari pusat menuju waypoint:

```text
anchor = c + r * d / ||d||
```

Untuk rectangle dengan half-width `a`, half-height `b`, dan arah `d=(dx,dy)`:

```text
k = min(a / abs(dx), b / abs(dy))
anchor = c + k * d
```

Anggap pembagian dengan nol sebagai tak hingga; tangani zero-length vector secara eksplisit. Untuk endpoint target, arah dihitung dari pusat target menuju waypoint terakhir. Perhitungkan tebal stroke dan panjang kepala panah; bila path sudah di-clip oleh layout engine, jangan meng-clip ulang tanpa alasan.

### 7.3 Custom obstacle-aware router (jika diperlukan)

- Bentuk obstacle dari bounding box node dan label, diperbesar dengan clearance. Untuk source/target, izinkan koneksi hanya melalui port yang ditentukan; jangan mengecualikan seluruh source/target dari pemeriksaan interior.
- Tempatkan port berdasarkan arah alur (normal: keluar kanan, masuk kiri; feedback dapat memakai atas/bawah). Port pada place menempel ke perimeter lingkaran, port rectangle ke sisi bentuk. Sebarkan port dengan spacing dan tambah ukuran/gap bila kapasitas tidak cukup.
- Gunakan visibility graph atau Manhattan grid + A* untuk orthogonal route, dengan state `(position, incoming_direction)` agar bend penalty benar. Kandidat grid harus memuat posisi port, batas obstacle yang telah diberi clearance, serta lane eksternal.
- Prioritas rute: main flow, cabang, long edge, feedback, dengan ID stabil sebagai tie-breaker. Gunakan rip-up/reroute terbatas bila rute awal memblokir rute berikutnya.
- Biaya awal (tunable): `length / grid_step + 5*bends + 25*crossings + 40*shared_segments`. Node penetration adalah constraint keras, bukan biaya kecil. Crossing boleh jika tidak ada solusi yang lebih baik.
- Hapus waypoint kolinear yang redundant. Rounded corner opsional, hanya jika smoothing tidak mengurangi clearance.
- Jika tidak ditemukan rute, perluas region/lane dan jalankan ulang. Jangan menggambar garis yang menembus node sebagai fallback tersembunyi.

Jika memakai Graphviz/ELK paths yang sudah memenuhi kriteria, tidak perlu membangun router A* sendiri. Validasi geometry tetap wajib.

## 8. Design system dan ukuran minimum

Semua nilai berikut adalah baseline dalam logical pixel pada scene 100% (bukan pixel fisik monitor atau inch Graphviz). Sesuaikan setelah mengukur font aktual. Untuk backend berbasis point/inch, konversikan dengan benar.

| Parameter | Default awal |
| --- | ---: |
| Place diameter | 34 px |
| Visible transition min width | 112 px |
| Visible transition min height | 42 px |
| Silent transition | 18 × 42 px |
| Label font | 14 px (sekitar 10.5 pt pada 96 DPI) |
| Place/weight label font | 12 px |
| Transition label max wrap width | 190 px |
| Internal padding horizontal | 12 px |
| Internal padding vertical | 8 px |
| Rank gap horizontal (antar boundary) | 72 px |
| Node gap vertical (antar boundary) | 44 px |
| Edge-to-unrelated-node clearance | 10 px |
| Lane / parallel edge spacing | 14 px |
| Label clearance | 6 px |
| Loop lane spacing | 24 px |
| Component gap | 80 px |
| Scene padding | 40 px |
| Arc stroke | 1.5 px |
| Node stroke | 1.5 px |
| Arrowhead length | 8 px |

Tentukan `LayoutConfig` yang menyimpan nilai di atas dan gunakan dalam semua backend. Untuk Graphviz, nilai `ranksep=0.75` dan `nodesep=0.50` merupakan baseline setara sekitar 72 dan 48 logical px pada 96 DPI. Keduanya bukan jaminan clearance label/arc.

### 8.1 Palet visual default (light theme)

| Elemen | Warna |
| --- | --- |
| Canvas | `#FFFFFF` |
| Visible transition / place fill | `#FFFFFF` |
| Node outline | `#334155` |
| Text | `#111827` |
| Arc | `#475569` |
| Silent transition | `#334155` |
| Token | `#111827` |
| Selection / hover | `#2563EB` |
| Enabled transition (simulation) | `#15803D` |
| Error / diagnostic | `#B91C1C` |

Gunakan font sistem seperti Segoe UI, Arial, atau font yang sudah ada. Hindari gradient, shadow besar, efek 3D, dan warna berbeda untuk setiap aktivitas. Warna tidak boleh menjadi satu-satunya pembeda status. Jika GUI sudah memiliki dark theme, pertahankan dukungannya dengan palet yang kontras.

### 8.2 Label dan token

- Label transition berada di tengah rectangle, dapat multi-line, tidak terpotong. Jangan menghilangkan label aktivitas utama pada zoom normal.
- Place ID teknis seperti `p_123` disembunyikan secara default bila bukan informasi penting; tampilkan pada tooltip atau mode debug. Label place yang bermakna dapat tampil di luar dengan ruang yang telah disediakan layout.
- Jangan gunakan ellipsis sebagai solusi utama. Untuk label luar biasa panjang, boleh wrap terbatas dengan tooltip/inspector teks lengkap; ukuran node tetap harus mencukupi label yang terlihat.
- Untuk 1 token, gunakan satu titik. Untuk 2–4 token, tampilkan titik yang tidak bertabrakan. Untuk jumlah lebih besar, tampilkan angka yang jelas (legend menjelaskan angka = jumlah token). Token tidak boleh terpotong atau keluar dari place.
- Bedakan current marking dari target final marking melalui outline/legend. Jangan mengarang token pada source/sink jika marking tidak tersedia.

## 9. GUI dan navigasi

Pertahankan framework GUI yang sudah ada. Jika memakai Qt, `QGraphicsScene/QGraphicsView` dapat memisahkan scene coordinates dari viewport dan mendukung hit testing, zoom/pan, dan SVG export. Pada Tkinter gunakan Canvas dan transformasi koordinat yang konsisten. Matplotlib dapat dipertahankan untuk viewer sederhana bila mendukung kualitas dan interaksi yang diperlukan.

Susunan yang disarankan (adaptasi layout existing):

```text
+------------------------------------------------------------------+
| Petri Net   Fit   Zoom − / +   100%   Relayout   Export           |
+------------------------------------------------------------------+
|                                                                  |
|                      DIAGRAM VIEWPORT                            |
|          horizontal/vertical scroll atau pan bila perlu          |
|                                                                  |
+------------------------------------------------------------------+
| Places: n | Transitions: n | Arcs: n | Layout: OK / warning         |
+------------------------------------------------------------------+
```

- `Fit to view` menampilkan semua isi scene termasuk label, loop, dan arrowhead; jangan memaksa fit pada setiap perubahan token.
- Zoom berpusat pada cursor; default rentang 10–400% dan fit dapat melampaui batas bawah jika memang diperlukan untuk overview. Sediakan 100% actual scale. Pertahankan ukuran teks terbaca pada zoom normal; overview besar boleh kecil selama zoom mudah.
- Pan dengan middle mouse atau space+drag sesuai platform. Scrollbar sebagai alternatif.
- Resize window mengubah viewport, bukan menghitung ulang posisi node tanpa kebutuhan.
- Seleksi node menyorot arc incoming/outgoing tanpa mengubah topologi; tooltip menampilkan ID, label lengkap, tipe, bobot arc atau marking relevan.
- Tombol reset/relayout tidak menghapus hasil process discovery maupun current marking.
- Simulasi token, jika sudah ada, hanya update token dan highlight, bukan recompute layout per firing.
- Jangan memindahkan seluruh model akibat hover atau selection.
- Mode debug opsional: tampilkan node ID, rank, bounding box, collision dan crossing.
- Ekspor SVG vector untuk diagram tajam, PNG dengan resolusi memadai jika sudah didukung; ekspor harus mencakup keseluruhan scene, bukan area viewport saja kecuali ada mode terpisah.

## 10. Validasi kualitas geometri

Buat validator yang terpisah dari renderer, dapat dijalankan melalui unit test tanpa membuka GUI bila memungkinkan.

### 10.1 Hard constraints

| Metrik | Target |
| --- | --- |
| Perubahan node/arc/model | 0 |
| Node overlap | 0 |
| Label–label overlap yang tidak disengaja | 0 |
| Label–unrelated-node overlap | 0 |
| Arc menembus node yang tidak terkait | 0 |
| Arc menembus label yang tidak terkait | 0 |
| Arc memasuki ulang interior source/target di luar attachment | 0 |
| Label terpotong | 0 |
| Arc hilang / salah arah / salah endpoint | 0 |
| Clipping pada batas scene/export | 0 |
| Arc bertumpuk hingga tidak bisa dibedakan | 0 |

Internal label pemilik node, token pada place, dan attachment arc di boundary merupakan kontak/overlap yang disengaja. Jangan menghitungnya sebagai error. Kontak antar-edge pada port yang sama juga perlu dibedakan dari segmen bertumpuk yang ambigu.

### 10.2 Soft metrics

Ukur jumlah edge crossing, jumlah bend, total edge length, shared segment length, clearance violation, ukuran scene, dan arah main flow. Crossing diminimalkan, bukan dipaksakan nol pada graf nonplanar. Gunakan toleransi numerik yang konsisten, misalnya `epsilon=0.5 logical px` untuk tes perpotongan, dan jangan menutup pelanggaran nyata menggunakan toleransi besar.

Implementasi validator:

- Node overlap: rectangle intersection sebagai broad phase, lalu uji bentuk sebenarnya bila perlu; untuk label gunakan bounds aktual.
- Edge intersection: uji segmen terhadap shape/label yang diperluas; flatten Bézier secara adaptif dengan toleransi terkontrol dan periksa arrowhead polygon juga. Endpoint touch yang sah dikecualikan.
- Crossing: perpotongan interior antar-arc; kecualikan attachment bersama yang sah; ukur shared segments secara terpisah.
- Scene bounds: union node, stroke, label, token, semua path, arrowhead, dan dekorasi; tambah padding.
- Validasi mapping ID 1:1. Bandingkan multiset arc, bukan hanya pasangan endpoint dalam `set`.
- Untuk graf besar gunakan spatial index/grid/R-tree agar collision detection tidak selalu O(n²).

Contoh hasil diagnostik (format ilustratif):

```json
{
  "node_count": 15,
  "arc_count": 18,
  "semantic_mismatches": 0,
  "node_overlaps": 0,
  "label_overlaps": 0,
  "edge_node_intersections": 0,
  "edge_label_intersections": 0,
  "ambiguous_shared_segments": 0,
  "edge_crossings": 2,
  "clipped_items": 0,
  "status": "pass_with_crossings"
}
```

### 10.3 Retry dan pemilihan layout terbaik

```python
# Pseudocode; adaptasikan dengan backend dan data model aktual.
candidates = []
for profile in layout_profiles:  # bounded: misalnya 4–6 profil
    result = engine.layout(net, metrics, profile)
    result = route_if_needed(result, profile)
    result.diagnostics = validate_geometry(net, result)
    candidates.append(result)
    if meets_hard_constraints(result) and crossings(result) == 0:
        break

valid = [r for r in candidates if meets_hard_constraints(r)]
if valid:
    chosen = min(valid, key=soft_score)
else:
    # Jangan klaim layout sukses. Pertahankan tampilan lama yang valid bila ada.
    # Tawarkan preview best-effort yang diberi warning jika memang diperlukan.
    chosen = report_failure_and_select_preview(candidates)
```

Profil awal dapat mengubah ranksep/nodesep bertahap (1.0×, 1.3×, 1.6×), mempertimbangkan rute polyline/spline, atau port/lane berbeda pada custom router. Jangan mengulang tanpa batas. Hard constraints tidak boleh ditukar dengan jumlah crossing lebih rendah. Soft score dapat memakai tuple `(crossings, ambiguous_clearance, bends, length, area)` atau normalisasi biaya yang didokumentasikan; pilih stabil dan dapat dijelaskan.

## 11. Test fixtures wajib

Buat fixture sintetis kecil, tanpa ketergantungan pada log eksternal. Format: node `p:*` adalah place, `t:*` adalah transition. Setiap tuple adalah directed arc dengan bobot default 1. Initial marking `{'p:i': 1}` dan final marking `{'p:o': 1}`.

### 11.1 Sequence

```text
p:i -> t:A -> p:1 -> t:B -> p:2 -> t:C -> p:o
```

Expected: 4 places, 3 transitions, 6 arcs, 0 crossing, satu baseline. Trace `A B C`.

### 11.2 XOR

```text
p:i -> t:A -> p:1
p:1 -> t:B -> p:2
p:1 -> t:C -> p:2
p:2 -> t:D -> p:o
```

Expected: 4 places, 4 transitions, 8 arcs, 0 crossing. Trace `A B D`, `A C D`.

### 11.3 AND

```text
p:i -> t:A
 t:A -> p:1 -> t:B -> p:3 -> t:D
 t:A -> p:2 -> t:C -> p:4 -> t:D
 t:D -> p:o
```

Expected: 6 places, 4 transitions, 10 arcs, 0 crossing. Trace `A B C D`, `A C B D`.

### 11.4 Loop

```text
p:i -> t:A -> p:1 -> t:B -> p:2 -> t:D -> p:o
p:2 -> t:C -> p:1
```

Expected: 4 places, 4 transitions, 8 arcs, 0 crossing dapat dicapai. Trace `A B D`, `A B C B D`.

### 11.5 Gabungan AND + loop + XOR (studi kasus order fulfillment)

Aktivitas: A menerima pesanan; B verifikasi pembayaran; C menyiapkan barang; D quality control; E perbaikan; F pengiriman; G pembatalan. `t:join` merupakan silent transition dengan `label=None`.

```text
p:i -> t:A
 t:A -> p:1 -> t:B -> p:3 -> t:join
 t:A -> p:2 -> t:C -> p:4 -> t:join
 t:join -> p:5 -> t:D -> p:6
 p:6 -> t:E -> p:5
 p:6 -> t:F -> p:o
 p:6 -> t:G -> p:o
```

Expected: 8 places, 8 transitions (7 visible + 1 silent), 18 arcs. Model planar dengan target 0 crossing dan 0 hard violations.

| Trace ID | Visible activities |
| --- | --- |
| 001 | A B C D F |
| 002 | A C B D F |
| 003 | A B C D E D F |
| 004 | A C B D G |
| 005 | A B C D E D G |
| 006 | A C B D E D E D F |

Uji invalid trace: `A B D F`, `A B C D E F`, `A B C D F G`. Untuk validasi trace dengan silent transition gunakan PM4Py replay/alignment atau eksplorasi marking dengan batas langkah/state; jangan menganggap urutan visible langsung sama dengan firing sequence.

### 11.6 Edge cases dan stress tests

| Fixture | Kriteria |
| --- | --- |
| Label panjang, kata tanpa spasi, Unicode | Wrap benar, full text tersedia, tidak terpotong |
| Duplicate transition label | Kedua ID dan konektivitas tetap unik |
| Silent transition dan optional branch | Bentuk kecil jelas, trace tanpa τ tetap valid |
| Parallel branch berbeda panjang (3+ branch) | Tidak ada overlap, join dapat ditelusuri |
| Nested branch, nested loop | Feedback tidak menghalangi alur utama |
| Place-transition reciprocal arcs | Kedua arah terlihat jelas |
| Weighted arc dan marking >1 | Bobot serta token tidak bertabrakan |
| Multiple initial/final places | Marking sesuai data asli, tidak disederhanakan |
| Disconnected component / isolated node | Tidak hilang; warning bila perlu |
| Graf nonplanar / K3,3 bipartite | Crossing boleh tersisa; tidak ada edge yang hilang atau menembus unrelated node |
| 50, 100, 250, 500 node | Ukur runtime, collision, memori dan usability; jangan mengarang hasil |
| Resize, zoom, pan, export | Tidak ada clipping; model tetap sama |
| Invalid arc P→P, T→T, dangling endpoint | Validator menolak dengan pesan jelas |
| Empty model, no marking, Graphviz unavailable | Error/empty state yang terkontrol |

Untuk K3,3 gunakan 3 place, 3 transition dan semua sembilan arc place→transition sebagai fixture geometri, bukan contoh workflow net sound. Jangan menolak graf valid hanya karena bukan workflow net.

## 12. Performance dan stability

- Cache layout dengan fingerprint dari ID node, label, arc direction/weight, initial/final marking bila memengaruhi styling, konfigurasi, dan ukuran/font metrics. Current marking dinamis tidak perlu menginvalidasi layout selama footprint tetap.
- Jangan memakai `id(obj)` atau random hash sebagai ID persisten. Jika model sumber belum punya ID stabil, buat mapping yang stabil selama lifecycle dan simpan bila diperlukan lintas sesi. Duplicate labels tidak boleh menjadi key.
- Jalankan layout mahal di worker yang sesuai framework bila diperlukan; render/scene mutation dilakukan pada GUI thread. Abaikan hasil worker yang stale jika model berganti; sediakan timeout/cancel bila memungkinkan.
- Batasi retry dan subprocess timeout. Gunakan argumen subprocess tanpa `shell=True` dan escape label melalui API Graphviz; jangan menyisipkan data mentah ke DOT/HTML.
- Tetapkan target awal di mesin developer: model ≤100 node idealnya sekitar ≤1 s untuk layout utama; 500 node target awal ≤5 s bila feasible. Ini sasaran benchmark, bukan hasil pengukuran atau jaminan lintas mesin. Laporkan median/p95, hardware, versi backend, dan jumlah arc. Jangan membekukan GUI untuk mencapai target.
- Jika model sangat padat, sediakan overview, search, highlight jalur, atau mode filter eksplisit jika dibutuhkan; jangan menyembunyikan aktivitas/arc pada tampilan lengkap secara diam-diam.
- Uji determinisme: model, font, backend version, dan config yang sama harus menghasilkan layout stabil pada rerun. Jangan menuntut koordinat identik lintas platform/version yang berbeda.

## 13. Tahapan implementasi

### Phase 1 — Semantic integrity dan baseline

- Audit, dokumentasi masalah, fixture, screenshot before, dan regression test topologi.
- Pisahkan model adapter dan style config. Pastikan identitas arc dan node benar.

### Phase 2 — Layout engine

- Integrasikan atau perbaiki hierarchical layout `dot`/backend yang sudah sesuai.
- Ukur node/label, gunakan LR, rank separation, dan deterministic ordering.
- Pastikan split/join dan loop tidak saling menutup.

### Phase 3 — Routing dan validasi

- Gunakan path backend secara utuh. Implementasikan custom route hanya bila diperlukan.
- Buat validator collision, perbaiki arrowhead, label, dan retry profile.
- Jalankan fixture dasar serta case gabungan hingga semua hard constraints lolos.

### Phase 4 — Renderer dan GUI

- Terapkan visual style konsisten, zoom/pan/fit, tooltips, dan export bounds.
- Pertahankan selection dan simulasi yang sudah ada.
- Hindari rerender/recompute yang tidak perlu.

### Phase 5 — Regression dan laporan

- Jalankan seluruh fixture, benchmark, dan test dataset nyata yang tersedia.
- Simpan screenshot before/after pada zoom/viewport sama untuk perbandingan yang adil.
- Laporkan perubahan file, dependencies, test commands, metrics dan keterbatasan yang masih ada.

## 14. Definition of Done

- [ ] Seluruh topology, label, bobot, marking, dan fitur existing tidak mengalami regresi.
- [ ] Sequence, XOR, AND, loop, optional branch, dan case gabungan lolos validasi semantik/geometri.
- [ ] Tidak ada overlap node/label yang tidak disengaja, arc menembus node/label, atau clipping pada fixture wajib.
- [ ] Crossing nol pada fixture sederhana/terstruktur yang ditentukan; crossing tersisa pada graf kompleks diminimalkan dan dicatat.
- [ ] Arrowhead terlihat jelas, tepat pada boundary, dan arah arc benar.
- [ ] Duplicate label, weighted arc, silent transition, dan multi-token tampil dengan benar.
- [ ] Pan, zoom, fit, resize, dan export berjalan tanpa merusak diagram.
- [ ] Layout tidak berubah ketika hanya selection atau current marking berubah.
- [ ] Tidak ada fitur existing yang dihapus diam-diam; failure tidak disembunyikan.
- [ ] Ada test otomatis, screenshot before/after, dan laporan benchmark aktual untuk kasus yang tersedia.

## 15. Deliverable Codex

Setelah membaca spesifikasi ini, Codex harus menghasilkan perubahan kode nyata di repository (bukan hanya proposal), disertai:

1. Ringkasan akar masalah berdasarkan audit kode.
2. Daftar file yang diubah dan alasan setiap perubahan.
3. Engine/konfigurasi yang dipilih dan alasan teknis; dokumentasi dependency/setup jika berubah.
4. Test fixture dan hasil test aktual, termasuk laporan validator.
5. Screenshot before/after pada contoh representatif jika environment mendukung GUI.
6. Daftar keterbatasan dan pekerjaan yang belum lolos; jangan menyatakan semua lulus jika belum diuji.
7. Cara menjalankan aplikasi dan test sesuai repository.

**Instruksi akhir:** prioritaskan perbaikan layout yang benar-benar terukur, bukan styling saja. Jangan memaksakan semua graf masuk dalam satu layar, jangan memindahkan node secara acak, jangan menyederhanakan topologi secara diam-diam, dan jangan menutupi overlap dengan z-order. Jika kode lama sudah memakai engine yang memadai, optimalkan integrasi, node sizing, routing, dan validasinya sebelum mengganti dependency.

## 16. Referensi teknis

- Graphviz — Attributes: https://graphviz.org/doc/info/attrs.html
- Graphviz — Spline routing and limitations: https://graphviz.org/docs/attrs/splines/
- Graphviz — Plain output format: https://graphviz.org/docs/outputs/plain/
- Graphviz — JSON output: https://graphviz.org/docs/outputs/json/
- PM4Py — Petri net visualization implementation: https://processintelligence.solutions/pm4py/api/_modules/pm4py/visualization/petri_net/common/visualize.html
- Eclipse ELK — Layered algorithm: https://eclipse.dev/elk/reference/algorithms/org-eclipse-elk-layered.html
- Eclipse ELK — Layered pipeline: https://eclipse.dev/elk/blog/posts/2025/25-08-21-layered.html

Dokumen ini merupakan spesifikasi desain dan pengujian, bukan hasil audit aplikasi tertentu. Source code, screenshot GUI yang bermasalah, framework, dan dataset asli belum disertakan; semua konfigurasi dan target performa adalah titik awal yang perlu divalidasi pada repository aktual.
