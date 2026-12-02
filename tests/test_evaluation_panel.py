from __future__ import annotations

import pm4py
from PySide6.QtWidgets import QApplication
import pytest

from src.core.evaluation import to_pm4py_event_log
from src.gui.panels.evaluation_panel import EvaluationPanel
from src.gui.worker import WorkerManager
from tests.test_evaluation import build_store, build_unsound_petri_net

_app = QApplication.instance() or QApplication([])


def _sample_store_and_inductive_model():
    store = build_store(
        {
            "c1": ["Register", "Triage", "Treat", "Discharge"],
            "c2": ["Register", "Triage", "Lab", "Discharge"],
            "c3": ["Register", "Triage", "Treat", "Discharge"],
        }
    )
    log = to_pm4py_event_log(store)
    net, im, fm = pm4py.discover_petri_net_inductive(log, noise_threshold=0.0)
    return store, net, im, fm


def test_initial_state_is_idle_and_run_button_disabled() -> None:
    panel = EvaluationPanel()

    assert panel.result is None
    assert not panel.run_button.isEnabled()
    assert panel.soundness_chip.text() == "Belum dievaluasi"
    for card in (
        panel.fitness_card,
        panel.precision_card,
        panel.generalization_card,
        panel.simplicity_card,
    ):
        assert card.value.text() == "N/A"


def test_run_populates_soundness_metrics_and_interpretation() -> None:
    store, net, im, fm = _sample_store_and_inductive_model()
    panel = EvaluationPanel()
    events: list[int] = []
    panel.evaluation_changed.connect(lambda: events.append(1))

    panel.set_store(store)
    panel.set_discovered_model(net, im, fm, model_name="Inductive Miner")
    assert panel.run_button.isEnabled()

    panel.run_button.click()

    assert panel.result is not None
    assert panel.soundness_chip.text() == "Sound"
    assert panel.status_banner.property("statusState") == "ok"
    assert "Inductive Miner" in panel.context_label.text()
    assert str(pm4py.__version__) in panel.context_label.text()
    assert "Soundness (Sound)" in panel.interpretation_label.text()
    assert len(events) >= 3  # set_store + set_discovered_model + selesai run

    for card in (
        panel.fitness_card,
        panel.precision_card,
        panel.generalization_card,
        panel.simplicity_card,
    ):
        assert card.value.text() != "N/A"


def test_unsound_petri_net_displays_not_sound_and_diagnostic() -> None:
    store = build_store({"c1": ["Start"]})
    net, im, fm = build_unsound_petri_net()

    panel = EvaluationPanel()
    panel.set_store(store)
    panel.set_discovered_model(net, im, fm, model_name="Unsound Test Net")
    panel.run()

    assert panel.result is not None
    assert panel.soundness_chip.text() == "Not Sound"
    assert panel.soundness_diagnostic.text().strip() != ""
    assert "Soundness (Not Sound)" in panel.interpretation_label.text()


def test_partial_metric_failure_displays_na_reason_and_warning_never_zero(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store, net, im, fm = _sample_store_and_inductive_model()

    def _fail_precision(*_args: object) -> float:
        raise RuntimeError("Simulasi error precision di GUI")

    monkeypatch.setattr(pm4py, "precision_token_based_replay", _fail_precision)

    panel = EvaluationPanel()
    panel.set_store(store)
    panel.set_discovered_model(net, im, fm, model_name="Inductive Miner")
    panel.run()

    # Precision wajib tampil N/A + alasan
    assert panel.precision_card.value.text() == "N/A"
    assert "Simulasi error precision di GUI" in panel.precision_card.support.text()
    assert panel.status_banner.property("statusState") == "warning"

    assert panel.fitness_card.value.text() != "N/A"
    assert panel.generalization_card.value.text() != "N/A"
    assert panel.simplicity_card.value.text() != "N/A"


def test_anti_stale_state_on_model_switch_discovery_failure_and_store_change() -> None:
    store, net_im, im_im, fm_im = _sample_store_and_inductive_model()
    net_am, im_am, fm_am = pm4py.discover_petri_net_alpha(to_pm4py_event_log(store))

    panel = EvaluationPanel()
    panel.set_store(store)
    panel.set_discovered_model(net_im, im_im, fm_im, model_name="Inductive Miner")
    panel.run()
    assert panel.fitness_card.value.text() != "N/A"

    panel.set_discovered_model(
        net_am, im_am, fm_am, model_name="Alpha Miner", auto_run=False
    )
    assert panel.result is None
    assert panel.soundness_chip.text() == "Belum dievaluasi"
    assert panel.fitness_card.value.text() == "N/A"

    panel.run()
    assert panel.fitness_card.value.text() != "N/A"

    panel.notify_discovery_failed("Log tidak memiliki aktivitas valid")
    assert panel.result is None
    assert not panel.run_button.isEnabled()
    assert panel.status_banner.property("statusState") == "error"
    assert "Log tidak memiliki aktivitas valid" in panel.status_banner.text()
    assert panel.fitness_card.value.text() == "N/A"

    panel.set_discovered_model(net_im, im_im, fm_im, model_name="Inductive Miner")
    panel.run()
    assert panel.result is not None

    panel.set_store(None)
    assert panel.result is None
    assert not panel.run_button.isEnabled()
    assert panel.fitness_card.value.text() == "N/A"


def test_background_worker_manager_and_embedded_mode() -> None:
    store, net, im, fm = _sample_store_and_inductive_model()
    worker_manager = WorkerManager()

    panel = EvaluationPanel(runner=worker_manager.run, show_header=False)
    assert panel.header.isHidden()

    panel.set_store(store)
    panel.set_discovered_model(
        net,
        im,
        fm,
        model_name="Inductive Miner",
        auto_run=True,
    )

    assert worker_manager.wait_all(timeout_ms=5000)
    assert panel.result is not None
    assert panel.soundness_chip.text() == "Sound"
    assert panel.fitness_card.value.text() != "N/A"