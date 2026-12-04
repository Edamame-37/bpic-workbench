"""Dataset picker and asynchronous XES loading status panel."""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.core.event_store import (
    ACTIVITY_COLUMN,
    CASE_ID_COLUMN,
    TIMESTAMP_COLUMN,
    EventStore,
)
from src.core.loader import load_event_log
from src.gui.common import MetricCard, PageHeader, PrimaryButton, SectionCard, StatusBanner

MAX_ACTIVITY_ROWS = 500

Loader = Callable[[str | Path], EventStore]
Runner = Callable[
    [
        Callable[[], EventStore | None],
        Callable[[EventStore | None], None],
    ],
    None,
]


class DatasetPanel(QWidget):
    """Load one active XES dataset and publish its validated EventStore."""

    store_changed = Signal(object)
    load_started = Signal(str)
    load_failed = Signal(str)

    def __init__(
        self,
        runner: Runner | None = None,
        loader: Loader = load_event_log,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._runner = runner
        self._loader = loader
        self._generation = 0
        self._running = False
        self._store: EventStore | None = None

        self.choose_button = PrimaryButton("Pilih file XES", "folder")
        self.status = StatusBanner("Belum ada dataset aktif.")
        self.metadata = QLabel("")
        self.metadata.setWordWrap(True)
        self.warnings = QLabel("")
        self.warnings.setWordWrap(True)
        self.warnings.setStyleSheet("color:#8a4b00;")
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setVisible(False)
        self.key_attributes = QLabel("")
        self.key_attributes.setWordWrap(True)
        self.activity_summary = QLabel("")
        self.activity_table = QTableWidget(0, 3)
        self.activity_table.setHorizontalHeaderLabels(["Aktivitas", "Jumlah event", "Persen"])
        self.activity_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.activity_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.activity_table.horizontalHeader().setStretchLastSection(True)
        self.activity_table.setColumnWidth(0, 360)
        self.activity_table.setMinimumHeight(180)

        header = PageHeader(
            "Dataset & Status",
            "Impor event log XES, validasi struktur, dan lihat identitas dataset aktif.",
        )
        header.actions.addWidget(self.choose_button)

        import_card = SectionCard(
            "Sumber data",
            "Pilih satu file .xes atau .xes.gz. Dataset lama diganti setelah file baru tervalidasi.",
        )
        import_card.body.addWidget(self.progress)
        import_card.body.addWidget(self.status)

        self.file_metric = MetricCard("File", "Belum ada")
        self.case_metric = MetricCard("Case", "0")
        self.event_metric = MetricCard("Event", "0")
        self.activity_metric = MetricCard("Aktivitas unik", "0")
        metrics = QHBoxLayout()
        metrics.addWidget(self.file_metric, 2)
        metrics.addWidget(self.case_metric)
        metrics.addWidget(self.event_metric)
        metrics.addWidget(self.activity_metric)

        detail_card = SectionCard("Detail validasi")
        detail_card.body.addWidget(self.metadata)
        detail_card.body.addWidget(self.warnings)

        mapping_card = SectionCard(
            "Pemetaan atribut kunci",
            "Atribut XES yang dipakai algoritma process discovery.",
        )
        mapping_card.body.addWidget(self.key_attributes)

        activity_card = SectionCard("Aktivitas unik", "Urut dari yang paling sering muncul.")
        activity_card.body.addWidget(self.activity_summary)
        activity_card.body.addWidget(self.activity_table)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)
        layout.addWidget(header)
        layout.addWidget(import_card)
        layout.addLayout(metrics)
        layout.addWidget(detail_card)
        layout.addWidget(mapping_card)
        layout.addWidget(activity_card)
        layout.addStretch(1)

        self.choose_button.clicked.connect(self.choose_file)

    def store(self) -> EventStore | None:
        return self._store

    def choose_file(self) -> None:
        path, _selected_filter = QFileDialog.getOpenFileName(
            self,
            "Pilih event log XES",
            "",
            "XES Event Log (*.xes *.xes.gz);;Semua File (*)",
        )
        if path:
            self.load_path(path)

    def load_path(self, path: str | Path) -> None:
        """Load a path and invalidate any previous dataset or pending result."""

        self._generation += 1
        generation = self._generation
        error_holder: list[Exception] = []

        self._running = True
        self._store = None
        self.choose_button.setEnabled(False)
        self.progress.setVisible(True)
        self.status.set_loading(f"Memuat {Path(path).name}...")
        self._clear_summary()
        self.file_metric.value.setText(Path(path).name)
        self.case_metric.value.setText("Loading")
        self.event_metric.value.setText("Loading")
        self.activity_metric.value.setText("Loading")
        self.store_changed.emit(None)
        self.load_started.emit(str(path))

        def job() -> EventStore | None:
            try:
                return self._loader(path)
            except Exception as error:
                error_holder.append(error)
                return None

        def on_done(store: EventStore | None) -> None:
            if generation != self._generation:
                return
            if error_holder or store is None:
                self._on_error(
                    error_holder[0]
                    if error_holder
                    else RuntimeError("Loader tidak menghasilkan EventStore")
                )
            else:
                self._on_done(store)

        if self._runner is None:
            on_done(job())
            return

        try:
            self._runner(job, on_done)
        except Exception as error:
            if generation == self._generation:
                self._on_error(error)

    def clear(self) -> None:
        self._generation += 1
        self._running = False
        self._store = None
        self.choose_button.setEnabled(True)
        self.progress.setVisible(False)
        self.status.set_idle("Belum ada dataset aktif.")
        self._clear_summary()
        self.store_changed.emit(None)

    def _on_done(self, store: EventStore) -> None:
        self._running = False
        self._store = store
        self.choose_button.setEnabled(True)
        self.progress.setVisible(False)

        metadata = store.metadata
        file_name = metadata.get("file_name") or metadata.get("dataset_name", "-")
        case_count = int(metadata.get("case_count", 0))
        event_count = int(metadata.get("event_count", 0))
        sha256 = str(metadata.get("sha256", "-"))
        self.status.set_success("Dataset berhasil dimuat.")
        self.file_metric.value.setText(str(file_name))
        self.case_metric.value.setText(f"{case_count:,}")
        self.event_metric.value.setText(f"{event_count:,}")
        self.metadata.setText(
            f"File: {file_name} | Case: {case_count:,} | Event: {event_count:,} | "
            f"SHA-256: {sha256}"
        )

        raw_warnings = metadata.get("warnings", ())
        warning_items = (
            [str(item) for item in raw_warnings]
            if isinstance(raw_warnings, (list, tuple))
            else []
        )
        self.warnings.setText(
            "Peringatan: " + " | ".join(warning_items) if warning_items else ""
        )
        self._show_summary(store)
        self.store_changed.emit(store)

    def _on_error(self, error: Exception) -> None:
        self._running = False
        self._store = None
        self.choose_button.setEnabled(True)
        self.progress.setVisible(False)
        self.status.set_error(f"Gagal memuat dataset: {error}")
        self._clear_summary()
        self.file_metric.value.setText("Gagal dimuat")
        self.load_failed.emit(str(error))

    def _clear_summary(self) -> None:
        """Kosongkan seluruh ringkasan agar data dataset lama tidak tampil basi."""
        self.metadata.clear()
        self.warnings.clear()
        self.key_attributes.clear()
        self.activity_summary.clear()
        self.activity_table.setRowCount(0)
        self.file_metric.value.setText("Belum ada")
        self.case_metric.value.setText("0")
        self.event_metric.value.setText("0")
        self.activity_metric.value.setText("0")

    def _show_summary(self, store: EventStore) -> None:
        metadata = store.metadata

        raw_mapping = metadata.get("key_attributes")
        mapping = dict(raw_mapping) if isinstance(raw_mapping, dict) else {}
        case_attr = mapping.get("case_id", CASE_ID_COLUMN)
        activity_attr = mapping.get("activity", ACTIVITY_COLUMN)
        timestamp_attr = mapping.get("timestamp", TIMESTAMP_COLUMN)
        order = metadata.get("event_order", "urutan asli XES per trace (_trace_pos)")
        self.key_attributes.setText(
            f"Case ID: {case_attr} | Activity: {activity_attr} | "
            f"Timestamp: {timestamp_attr}\nUrutan event: {order}"
        )

        raw_activities = metadata.get("activities")
        if isinstance(raw_activities, dict) and raw_activities:
            activities = {str(k): int(v) for k, v in raw_activities.items()}
        else:
            counts = store.events[ACTIVITY_COLUMN].value_counts()
            activities = {str(k): int(v) for k, v in counts.items()}

        total = sum(activities.values())
        ordered = sorted(activities.items(), key=lambda item: (-item[1], item[0]))
        shown = ordered[:MAX_ACTIVITY_ROWS]

        self.activity_metric.value.setText(f"{len(activities):,}")
        note = f"{len(activities):,} aktivitas unik."
        if len(ordered) > len(shown):
            note += f" Menampilkan {len(shown)} teratas."
        self.activity_summary.setText(note)

        self.activity_table.setRowCount(len(shown))
        for row, (name, count) in enumerate(shown):
            share = (count / total * 100.0) if total else 0.0
            self.activity_table.setItem(row, 0, QTableWidgetItem(name))
            self.activity_table.setItem(row, 1, QTableWidgetItem(f"{count:,}"))
            self.activity_table.setItem(row, 2, QTableWidgetItem(f"{share:.2f}%"))
