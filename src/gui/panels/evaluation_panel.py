from __future__ import annotations

from collections.abc import Callable

from pm4py.objects.log.obj import EventLog
from pm4py.objects.petri_net.obj import Marking, PetriNet
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QGridLayout,
    QHeaderView,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.core.event_store import EventStore
from src.core.evaluation import (
    ModelEvaluationResult,
    QualityMetric,
    SoundnessEvaluation,
    evaluate_model,
)
from src.gui.common import (
    MetricCard,
    PageHeader,
    PrimaryButton,
    SecondaryButton,
    SectionCard,
    StatusBanner,
    StatusChip,
)

Runner = Callable[
    [
        Callable[[], ModelEvaluationResult | None],
        Callable[[ModelEvaluationResult | None], None],
    ],
    object,
]

COMPARISON_ALGORITHMS = (
    ("alpha", "Alpha Miner"),
    ("heuristics", "Heuristics Miner"),
    ("inductive", "Inductive Miner"),
)
COMPARISON_METRICS = (
    "Soundness",
    "Fitness",
    "Precision",
    "Generalization",
    "Simplicity",
)


def _algorithm_key(model_name: str) -> str | None:
    normalized = model_name.strip().casefold()
    for key, label in COMPARISON_ALGORITHMS:
        if normalized.startswith(label.casefold()):
            return key
    return None


def _build_interpretation_notes(result: ModelEvaluationResult) -> str:
    """Susun ringkasan interpretasi dinamis berdasarkan nilai aktual PM4Py."""
    parts: list[str] = []

    if result.soundness.status == "Sound":
        parts.append(
            "Soundness (Sound): Setiap eksekusi dari initial marking dapat mencapai "
            "final marking dengan tepat tanpa menyisakan token maupun dead transition."
        )
    elif result.soundness.status == "Not Sound":
        parts.append(
            "Soundness (Not Sound): Model berpotensi mengalami deadlock, livelock, "
            "dead transition, atau menyisakan token saat mencapai akhir proses."
        )
    else:
        parts.append(
            f"Soundness (N/A): Pemeriksaan tidak dapat diselesaikan ({result.soundness.diagnostic_text})."
        )

    def _describe_score(metric: QualityMetric, high_txt: str, low_txt: str) -> str:
        if metric.status != "ok" or metric.value is None:
            return f"{metric.dimension} (N/A): Tidak dapat dihitung — {metric.reason}"
        val = metric.value
        level = "tinggi" if val >= 0.8 else ("sedang" if val >= 0.5 else "rendah")
        detail = high_txt if val >= 0.7 else low_txt
        return f"{metric.dimension} ({metric.format_value()}, {level}): {detail}"

    parts.append(
        _describe_score(
            result.fitness,
            "model mampu mereproduksi sebagian besar jejak perilaku pada event log.",
            "banyak jejak pada event log yang tidak dapat diikuti secara utuh oleh model.",
        )
    )
    parts.append(
        _describe_score(
            result.precision,
            "model cukup spesifik dan tidak mengizinkan terlalu banyak perilaku ekstra di luar log.",
            "model cenderung underfitting (mengizinkan banyak variasi perilaku yang tidak tercatat di log).",
        )
    )
    parts.append(
        _describe_score(
            result.generalization,
            "elemen-elemen model didukung frekuensi kunjungan yang memadai sehingga tidak sekadar menghafal log.",
            "sebagian jalur model jarang dilalui sehingga generalisasi terhadap kasus baru terbatas.",
        )
    )
    parts.append(
        _describe_score(
            result.simplicity,
            "struktur graf Petri net relatif ringkas dan mudah dibaca.",
            "struktur percabangan/busur Petri net cukup padat dan kompleks.",
        )
    )
    return "\n• " + "\n• ".join(parts)


