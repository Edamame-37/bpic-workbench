"""A2 - Uji GUI panel Process Discovery (F09)."""

import pm4py
from PySide6.QtWidgets import QApplication

from src.core.discovery import ALPHA, HEURISTICS, INDUCTIVE, DiscoveryResult
from src.gui.panels.discovery_panel import DiscoveryPanel
from src.gui.panels.evaluation_panel import EvaluationPanel
from tests.test_discovery import sample_store
from tests.test_ordering import build_store

_app = QApplication.instance() or QApplication([])


def _collect(panel: DiscoveryPanel) -> dict[str, list]:
    events: dict[str, list] = {"discovered": [], "cleared": [], "failed": []}
    panel.model_discovered.connect(events["discovered"].append)
    panel.model_cleared.connect(lambda: events["cleared"].append(True))
    panel.discovery_failed.connect(events["failed"].append)
    return events


def test_no_store_disables_run():
    panel = DiscoveryPanel()
    assert not panel.run_button.isEnabled()
    panel.run()
    assert panel.result is None


def test_parameter_and_version_shown_for_selected_algorithm():
    panel = DiscoveryPanel()
    panel.select_algorithm(INDUCTIVE)
    assert "noise_threshold=0.0" in panel.parameter_label.text()
    assert panel.function_label.text() == "pm4py.discover_petri_net_inductive"
    assert panel.version_label.text() == pm4py.__version__
    panel.select_algorithm(HEURISTICS)
    assert "dependency_threshold=0.5" in panel.parameter_label.text()
    assert "and_threshold=0.65" in panel.parameter_label.text()
    assert "loop_two_threshold=0.5" in panel.parameter_label.text()
    assert panel.function_label.text() == "pm4py.discover_petri_net_heuristics"
    panel.select_algorithm(ALPHA)
    assert "default PM4Py" in panel.parameter_label.text()


def test_run_all_algorithms_on_same_log():
    panel = DiscoveryPanel()
    events = _collect(panel)
    panel.set_store(sample_store())

    panel.select_algorithm(ALPHA)
    panel.run()
    assert isinstance(panel.result, DiscoveryResult) and panel.result.algorithm == ALPHA
    assert panel.case_card.value.text() == "5"
    assert panel.metadata_table.rowCount() > 5

    panel.select_algorithm(HEURISTICS)
    panel.run()
    assert panel.result.algorithm == HEURISTICS

    panel.select_algorithm(INDUCTIVE)
    panel.run()
    assert panel.result.algorithm == INDUCTIVE
    assert [r.algorithm for r in events["discovered"]] == [
        ALPHA,
        HEURISTICS,
        INDUCTIVE,
    ]
    assert events["cleared"] == [True, True]
    assert panel.history_table.rowCount() == 3
    assert (
        events["discovered"][0].log
        is events["discovered"][1].log
        is events["discovered"][2].log
    )


def test_failure_clears_model_and_reports_message(monkeypatch):
    panel = DiscoveryPanel()
    events = _collect(panel)
    panel.set_store(sample_store())
    panel.run()
    assert panel.result is not None

    def boom(*_a, **_k):
        raise RuntimeError("timeout")

    monkeypatch.setattr(pm4py, "discover_petri_net_inductive", boom)
    panel.select_algorithm(INDUCTIVE)
    panel.run()
    assert panel.result is None
    assert panel.case_card.value.text() == "–"
    assert events["failed"] and "Inductive Miner gagal" in events["failed"][0]
    assert "subset" in panel.status_banner.text()
    assert panel.run_button.isEnabled()


def test_heuristics_failure_clears_model_and_reports_message(monkeypatch):
    panel = DiscoveryPanel()
    events = _collect(panel)
    panel.set_store(sample_store())
    panel.run()

    def boom(*_a, **_k):
        raise RuntimeError("heuristics timeout")

    monkeypatch.setattr(pm4py, "discover_petri_net_heuristics", boom)
    panel.select_algorithm(HEURISTICS)
    panel.run()

    assert panel.result is None
    assert events["failed"] and "Heuristics Miner gagal" in events["failed"][0]
    assert panel.run_button.isEnabled()


def test_subset_option_passed_to_discovery():
    panel = DiscoveryPanel()
    panel.set_store(sample_store())
    panel.subset_check.setChecked(True)
    panel.subset_spin.setValue(2)
    panel.run()
    assert panel.result.case_count == 2 and panel.result.is_subset
    assert "2 case pertama" in panel.case_card.support.text()


def test_dataset_change_clears_model_and_history():
    panel = DiscoveryPanel()
    events = _collect(panel)
    panel.set_store(sample_store())
    panel.run()
    panel.set_store(build_store({"x": ["A", "B"]}))
    assert panel.result is None and panel.history == []
    assert panel.history_table.rowCount() == 0
    assert events["cleared"] == [True]


def test_stale_runner_result_is_ignored():
    pending = []
    panel = DiscoveryPanel(runner=lambda job, done: pending.append((job, done)))
    events = _collect(panel)
    panel.set_store(sample_store())
    panel.run()
    assert not panel.run_button.isEnabled()
    panel.set_store(build_store({"x": ["A", "B"]}))
    job, done = pending[0]
    done(job())
    assert panel.result is None and events["discovered"] == []
    assert panel.run_button.isEnabled()


def test_discovery_feeds_evaluation_panel():
    """Sambungan yang dipakai A5: discovery -> evaluasi F11/F12 pada log yang sama."""
    store = sample_store()
    discovery, evaluation = DiscoveryPanel(), EvaluationPanel()
    discovery.set_store(store)
    evaluation.set_store(store)
    discovery.model_discovered.connect(
        lambda r: evaluation.set_discovered_model(
            r.net, r.initial_marking, r.final_marking,
            model_name=r.model_name, log_override=r.log, auto_run=True,
        )
    )
    discovery.discovery_failed.connect(evaluation.notify_discovery_failed)
    discovery.select_algorithm(HEURISTICS)
    discovery.run()
    assert evaluation.result is not None
    assert evaluation.result.soundness.status in {"Sound", "Not Sound", "N/A"}
    assert evaluation.result.model_name.startswith("Heuristics Miner")
