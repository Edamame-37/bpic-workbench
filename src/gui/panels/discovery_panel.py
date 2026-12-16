"""A2 - Panel Process Discovery (F09) untuk tiga algoritma PM4Py.

Kontrak untuk main window (A5), visualisasi (A3), dan evaluasi (A4):
    panel.set_store(store)                 # dataset baru / None -> semua hasil dihapus
    panel.model_discovered(DiscoveryResult)  # model baru siap dirender & dievaluasi
    panel.model_cleared()                  # model lama tidak berlaku (run baru/reset/ganti log)
    panel.discovery_failed(str)            # discovery gagal; pesan siap tampil
    panel.result                           # DiscoveryResult aktif atau None
    panel.history                          # riwayat eksekusi untuk dataset aktif

Contoh sambungan di main window:
    discovery.model_cleared.connect(lambda: petri_panel.clear())
    discovery.model_discovered.connect(lambda r: petri_panel.set_model(r.net, r.initial_marking, r.final_marking))
    discovery.model_discovered.connect(
        lambda r: evaluation.set_discovered_model(
            r.net, r.initial_marking, r.final_marking,
            model_name=r.model_name, log_override=r.log,
        )
    )
    discovery.discovery_failed.connect(evaluation.notify_discovery_failed)
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QProgressBar,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.core.discovery import (
    ALGORITHM_FUNCTIONS,
    ALGORITHM_LABELS,
    ALPHA,
    DEFAULT_PARAMETERS,
    HEURISTICS,
    INDUCTIVE,
    DiscoveryError,
    DiscoveryResult,
    discover,
    format_duration,
    format_parameters,
    pm4py_version,
    results_to_frame,
)
from src.core.event_store import EventStore
from src.gui.common import (
    MetricCard,
    PageHeader,
    PrimaryButton,
    SecondaryButton,
    SectionCard,
    StatusBanner,
)

Runner = Callable[
    [Callable[[], object], Callable[[object], None]],
    None,
]

DEFAULT_SUBSET_SIZE = 500
PARAMETER_NOTES = {
    ALPHA: "tanpa parameter tambahan.",
    HEURISTICS: "threshold default PM4Py untuk dependency, AND, dan loop dua langkah.",
    INDUCTIVE: "baseline, tanpa penyaringan noise.",
}


class DiscoveryPanel(QWidget):
    model_discovered = Signal(object)
    model_cleared = Signal()
    discovery_failed = Signal(str)

    def __init__(
        self,
        runner: Runner | None = None,
        parent: QWidget | None = None,
        *,
        show_header: bool = True,
    ) -> None:
        super().__init__(parent)
        self._runner = runner
        self._store: EventStore | None = None
        self._generation = 0
        self._running = False
        self.result: DiscoveryResult | None = None
        self.history: list[DiscoveryResult] = []

        # ---- header & status --------------------------------------------
        self.run_button = PrimaryButton("Jalankan Discovery", "analytics")
        self.reset_button = SecondaryButton("Reset Model", "reset")
        self.header = PageHeader(
            "Process Discovery",
            "F09 · Menemukan model Petri net dengan Alpha, Heuristics, dan Inductive Miner (PM4Py).",
        )
        self.header.actions.addWidget(self.reset_button)
        self.header.actions.addWidget(self.run_button)
        self.header.setVisible(show_header)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setVisible(False)
        self.status_banner = StatusBanner("Impor event log XES terlebih dahulu.")

        # ---- konfigurasi -------------------------------------------------
        self.config_card = SectionCard(
            "Konfigurasi Discovery",
            "Ketiga algoritma memakai event log dan urutan event yang sama. Satu model dijalankan pada satu waktu.",
        )
        self.algorithm_combo = QComboBox()
        for algorithm_id in (ALPHA, HEURISTICS, INDUCTIVE):
            self.algorithm_combo.addItem(ALGORITHM_LABELS[algorithm_id], algorithm_id)
        self.function_label = QLabel()
        self.function_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.parameter_label = QLabel()
        self.parameter_label.setWordWrap(True)
        self.version_label = QLabel(pm4py_version())

        self.subset_check = QCheckBox("Gunakan subset case (hanya bila seluruh log gagal/timeout)")
        self.subset_spin = QSpinBox()
        self.subset_spin.setRange(1, 10_000_000)
        self.subset_spin.setValue(DEFAULT_SUBSET_SIZE)
        self.subset_spin.setSuffix(" case pertama")
        self.subset_spin.setEnabled(False)
        subset_row = QHBoxLayout()
        subset_row.addWidget(self.subset_check)
        subset_row.addWidget(self.subset_spin)
        subset_row.addStretch(1)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        form.addRow("Algoritma", self.algorithm_combo)
        form.addRow("Fungsi PM4Py", self.function_label)
        form.addRow("Parameter aktif", self.parameter_label)
        form.addRow("Versi PM4Py", self.version_label)
        self.config_card.body.addLayout(form)
        self.config_card.body.addLayout(subset_row)

        # ---- metadata hasil ----------------------------------------------
        self.result_card = SectionCard(
            "Metadata Eksekusi",
            "Waktu discovery hanya mengukur pemanggilan fungsi PM4Py (tanpa impor XES dan render visualisasi).",
        )
        self.duration_card = MetricCard("Waktu discovery", "–", "detik")
        self.case_card = MetricCard("Case dievaluasi", "–", "")
        self.event_card = MetricCard("Event dievaluasi", "–", "")
        self.structure_card = MetricCard("Place / Transition", "–", "")
        metrics = QGridLayout()
        metrics.setSpacing(12)
        for col, card in enumerate(
            (self.duration_card, self.case_card, self.event_card, self.structure_card)
        ):
            metrics.addWidget(card, 0, col)
        self.metadata_table = QTableWidget(0, 2)
        self.metadata_table.setHorizontalHeaderLabels(["Atribut", "Nilai"])
        self._setup_table(self.metadata_table)
        self.metadata_table.setMinimumHeight(360)
        self.result_card.body.addLayout(metrics)
        self.result_card.body.addWidget(self.metadata_table)

        # ---- riwayat -----------------------------------------------------
        self.history_card = SectionCard(
            "Riwayat Eksekusi (dataset aktif)",
            "Untuk membandingkan Alpha, Heuristics, dan Inductive Miner pada log yang sama.",
        )
        self.history_table = QTableWidget(0, 0)
        self._setup_table(self.history_table)
        self.history_card.body.addWidget(self.history_table)

        embedded = QWidget()
        embedded_layout = QHBoxLayout(embedded)
        embedded_layout.setContentsMargins(0, 0, 0, 0)
        embedded_layout.addStretch(1)
        if not show_header:
            embedded_layout.addWidget(self.reset_button)
            embedded_layout.addWidget(self.run_button)
        embedded.setVisible(not show_header)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)
        layout.addWidget(self.header)
        layout.addWidget(self.progress)
        layout.addWidget(self.status_banner)
        layout.addWidget(embedded)
        layout.addWidget(self.config_card)
        layout.addWidget(self.result_card)
        layout.addWidget(self.history_card)
        layout.addStretch(1)

        self.algorithm_combo.currentIndexChanged.connect(self._on_algorithm_changed)
        self.subset_check.toggled.connect(self.subset_spin.setEnabled)
        self.run_button.clicked.connect(self.run)
        self.reset_button.clicked.connect(self.reset)

        self._on_algorithm_changed()
        self.reset()

    # ---- kontrak publik -------------------------------------------------
    @property
    def selected_algorithm(self) -> str:
        return str(self.algorithm_combo.currentData())

    def select_algorithm(self, algorithm: str) -> None:
        index = self.algorithm_combo.findData(algorithm)
        if index < 0:
            raise ValueError(f"Algoritma tidak dikenal: {algorithm!r}")
        self.algorithm_combo.setCurrentIndex(index)

    def set_store(self, store: EventStore | None) -> None:
        """Ganti dataset: model aktif dan riwayat lama dihapus."""
        self._store = store
        self.history = []
        self._render_history()
        if store is not None:
            self.subset_spin.setMaximum(max(1, int(store.events["case:concept:name"].nunique())))
        self.reset()

    def reset(self) -> None:
        """Buang model aktif (riwayat dataset ini tetap disimpan)."""
        self._generation += 1
        self._running = False
        self.progress.setVisible(False)
        had_model = self.result is not None
        self.result = None
        self._clear_result_view()
        if self._store is None:
            self.status_banner.set_idle("Impor event log XES terlebih dahulu.")
        else:
            self.status_banner.set_idle(
                "Dataset siap. Pilih algoritma lalu klik 'Jalankan Discovery'."
            )
        self._refresh_controls()
        if had_model:
            self.model_cleared.emit()

    def run(self) -> None:
        if self._running:
            return
        if self._store is None:
            self.status_banner.set_warning("Impor berkas event log XES terlebih dahulu.")
            return

        algorithm = self.selected_algorithm
        label = ALGORITHM_LABELS[algorithm]
        max_cases = self.subset_spin.value() if self.subset_check.isChecked() else None
        store = self._store

        # Model lama langsung tidak berlaku begitu run baru dimulai (anti-stale).
        had_model = self.result is not None
        self._generation += 1
        generation = self._generation
        self.result = None
        self._clear_result_view(placeholder="…")
        if had_model:
            self.model_cleared.emit()

        self._running = True
        self.progress.setVisible(True)
        self._refresh_controls()
        self.status_banner.set_loading(f"Menjalankan {label}…")
        errors: list[BaseException] = []

        def job() -> DiscoveryResult | None:
            try:
                return discover(store, algorithm, max_cases=max_cases)
            except BaseException as exc:  # dilaporkan lewat callback yang sama
                errors.append(exc)
                return None

        def on_done(result: object) -> None:
            if generation != self._generation:
                return  # dataset diganti / reset saat worker berjalan
            self._running = False
            self.progress.setVisible(False)
            if errors or not isinstance(result, DiscoveryResult):
                self._on_failed(label, errors[0] if errors else RuntimeError("tanpa hasil"))
            else:
                self._on_success(result)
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
                self._on_failed(label, exc)
                self._refresh_controls()

    # ---- internal -------------------------------------------------------
    def _on_success(self, result: DiscoveryResult) -> None:
        self.result = result
        self.history.append(result)
        self._render_result(result)
        self._render_history()
        scope = f" · {result.subset_label}" if result.subset_label else ""
        self.status_banner.set_success(
            f"{result.algorithm_label} selesai dalam {format_duration(result.duration_seconds)}{scope}."
        )
        self.model_discovered.emit(result)

    def _on_failed(self, label: str, error: BaseException) -> None:
        self.result = None
        self._clear_result_view()
        if isinstance(error, DiscoveryError):
            message = str(error)
        else:
            detail = str(error).strip()
            message = f"{label} gagal: {type(error).__name__}{': ' + detail if detail else ''}"
        hint = (
            " Coba aktifkan subset case (ukuran sama untuk ketiga algoritma) dan catat kendalanya."
            if not self.subset_check.isChecked()
            else ""
        )
        self.status_banner.set_error(message + hint)
        self.discovery_failed.emit(message)

    def _on_algorithm_changed(self, *_args) -> None:
        algorithm = self.selected_algorithm
        self.function_label.setText(ALGORITHM_FUNCTIONS[algorithm])
        params = format_parameters(DEFAULT_PARAMETERS[algorithm])
        self.parameter_label.setText(f"{params} — {PARAMETER_NOTES[algorithm]}")

    def _refresh_controls(self) -> None:
        ready = self._store is not None and not self._running
        self.run_button.setEnabled(ready)
        self.algorithm_combo.setEnabled(not self._running)
        self.subset_check.setEnabled(not self._running)
        self.subset_spin.setEnabled(not self._running and self.subset_check.isChecked())
        self.reset_button.setEnabled(not self._running)

    def _clear_result_view(self, placeholder: str = "–") -> None:
        for card in (self.duration_card, self.case_card, self.event_card, self.structure_card):
            card.value.setText(placeholder)
        self.case_card.support.setText("")
        self.event_card.support.setText("")
        self.structure_card.support.setText("")
        self.metadata_table.setRowCount(0)

    def _render_result(self, result: DiscoveryResult) -> None:
        self.duration_card.value.setText(f"{result.duration_seconds:.4f}")
        self.case_card.value.setText(f"{result.case_count:,}")
        self.case_card.support.setText(result.subset_label or "seluruh log")
        self.event_card.value.setText(f"{result.event_count:,}")
        self.structure_card.value.setText(f"{result.place_count} / {result.transition_count}")
        self.structure_card.support.setText(
            f"{result.silent_transition_count} silent · {result.arc_count} arc"
        )
        rows = result.metadata_rows()
        self.metadata_table.setRowCount(len(rows))
        for row, (key, value) in enumerate(rows):
            self.metadata_table.setItem(row, 0, QTableWidgetItem(key))
            self.metadata_table.setItem(row, 1, QTableWidgetItem(value))
        self.metadata_table.resizeRowsToContents()

    def _render_history(self) -> None:
        frame = results_to_frame(self.history)
        self.history_table.clear()
        self.history_table.setColumnCount(len(frame.columns))
        self.history_table.setHorizontalHeaderLabels(list(frame.columns))
        self.history_table.setRowCount(len(frame))
        for row in range(len(frame)):
            for col in range(len(frame.columns)):
                self.history_table.setItem(
                    row, col, QTableWidgetItem(str(frame.iat[row, col]))
                )

    @staticmethod
    def _setup_table(table: QTableWidget) -> None:
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.verticalHeader().setVisible(False)
        table.horizontalHeader().setStretchLastSection(True)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        table.setMinimumHeight(160)