class EvaluationPanel(QWidget):
    # Panel evaluasi F11 (Soundness) dan F12 (Fitness, Precision, Generalization, Simplicity)
    evaluation_changed = Signal()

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
        self._log_override: EventLog | None = None
        self._net: PetriNet | None = None
        self._im: Marking | None = None
        self._fm: Marking | None = None
        self._model_name: str = ""
        self._generation = 0
        self._running = False
        self.result: ModelEvaluationResult | None = None
        self.comparison_results: dict[str, ModelEvaluationResult] = {}

        self.run_button = PrimaryButton("Evaluasi Model", "analytics")
        self.reset_button = SecondaryButton("Reset Evaluasi", "reset")

        self.header = PageHeader(
            "Correctness & Kualitas Model",
            "Pemeriksaan soundness (F11) dan pengukuran empat dimensi kualitas model (F12) menggunakan PM4Py.",
        )
        self.header.actions.addWidget(self.reset_button)
        self.header.actions.addWidget(self.run_button)
        self.header.setVisible(show_header)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setVisible(False)
        self.status_banner = StatusBanner(
            "Impor event log XES dan jalankan Process Discovery terlebih dahulu."
        )

        # Metadata konteks eksekusi
        self.context_label = QLabel("Model aktif: Belum ada  |  PM4Py: -")
        self.context_label.setProperty("role", "sectionSubtitle")
        self.context_label.setWordWrap(True)

        # F11 - Soundness Card
        self.soundness_card = SectionCard(
            "F11 · Correctness (Soundness)",
            "Fungsi: pm4py.check_soundness(net, im, fm)",
        )
        soundness_top = QHBoxLayout()
        soundness_title = QLabel("Status Soundness:")
        soundness_title.setProperty("role", "metricLabel")
        self.soundness_chip = StatusChip("Belum dievaluasi", "idle")
        soundness_top.addWidget(soundness_title)
        soundness_top.addWidget(self.soundness_chip)
        soundness_top.addStretch(1)

        self.soundness_diagnostic = QLabel("Belum ada diagnostik model.")
        self.soundness_diagnostic.setWordWrap(True)
        self.soundness_diagnostic.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self.soundness_card.body.addLayout(soundness_top)
        self.soundness_card.body.addWidget(self.soundness_diagnostic)

        # F12 - Empat Dimensi Kualitas Model
        self.quality_section = SectionCard(
            "F12 · Empat Dimensi Kualitas Model",
            "Parameter default bawaan PM4Py (token-based replay & struktur Petri net).",
        )
        self.fitness_card = MetricCard(
            "Fitness (log_fitness)",
            "N/A",
            "pm4py.fitness_token_based_replay",
        )
        self.precision_card = MetricCard(
            "Precision",
            "N/A",
            "pm4py.precision_token_based_replay",
        )
        self.generalization_card = MetricCard(
            "Generalization",
            "N/A",
            "pm4py.generalization_tbr",
        )
        self.simplicity_card = MetricCard(
            "Simplicity",
            "N/A",
            "pm4py.simplicity_petri_net",
        )

        metrics_grid = QGridLayout()
        metrics_grid.setSpacing(12)
        metrics_grid.addWidget(self.fitness_card, 0, 0)
        metrics_grid.addWidget(self.precision_card, 0, 1)
        metrics_grid.addWidget(self.generalization_card, 1, 0)
        metrics_grid.addWidget(self.simplicity_card, 1, 1)
        self.quality_section.body.addLayout(metrics_grid)

        self.comparison_section = SectionCard(
            "Perbandingan Tiga Model",
            "Rekap evaluasi model pada dataset aktif. Jalankan dan evaluasi setiap algoritma untuk melengkapi tabel.",
        )
        self.comparison_table = QTableWidget(
            len(COMPARISON_METRICS), len(COMPARISON_ALGORITHMS) + 1
        )
        self.comparison_table.setHorizontalHeaderLabels(
            ["Parameter", *(label for _key, label in COMPARISON_ALGORITHMS)]
        )
        self.comparison_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.comparison_table.setSelectionMode(
            QAbstractItemView.SelectionMode.NoSelection
        )
        self.comparison_table.verticalHeader().setVisible(False)
        self.comparison_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        self.comparison_table.setMinimumHeight(220)
        self.comparison_section.body.addWidget(self.comparison_table)
        self._render_comparison()

        # Ringkasan Interpretasi Hasil
        self.interpretation_card = SectionCard(
            "Ringkasan Interpretasi Hasil",
            "Penjelasan makna hasil soundness dan keempat dimensi kualitas untuk model aktif.",
        )
        self.interpretation_label = QLabel(
            "Jalankan evaluasi pada model hasil Alpha, Heuristics, atau Inductive Miner untuk menampilkan interpretasi."
        )
        self.interpretation_label.setWordWrap(True)
        self.interpretation_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self.interpretation_card.body.addWidget(self.interpretation_label)

        self._embedded_actions = QWidget()
        embedded_layout = QHBoxLayout(self._embedded_actions)
        embedded_layout.setContentsMargins(0, 0, 0, 0)
        embedded_layout.addWidget(self.context_label, 1)
        if not show_header:
            embedded_layout.addWidget(self.reset_button)
            embedded_layout.addWidget(self.run_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)
        layout.addWidget(self.header)
        layout.addWidget(self.progress)
        layout.addWidget(self.status_banner)
        layout.addWidget(self._embedded_actions)
        layout.addWidget(self.soundness_card)
        layout.addWidget(self.quality_section)
        layout.addWidget(self.comparison_section)
        layout.addWidget(self.interpretation_card)
        layout.addStretch(1)

        self.run_button.clicked.connect(self.run)
        self.reset_button.clicked.connect(self.reset)

        self._refresh_controls()


    def set_store(self, store: EventStore | None) -> None:
        self._store = store
        self._log_override = None
        self._net = None
        self._im = None
        self._fm = None
        self._model_name = ""
        self.reset()

    def set_discovered_model(
        self,
        net: PetriNet | None,
        im: Marking | None,
        fm: Marking | None,
        *,
        model_name: str = "",
        log_override: EventLog | None = None,
        auto_run: bool = False,
    ) -> None:
        self._net = net
        self._im = im
        self._fm = fm
        self._model_name = model_name.strip()
        self._log_override = log_override
        self._reset_active_result()
        if auto_run and self._has_ready_inputs():
            self.run()

    def notify_discovery_failed(self, reason: str) -> None:
        self._net = None
        self._im = None
        self._fm = None
        self._model_name = ""
        self._reset_active_result()
        clean_reason = reason.strip() or "Process discovery gagal dijalankan."
        self.status_banner.set_error(
            f"Evaluasi dibatalkan karena discovery gagal: {clean_reason}"
        )

    def reset(self) -> None:
        self.comparison_results.clear()
        self._render_comparison()
        self._reset_active_result()

    def _reset_active_result(self) -> None:
        self._generation += 1
        self._running = False
        self.progress.setVisible(False)
        self.result = None

        self.soundness_chip.set_status("Belum dievaluasi", "idle")
        self.soundness_diagnostic.setText("Belum ada diagnostik model.")

        self._reset_metric_cards()
        self.interpretation_label.setText(
            "Jalankan evaluasi pada model hasil Alpha, Heuristics, atau Inductive Miner untuk menampilkan interpretasi."
        )

        model_label = self._model_name or "Belum dipilih"
        if self._store is None and self._log_override is None:
            self.status_banner.set_idle(
                "Impor event log XES dan jalankan Process Discovery terlebih dahulu."
            )
            self.context_label.setText("Model aktif: Belum ada  |  PM4Py: -")
        elif not self._has_model():
            self.status_banner.set_idle(
                "Dataset siap. Jalankan Alpha, Heuristics, atau Inductive Miner untuk mengevaluasi model."
            )
            self.context_label.setText("Model aktif: Menunggu hasil discovery  |  PM4Py: -")
        else:
            self.status_banner.set_idle(
                f"Model '{model_label}' siap dievaluasi. Klik 'Evaluasi Model' untuk menjalankan F11 & F12."
            )
            self.context_label.setText(f"Model aktif: {model_label}  |  PM4Py: siap dievaluasi")

        self._refresh_controls()
        self.evaluation_changed.emit()

    def run(self) -> None:
        if self._running:
            return
        if self._store is None and self._log_override is None:
            self.status_banner.set_warning("Impor berkas event log XES terlebih dahulu.")
            return
        if not self._has_model():
            self.status_banner.set_warning(
                "Belum ada model Petri net aktif. Jalankan Alpha, Heuristics, atau Inductive Miner terlebih dahulu."
            )
            return

        # Bersihkan angka lama sebelum eksekusi baru dimulai
        self.result = None
        self._reset_metric_cards(placeholder="Menghitung...")
        self.soundness_chip.set_status("Memeriksa...", "loading")
        self.soundness_diagnostic.setText("Sedang menjalankan pm4py.check_soundness...")
        self.interpretation_label.setText("Sedang menghitung metrik evaluasi...")

        log_source: EventLog | EventStore = (
            self._log_override if self._log_override is not None else self._store  # type: ignore[assignment]
        )
        net, im, fm = self._net, self._im, self._fm
        model_name = self._model_name or "Model Aktif"
        generation = self._generation
        errors: list[Exception] = []

        self._running = True
        self.progress.setVisible(True)
        self._refresh_controls()
        self.status_banner.set_loading(
            f"Menghitung soundness dan 4 metrik kualitas untuk '{model_name}'..."
        )

        def job() -> ModelEvaluationResult | None:
            try:
                return evaluate_model(
                    log_source,
                    net,
                    im,
                    fm,
                    model_name=model_name,
                )
            except Exception as exc:
                errors.append(exc)
                return None

        def on_done(res: ModelEvaluationResult | None) -> None:
            if generation != self._generation:
                return
            self._running = False
            self.progress.setVisible(False)
            if errors or res is None:
                err = errors[0] if errors else RuntimeError("Evaluasi gagal tanpa hasil.")
                self._apply_fatal_error(err)
            else:
                self._apply_result(res)
            self._refresh_controls()
            self.evaluation_changed.emit()

        if self._runner is None:
            on_done(job())
            return

        try:
            self._runner(job, on_done)
        except Exception as exc:
            if generation == self._generation:
                self._running = False
                self.progress.setVisible(False)
                self._apply_fatal_error(exc)
                self._refresh_controls()
                self.evaluation_changed.emit()

    # helper Internal UI

    def _has_model(self) -> bool:
        return self._net is not None and self._im is not None and self._fm is not None

    def _has_ready_inputs(self) -> bool:
        return (self._store is not None or self._log_override is not None) and self._has_model()

    def _refresh_controls(self) -> None:
        can_run = (not self._running) and self._has_ready_inputs()
        self.run_button.setEnabled(can_run)
        self.reset_button.setEnabled(not self._running)

    def _reset_metric_cards(self, placeholder: str = "N/A") -> None:
        defaults = (
            (self.fitness_card, "pm4py.fitness_token_based_replay"),
            (self.precision_card, "pm4py.precision_token_based_replay"),
            (self.generalization_card, "pm4py.generalization_tbr"),
            (self.simplicity_card, "pm4py.simplicity_petri_net"),
        )
        for card, subtitle in defaults:
            card.value.setText(placeholder)
            card.support.setText(subtitle)

    def _apply_soundness(self, soundness: SoundnessEvaluation) -> None:
        if soundness.status == "Sound":
            self.soundness_chip.set_status("Sound", "success")
        elif soundness.status == "Not Sound":
            self.soundness_chip.set_status("Not Sound", "error")
        else:
            self.soundness_chip.set_status("N/A", "warning")
        self.soundness_diagnostic.setText(soundness.diagnostic_text)

    def _apply_metric_card(
        self,
        card: MetricCard,
        metric: QualityMetric,
        default_func_label: str,
    ) -> None:
        card.value.setText(metric.format_value(4))
        if metric.status != "ok":
            card.support.setText(f"Gagal: {metric.reason}")
            return

        if metric.dimension == "Fitness" and metric.details:
            avg_fit = metric.details.get("average_trace_fitness")
            fit_pct = metric.details.get(
                "percentage_of_fitting_traces",
                metric.details.get("perc_fit_traces"),
            )
            extras: list[str] = []
            if avg_fit is not None:
                extras.append(f"avg trace: {avg_fit:.4f}")
            if fit_pct is not None:
                extras.append(f"fit traces: {fit_pct:.2f}%")
            if extras:
                card.support.setText(f"{default_func_label} ({', '.join(extras)})")
                return

        card.support.setText(default_func_label)

    def _apply_result(self, res: ModelEvaluationResult) -> None:
        self.result = res
        algorithm_key = _algorithm_key(res.model_name or self._model_name)
        if algorithm_key is not None:
            self.comparison_results[algorithm_key] = res
            self._render_comparison()
        model_label = res.model_name or self._model_name or "Model Aktif"
        self.context_label.setText(
            f"Model aktif: {model_label}  |  Case dievaluasi: {res.case_count:,}  |  "
            f"Event dievaluasi: {res.event_count:,}  |  PM4Py: v{res.pm4py_version}"
        )

        self._apply_soundness(res.soundness)
        self._apply_metric_card(
            self.fitness_card,
            res.fitness,
            "pm4py.fitness_token_based_replay (log_fitness)",
        )
        self._apply_metric_card(
            self.precision_card,
            res.precision,
            "pm4py.precision_token_based_replay",
        )
        self._apply_metric_card(
            self.generalization_card,
            res.generalization,
            "pm4py.generalization_tbr",
        )
        self._apply_metric_card(
            self.simplicity_card,
            res.simplicity,
            "pm4py.simplicity_petri_net",
        )

        self.interpretation_label.setText(_build_interpretation_notes(res))

        failed_metrics = [m.dimension for m in res.quality_metrics if m.status != "ok"]
        if failed_metrics or res.soundness.status == "N/A":
            failed_list = ", ".join(
                (["Soundness"] if res.soundness.status == "N/A" else []) + failed_metrics
            )
            self.status_banner.set_warning(
                f"Evaluasi '{model_label}' selesai dengan sebagian metrik N/A ({failed_list}). "
                "Lihat keterangan penyebab pada kartu terkait."
            )
        else:
            self.status_banner.set_success(
                f"Evaluasi '{model_label}' berhasil diselesaikan (Soundness: {res.soundness.status})."
            )

    def _render_comparison(self) -> None:
        for row, metric_name in enumerate(COMPARISON_METRICS):
            self.comparison_table.setItem(row, 0, QTableWidgetItem(metric_name))
            for column, (algorithm_key, _label) in enumerate(
                COMPARISON_ALGORITHMS, start=1
            ):
                result = self.comparison_results.get(algorithm_key)
                text, tooltip = self._comparison_value(result, metric_name)
                item = QTableWidgetItem(text)
                if tooltip:
                    item.setToolTip(tooltip)
                self.comparison_table.setItem(row, column, item)

    @staticmethod
    def _comparison_value(
        result: ModelEvaluationResult | None,
        metric_name: str,
    ) -> tuple[str, str]:
        if result is None:
            return "Belum dievaluasi", ""
        if metric_name == "Soundness":
            return result.soundness.status, result.soundness.diagnostic_text
        metric = {
            "Fitness": result.fitness,
            "Precision": result.precision,
            "Generalization": result.generalization,
            "Simplicity": result.simplicity,
        }[metric_name]
        if metric.status != "ok":
            return "N/A", metric.reason
        return metric.format_value(4), ""

    def _apply_fatal_error(self, exc: Exception) -> None:
        self.result = None
        reason = f"{type(exc).__name__}: {exc}"
        self.soundness_chip.set_status("N/A", "warning")
        self.soundness_diagnostic.setText(reason)
        for card in (
            self.fitness_card,
            self.precision_card,
            self.generalization_card,
            self.simplicity_card,
        ):
            card.value.setText("N/A")
            card.support.setText(f"Gagal: {reason}")
        self.interpretation_label.setText(
            f"Evaluasi gagal dijalankan: {reason}"
        )
        self.status_banner.set_error(f"Gagal mengevaluasi model: {reason}")
