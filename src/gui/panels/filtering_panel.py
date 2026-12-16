from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pandas as pd
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from src.core.activity_options import activity_choices
from src.core.event_store import CASE_ID_COLUMN, EventStore
from src.core.filtering import (
    FILTER_ACTIVITY_PREFIX,
    FILTER_CASE_ACTIVITY,
    FILTER_CASE_ATTRIBUTE_RANGE,
    FILTER_LIFECYCLE,
    FILTER_START_END,
    FILTER_TIME_START_MONTH,
    FILTER_TOP_VARIANTS,
    FilterError,
    FilterRequest,
    FilterResult,
    apply_filter,
    export_filtered_xes,
)
from src.gui.common import (
    MetricCard,
    PageHeader,
    PrimaryButton,
    SearchField,
    SecondaryButton,
    SectionCard,
    StatusBanner,
)
from src.gui.panels.case_explorer_panel import DataFrameTableModel

Runner = Callable[[Callable[[], object], Callable[[object], None]], object]

PROTECTED_SUBLOG_NAME = "bpic2012_a.xes"

FILTER_CHOICES: tuple[tuple[str, str, str], ...] = (
    (
        FILTER_ACTIVITY_PREFIX,
        "1. Activity Filtering (Awalan Aktivitas)",
        "Sumber: Log Asli · Pertahankan hanya event berawalan tertentu (mis. A_), lalu simpan BPIC2012_A.xes.",
    ),
    (
        FILTER_LIFECYCLE,
        "2. Lifecycle Filtering (Transisi Lifecycle)",
        "Sumber: Log Asli · Pertahankan hanya event dengan lifecycle tertentu (mis. COMPLETE).",
    ),
    (
        FILTER_CASE_ATTRIBUTE_RANGE,
        "3. Case Attribute Filtering (Rentang Numerik)",
        "Sumber: Log Asli · Pertahankan seluruh case dengan atribut numerik dalam rentang inklusif (mis. AMOUNT_REQ 10000–20000).",
    ),
    (
        FILTER_CASE_ACTIVITY,
        "4. Case Activity Filtering (Case Mengandung Aktivitas)",
        "Sumber: Log Asli · Pertahankan seluruh event pada case yang mengandung aktivitas target (mis. A_APPROVED).",
    ),
    (
        FILTER_START_END,
        "5. Start & End Activity Filtering",
        "Sumber: BPIC2012_A.xes · Muat BPIC2012_A.xes terlebih dahulu, lalu saring case berdasarkan aktivitas awal & akhir.",
    ),
    (
        FILTER_TIME_START_MONTH,
        "6. Time Filtering (Bulan Mulai Case - Zona Waktu Asli)",
        "Sumber: Log Asli · Pertahankan semua event pada case yang event pertamanya terjadi di bulan & tahun target.",
    ),
    (
        FILTER_TOP_VARIANTS,
        "7. Variant Filtering (Top-K Process Variants)",
        "Sumber: Log Asli · Pertahankan case yang termasuk dalam K process variant dengan frekuensi tertinggi.",
    ),
)


class FilteringPanel(QWidget):
    """Panel demonstrasi 7 fungsi filtering event log dan bukti analisis UAS."""

    open_case_requested = Signal(str, list)
    state_changed = Signal(str)

    def __init__(
        self,
        runner: Runner | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._runner = runner
        self._store: EventStore | None = None
        self._result: FilterResult | None = None
        self._generation = 0
        self._running = False

        # ---- Header & tombol aksi utama ---------------------------------
        self.apply_button = PrimaryButton("Terapkan Filter", "analytics")
        self.reset_button = SecondaryButton("Reset Filter", "reset")
        self.save_xes_button = SecondaryButton("Simpan Sublog XES", "export")

        self.header = PageHeader(
            "Event Log Filtering",
            "Saring event log secara independen, tampilkan ringkasan metrik & variant, simpan sublog XES, dan periksa bukti analisis.",
        )
        self.header.actions.addWidget(self.reset_button)
        self.header.actions.addWidget(self.save_xes_button)
        self.header.actions.addWidget(self.apply_button)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setVisible(False)
        self.status_banner = StatusBanner("Impor berkas event log XES terlebih dahulu.")

        # ---- Kartu konfigurasi filter -----------------------------------
        self.config_card = SectionCard(
            "Konfigurasi Filtering",
            "Setiap filter membaca langsung dari dataset aktif (tanpa menimpanya) agar tetap independen.",
        )
        self.mode_combo = QComboBox()
        for mode_id, label, _hint in FILTER_CHOICES:
            self.mode_combo.addItem(label, mode_id)
        self.mode_hint = QLabel("")
        self.mode_hint.setProperty("role", "sectionSubtitle")
        self.mode_hint.setWordWrap(True)

        self.param_stack = QStackedWidget()
        self._build_parameter_forms()

        mode_form = QFormLayout()
        mode_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        mode_form.addRow("Jenis Filter", self.mode_combo)
        self.config_card.body.addLayout(mode_form)
        self.config_card.body.addWidget(self.mode_hint)
        self.config_card.body.addWidget(self.param_stack)

        # ---- 4 Kartu KPI Wajib Soal A -----------------------------------
        self.case_card = MetricCard("Jumlah Case", "–", "dari dataset aktif")
        self.event_card = MetricCard("Jumlah Event", "–", "event hasil filter")
        self.activity_card = MetricCard("Aktivitas Unik", "–", "concept:name unik")
        self.variant_card = MetricCard("Process Variant", "–", "urutan trace unik")

        metrics_grid = QGridLayout()
        metrics_grid.setSpacing(12)
        for col, card in enumerate(
            (self.case_card, self.event_card, self.activity_card, self.variant_card)
        ):
            metrics_grid.addWidget(card, 0, col)

        # ---- Kartu Bukti & Jawaban Analisis -----------------------------
        self.analysis_card = SectionCard(
            "Jawaban Analisis & Bukti Aplikasi",
            "Ringkasan analitik dan tabel bukti dari hasil filtering aktif.",
        )
        self.analysis_summary = QLabel("Jalankan filter untuk menampilkan hasil analisis.")
        self.analysis_summary.setWordWrap(True)
        self.analysis_summary.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )

        self.evidence_model = DataFrameTableModel(self)
        self.evidence_table = QTableView()
        self._setup_table_view(self.evidence_table, self.evidence_model)
        self.open_case_button = SecondaryButton("Buka Case di Case Explorer", "explorer")
        self.open_case_button.setEnabled(False)

        self.analysis_card.body.addWidget(self.analysis_summary)
        self.analysis_card.body.addWidget(self.evidence_table)
        self.analysis_card.body.addWidget(self.open_case_button)

        # ---- Kartu Data Event Log Hasil Filtering -----------------------
        self.log_card = SectionCard(
            "Data Event Log Hasil Filtering",
            "Menampilkan baris event pada sublog hasil filtering.",
        )
        self.log_search = SearchField("Cari Case ID pada data event log hasil filter...")
        self.log_model = DataFrameTableModel(self)
        self.log_table = QTableView()
        self._setup_table_view(self.log_table, self.log_model)
        self.log_card.body.addWidget(self.log_search)
        self.log_card.body.addWidget(self.log_table)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self.analysis_card)
        splitter.addWidget(self.log_card)
        splitter.setStretchFactor(0, 2)
        splitter.setStretchFactor(1, 3)

        # ---- Layout utama -----------------------------------------------
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)
        layout.addWidget(self.header)
        layout.addWidget(self.progress)
        layout.addWidget(self.status_banner)
        layout.addWidget(self.config_card)
        layout.addLayout(metrics_grid)
        layout.addWidget(splitter, 1)

        # ---- Koneksi sinyal ---------------------------------------------
        self.mode_combo.currentIndexChanged.connect(self._on_mode_changed)
        self.apply_button.clicked.connect(self.run_filter)
        self.reset_button.clicked.connect(self.reset_result)
        self.save_xes_button.clicked.connect(self.save_xes)
        self.log_search.textChanged.connect(self._filter_log_rows)
        self.evidence_table.selectionModel().selectionChanged.connect(
            self._refresh_open_case_button
        )
        self.log_table.selectionModel().selectionChanged.connect(
            self._refresh_open_case_button
        )
        self.open_case_button.clicked.connect(self._emit_open_case)

        self._on_mode_changed()
        self._refresh_controls()

    # ---- Pembuatan form parameter 7 filter ------------------------------
    def _build_parameter_forms(self) -> None:
        # 1. Activity prefix (A.1)
        p1 = QWidget()
        f1 = QFormLayout(p1)
        self.prefix_input = QLineEdit("A_")
        self.a1_target_input = QLineEdit("A_CANCELLED")
        f1.addRow("Awalan aktivitas:", self.prefix_input)
        f1.addRow("Aktivitas analisis:", self.a1_target_input)
        self.param_stack.addWidget(p1)

        # 2. Lifecycle transition (A.2)
        p2 = QWidget()
        f2 = QFormLayout(p2)
        self.lifecycle_combo = QComboBox()
        self.lifecycle_combo.setEditable(True)
        self.lifecycle_combo.addItem("COMPLETE")
        f2.addRow("Lifecycle transition:", self.lifecycle_combo)
        self.param_stack.addWidget(p2)

        # 3. Case attribute numeric range (A.3)
        p3 = QWidget()
        f3 = QFormLayout(p3)
        self.attr_name_input = QLineEdit("AMOUNT_REQ")
        self.min_amount_spin = QDoubleSpinBox()
        self.min_amount_spin.setRange(0.0, 1_000_000_000.0)
        self.min_amount_spin.setDecimals(2)
        self.min_amount_spin.setValue(10_000.0)
        self.max_amount_spin = QDoubleSpinBox()
        self.max_amount_spin.setRange(0.0, 1_000_000_000.0)
        self.max_amount_spin.setDecimals(2)
        self.max_amount_spin.setValue(20_000.0)
        self.a3_target_input = QLineEdit("A_APPROVED")
        range_row = QHBoxLayout()
        range_row.addWidget(self.min_amount_spin)
        range_row.addWidget(QLabel("s.d. (inklusif)"))
        range_row.addWidget(self.max_amount_spin)
        f3.addRow("Atribut case:", self.attr_name_input)
        f3.addRow("Rentang nilai:", range_row)
        f3.addRow("Aktivitas disetujui:", self.a3_target_input)
        self.param_stack.addWidget(p3)

        # 4. Case activity contains (A.4)
        p4 = QWidget()
        f4 = QFormLayout(p4)
        self.case_act_combo = QComboBox()
        self.case_act_combo.setEditable(True)
        self.case_act_combo.setCurrentText("A_APPROVED")
        self.missing_act_combo = QComboBox()
        self.missing_act_combo.setEditable(True)
        self.missing_act_combo.setCurrentText("O_ACCEPTED")
        f4.addRow("Case mengandung aktivitas:", self.case_act_combo)
        f4.addRow("Cek ketiadaan aktivitas:", self.missing_act_combo)
        self.param_stack.addWidget(p4)

        # 5. Start & End activity (A.5)
        p5 = QWidget()
        f5 = QFormLayout(p5)
        self.start_act_combo = QComboBox()
        self.start_act_combo.setEditable(True)
        self.start_act_combo.setCurrentText("A_SUBMITTED")
        self.end_act_combo = QComboBox()
        self.end_act_combo.setEditable(True)
        self.end_act_combo.setCurrentText("A_DECLINED")
        self.a5_contains_combo = QComboBox()
        self.a5_contains_combo.setEditable(True)
        self.a5_contains_combo.setCurrentText("A_PREACCEPTED")
        f5.addRow("Start activity:", self.start_act_combo)
        f5.addRow("End activity:", self.end_act_combo)
        f5.addRow("Analisis mengandung:", self.a5_contains_combo)
        self.param_stack.addWidget(p5)

        # 6. Time filtering - start month in original timezone (A.6)
        p6 = QWidget()
        f6 = QFormLayout(p6)
        self.year_spin = QSpinBox()
        self.year_spin.setRange(1970, 2100)
        self.year_spin.setValue(2011)
        self.month_spin = QSpinBox()
        self.month_spin.setRange(1, 12)
        self.month_spin.setValue(11)
        ym_row = QHBoxLayout()
        ym_row.addWidget(QLabel("Tahun:"))
        ym_row.addWidget(self.year_spin)
        ym_row.addWidget(QLabel("Bulan (1-12):"))
        ym_row.addWidget(self.month_spin)
        ym_row.addStretch(1)
        f6.addRow("Waktu mulai case (zona waktu asli):", ym_row)
        self.param_stack.addWidget(p6)

        # 7. Variant filtering Top-K (A.7)
        p7 = QWidget()
        f7 = QFormLayout(p7)
        self.top_k_spin = QSpinBox()
        self.top_k_spin.setRange(1, 1000)
        self.top_k_spin.setValue(5)
        self.a7_target_input = QLineEdit("A_DECLINED")
        f7.addRow("Jumlah Top-K Variant:", self.top_k_spin)
        f7.addRow("Aktivitas ditolak:", self.a7_target_input)
        self.param_stack.addWidget(p7)

        # Reset hasil lama bila parameter berubah (anti-stale)
        for line_edit in (
            self.prefix_input,
            self.a1_target_input,
            self.attr_name_input,
            self.a3_target_input,
            self.a7_target_input,
        ):
            line_edit.textChanged.connect(self._invalidate_active_result)
        for combo in (
            self.lifecycle_combo,
            self.case_act_combo,
            self.missing_act_combo,
            self.start_act_combo,
            self.end_act_combo,
            self.a5_contains_combo,
        ):
            combo.currentTextChanged.connect(self._invalidate_active_result)
        for spin in (
            self.min_amount_spin,
            self.max_amount_spin,
            self.year_spin,
            self.month_spin,
            self.top_k_spin,
        ):
            spin.valueChanged.connect(self._invalidate_active_result)

    # ---- Kontrak publik untuk MainWindow --------------------------------
    @property
    def selected_mode(self) -> str:
        return str(self.mode_combo.currentData())

    def set_store(self, store: EventStore | None) -> None:
        """Terima dataset aktif baru dan perbarui pilihan dropdown."""
        self._store = store
        self._populate_store_choices(store)
        self.reset_result()

    def reset_result(self) -> None:
        """Bersihkan hasil filter aktif tanpa mengubah dataset asli."""
        self._generation += 1
        self._running = False
        self._result = None
        self.progress.setVisible(False)
        self._clear_output_views()
        if self._store is None:
            self.status_banner.set_idle("Impor berkas event log XES terlebih dahulu.")
            self.state_changed.emit("idle")
        else:
            file_name = self._store.metadata.get("file_name", "dataset aktif")
            self.status_banner.set_idle(
                f"Dataset aktif: {file_name}. Pilih jenis filter lalu klik 'Terapkan Filter'."
            )
            self.state_changed.emit("ready")
        self._refresh_controls()

    def build_request(self) -> FilterRequest:
        """Kumpulkan parameter dari form yang sedang aktif."""
        return FilterRequest(
            mode=self.selected_mode,
            activity_prefix=self.prefix_input.text().strip(),
            a1_target_activity=self.a1_target_input.text().strip(),
            lifecycle_value=self.lifecycle_combo.currentText().strip(),
            case_attribute=self.attr_name_input.text().strip(),
            min_value=float(self.min_amount_spin.value()),
            max_value=float(self.max_amount_spin.value()),
            a3_target_activity=self.a3_target_input.text().strip(),
            required_activity=self.case_act_combo.currentText().strip(),
            excluded_check_activity=self.missing_act_combo.currentText().strip(),
            start_activity=self.start_act_combo.currentText().strip(),
            end_activity=self.end_act_combo.currentText().strip(),
            a5_check_activity=self.a5_contains_combo.currentText().strip(),
            start_year=int(self.year_spin.value()),
            start_month=int(self.month_spin.value()),
            top_k=int(self.top_k_spin.value()),
            a7_target_activity=self.a7_target_input.text().strip(),
        )

    def run_filter(self) -> None:
        if self._running:
            return
        if self._store is None:
            self.status_banner.set_warning("Impor berkas event log XES terlebih dahulu.")
            return

        store = self._store
        request = self.build_request()
        self._generation += 1
        generation = self._generation
        self._result = None
        self._running = True
        self.progress.setVisible(True)
        self._clear_output_views(placeholder="…")
        self.status_banner.set_loading(f"Menjalankan {self.mode_combo.currentText()}…")
        self._refresh_controls()
        errors: list[BaseException] = []

        def job() -> FilterResult | None:
            try:
                return apply_filter(store, request)
            except BaseException as exc:
                errors.append(exc)
                return None

        def on_done(result: object) -> None:
            if generation != self._generation:
                return
            self._running = False
            self.progress.setVisible(False)
            if errors or not isinstance(result, FilterResult):
                self._apply_error(errors[0] if errors else RuntimeError("tanpa hasil filter"))
            else:
                self._render_result(result)
            self._refresh_controls()

        if self._runner is None:
            on_done(job())
            return
        try:
            self._runner(job, on_done)
        except Exception as exc:
            if generation == self._generation:
                self._running = False
                self.progress.setVisible(False)
                self._apply_error(exc)
                self._refresh_controls()

    def save_xes(self) -> None:
        """Simpan sublog hasil filter ke berkas XES dengan proteksi BPIC2012_A.xes."""
        if self._running or self._result is None:
            return

        default_name = (
            "BPIC2012_A.xes"
            if self.selected_mode == FILTER_ACTIVITY_PREFIX
            else "filtered_sublog.xes"
        )
        selected_path, _ = QFileDialog.getSaveFileName(
            self,
            "Simpan Sublog XES",
            default_name,
            "XES Event Log (*.xes)",
        )
        if not selected_path:
            return

        destination = Path(selected_path)
        if not destination.suffix:
            destination = destination.with_suffix(".xes")

        # Proteksi aturan UAS: jangan menimpa BPIC2012_A.xes dengan filter selain A.1!
        if (
            destination.name.lower() == PROTECTED_SUBLOG_NAME
            and self.selected_mode != FILTER_ACTIVITY_PREFIX
        ):
            self.status_banner.set_warning(
                "Ditolak: Jangan menimpa BPIC2012_A.xes dengan hasil filter selain Nomor 1 (Activity Filtering)."
            )
            return

        filtered_log = self._result.filtered_log
        generation = self._generation
        self._running = True
        self.progress.setVisible(True)
        self.status_banner.set_loading(f"Menyimpan sublog XES ke {destination.name}…")
        self._refresh_controls()
        errors: list[BaseException] = []

        def job() -> Path | None:
            try:
                return export_filtered_xes(filtered_log, destination)
            except BaseException as exc:
                errors.append(exc)
                return None

        def on_done(saved_path: object) -> None:
            if generation != self._generation:
                return
            self._running = False
            self.progress.setVisible(False)
            if errors or not isinstance(saved_path, Path):
                err = errors[0] if errors else RuntimeError("gagal menulis XES")
                self.status_banner.set_error(f"Gagal menyimpan XES: {err}")
            else:
                self.status_banner.set_success(f"Sublog XES berhasil disimpan: {saved_path}")
            self._refresh_controls()

        if self._runner is None:
            on_done(job())
            return
        self._runner(job, on_done)

    # ---- Helper internal ------------------------------------------------
    def _populate_store_choices(self, store: EventStore | None) -> None:
        choices = activity_choices(store)
        for combo, default_text in (
            (self.case_act_combo, "A_APPROVED"),
            (self.missing_act_combo, "O_ACCEPTED"),
            (self.start_act_combo, "A_SUBMITTED"),
            (self.end_act_combo, "A_DECLINED"),
            (self.a5_contains_combo, "A_PREACCEPTED"),
        ):
            combo.blockSignals(True)
            combo.clear()
            if choices:
                combo.addItems(choices)
            combo.setCurrentText(default_text)
            combo.blockSignals(False)

        self.lifecycle_combo.blockSignals(True)
        self.lifecycle_combo.clear()
        lifecycle_map = (
            store.metadata.get("lifecycle_values", {})
            if store is not None and isinstance(store.metadata, dict)
            else {}
        )
        lc_items = [k for k in lifecycle_map if k and k != "<kosong>"] or ["COMPLETE"]
        self.lifecycle_combo.addItems(lc_items)
        self.lifecycle_combo.setCurrentText("COMPLETE")
        self.lifecycle_combo.blockSignals(False)

    def _on_mode_changed(self) -> None:
        idx = self.mode_combo.currentIndex()
        if 0 <= idx < len(FILTER_CHOICES):
            self.param_stack.setCurrentIndex(idx)
            self.mode_hint.setText(FILTER_CHOICES[idx][2])
        self._invalidate_active_result()

    def _invalidate_active_result(self, *_args: object) -> None:
        if self._result is not None and not self._running:
            self.reset_result()

    def _render_result(self, result: FilterResult) -> None:
        self._result = result
        total_cases = int(self._store.metadata.get("case_count", 0)) if self._store else 0
        self.case_card.value.setText(f"{result.case_count:,}")
        self.case_card.support.setText(f"dari {total_cases:,} case dataset aktif")
        self.event_card.value.setText(f"{result.event_count:,}")
        self.activity_card.value.setText(f"{result.activity_count:,}")
        self.variant_card.value.setText(f"{result.variant_count:,}")

        self.analysis_summary.setText(result.analysis_summary)
        self.evidence_model.set_frame(result.evidence_df)
        self.log_model.set_frame(result.events_df)
        self._filter_log_rows(self.log_search.text())

        self.status_banner.set_success(
            f"Filtering selesai: {result.case_count:,} case, "
            f"{result.event_count:,} event, {result.activity_count:,} aktivitas unik, "
            f"{result.variant_count:,} variant."
        )
        self.state_changed.emit("filtered")

    def _apply_error(self, error: BaseException) -> None:
        self._result = None
        self._clear_output_views()
        msg = str(error) if isinstance(error, FilterError) else f"Filtering gagal: {error}"
        self.status_banner.set_error(msg)

    def _clear_output_views(self, placeholder: str = "–") -> None:
        for card in (self.case_card, self.event_card, self.activity_card, self.variant_card):
            card.value.setText(placeholder)
        self.analysis_summary.setText("Jalankan filter untuk menampilkan hasil analisis.")
        self.evidence_model.set_frame(pd.DataFrame())
        self.log_model.set_frame(pd.DataFrame())
        self.log_search.blockSignals(True)
        self.log_search.clear()
        self.log_search.blockSignals(False)
        self.open_case_button.setEnabled(False)

    def _filter_log_rows(self, text: str) -> None:
        needle = text.strip().casefold()
        frame = self.log_model.frame()
        if frame.empty or CASE_ID_COLUMN not in frame.columns:
            return
        col_idx = frame.columns.get_loc(CASE_ID_COLUMN)
        # Batasi penyembunyian baris interaktif agar tetap responsif
        limit = min(len(frame), 10_000)
        for row in range(limit):
            hidden = bool(needle) and needle not in str(frame.iat[row, col_idx]).casefold()
            self.log_table.setRowHidden(row, hidden)

    def _selected_case_id(self) -> str | None:
        for view, model in (
            (self.evidence_table, self.evidence_model),
            (self.log_table, self.log_model),
        ):
            sel = view.selectionModel()
            if sel is None or not sel.selectedRows():
                continue
            df = model.frame()
            row_idx = sel.selectedRows()[0].row()
            if not (0 <= row_idx < len(df)):
                continue
            for col_name in ("case_id", CASE_ID_COLUMN):
                if col_name in df.columns:
                    return str(df.iloc[row_idx][col_name])
        return None

    def _refresh_open_case_button(self, *_args: object) -> None:
        self.open_case_button.setEnabled(self._selected_case_id() is not None)

    def _emit_open_case(self) -> None:
        case_id = self._selected_case_id()
        if case_id is not None:
            self.open_case_requested.emit(case_id, [])

    def _refresh_controls(self) -> None:
        has_store = self._store is not None and not self._running
        self.apply_button.setEnabled(has_store)
        self.reset_button.setEnabled(not self._running)
        self.mode_combo.setEnabled(not self._running)
        self.param_stack.setEnabled(not self._running)
        self.save_xes_button.setEnabled(self._result is not None and not self._running)

    @staticmethod
    def _setup_table_view(view: QTableView, model: DataFrameTableModel) -> None:
        view.setModel(model)
        view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)