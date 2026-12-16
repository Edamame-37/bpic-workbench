"""End-to-end GUI integration tests for Tahap 2 (F08 -> F09 -> F11/F12) in MainWindow."""

from __future__ import annotations

from pathlib import Path
import time

from PySide6.QtCore import QThreadPool
from PySide6.QtWidgets import QApplication

from src.core.discovery import ALPHA, HEURISTICS, INDUCTIVE
from src.gui.main_window import MainWindow
from tests.test_loader import _trace_xml, _write_xes

_app = QApplication.instance() or QApplication([])


def _wait_for_workers(window: MainWindow, timeout_seconds: float = 20.0) -> None:
    app = QApplication.instance() or QApplication([])
    deadline = time.monotonic() + timeout_seconds
    stable_idle_checks = 0
    while time.monotonic() < deadline:
        app.processEvents()
        pool_busy = QThreadPool.globalInstance().activeThreadCount() > 0
        if window.worker_manager.is_busy() or pool_busy:
            stable_idle_checks = 0
        else:
            stable_idle_checks += 1
            if stable_idle_checks >= 2:
                return
        time.sleep(0.01)
    raise AssertionError("Worker tasks did not finish before timeout")


def _sepsis_like_xes(tmp_path: Path) -> Path:
    traces = (
        _trace_xml(
            "S01",
            [
                {"concept:name": "ER Registration", "time:timestamp": "2026-01-01T08:00:00+00:00"},
                {"concept:name": "ER Triage", "time:timestamp": "2026-01-01T08:15:00+00:00"},
                {"concept:name": "ER Sepsis Triage", "time:timestamp": "2026-01-01T08:30:00+00:00"},
                {"concept:name": "IV Antibiotics", "time:timestamp": "2026-01-01T09:00:00+00:00"},
                {"concept:name": "Release A", "time:timestamp": "2026-01-01T12:00:00+00:00"},
            ],
        )
        + _trace_xml(
            "S02",
            [
                {"concept:name": "ER Registration", "time:timestamp": "2026-01-02T10:00:00+00:00"},
                {"concept:name": "ER Triage", "time:timestamp": "2026-01-02T10:10:00+00:00"},
                {"concept:name": "ER Sepsis Triage", "time:timestamp": "2026-01-02T10:25:00+00:00"},
                {"concept:name": "Release A", "time:timestamp": "2026-01-02T13:00:00+00:00"},
            ],
        )
    )
    return _write_xes(tmp_path, "sepsis_like.xes", traces)


def test_tahap2_f08_f09_f10_f11_f12_and_anti_stale_lifecycle(
    tmp_path: Path,
    monkeypatch,
) -> None:
    window = MainWindow()
    try:
        # F08: Impor log umum (non-BPIC17)
        window.dataset_panel.load_path(_sepsis_like_xes(tmp_path))
        _wait_for_workers(window)

        store = window.dataset_panel.store()
        assert store is not None
        assert store.metadata["case_count"] == 2
        assert window.sidebar.item("discovery").badge.text() == "Idle"
        assert window.sidebar.item("visualization").badge.text() == "Waiting"
        assert window.sidebar.item("evaluation").badge.text() == "Waiting"

        # F09: Jalankan Alpha Miner
        window.navigate("discovery")
        alpha_idx = window.discovery_panel.algorithm_combo.findData(ALPHA)
        window.discovery_panel.algorithm_combo.setCurrentIndex(alpha_idx)
        window.discovery_panel.run()
        _wait_for_workers(window)

        assert window.discovery_panel.result is not None
        assert window.discovery_panel.result.algorithm == ALPHA
        assert window.sidebar.item("discovery").badge.text() == "Alpha"
        assert window.petri_net_panel.has_model()
        assert window.sidebar.item("visualization").badge.text() == "Ready"
        assert window.evaluation_panel._has_model()
        assert window.sidebar.item("evaluation").badge.text() == "Ready"

        # F10: Visualisasi dapat dibuka dan diekspor melalui GUI.
        window.navigate("visualization")
        assert window.current_route() == "visualization"
        alpha_image = tmp_path / "alpha-model.svg"
        monkeypatch.setattr(
            "src.gui.panels.petri_net_panel.QFileDialog.getSaveFileName",
            lambda *_args: (str(alpha_image), "SVG (*.svg)"),
        )
        window.petri_net_panel.export_image()
        _wait_for_workers(window)
        assert alpha_image.is_file() and alpha_image.stat().st_size > 0
        assert window.petri_net_panel.state == "ready"

        # F11 & F12: Evaluasi model Alpha Miner
        window.navigate("evaluation")
        window.evaluation_panel.run()
        _wait_for_workers(window)

        alpha_eval = window.evaluation_panel.result
        assert alpha_eval is not None
        assert alpha_eval.soundness.status in {"Sound", "Not Sound", "N/A"}
        assert window.sidebar.item("evaluation").badge.text() == alpha_eval.soundness.status
        assert "alpha" in window.evaluation_panel.comparison_results

        # F09-F12: jalankan dan evaluasi Heuristics Miner pada log yang sama.
        window.navigate("discovery")
        heuristics_idx = window.discovery_panel.algorithm_combo.findData(HEURISTICS)
        window.discovery_panel.algorithm_combo.setCurrentIndex(heuristics_idx)
        window.discovery_panel.run()
        _wait_for_workers(window)

        assert window.discovery_panel.result is not None
        assert window.discovery_panel.result.algorithm == HEURISTICS
        assert "Heuristics Miner" in window.petri_net_panel.model_label.text()
        assert window.evaluation_panel.result is None

        window.evaluation_panel.run()
        _wait_for_workers(window)
        assert window.evaluation_panel.result is not None
        assert set(window.evaluation_panel.comparison_results) == {
            "alpha",
            "heuristics",
        }

        # Anti-stale: ganti ke Inductive Miner membersihkan evaluasi lama
        window.navigate("discovery")
        inductive_idx = window.discovery_panel.algorithm_combo.findData(INDUCTIVE)
        window.discovery_panel.algorithm_combo.setCurrentIndex(inductive_idx)
        window.discovery_panel.run()
        _wait_for_workers(window)

        assert window.discovery_panel.result is not None
        assert window.discovery_panel.result.algorithm == INDUCTIVE
        assert window.petri_net_panel.has_model()
        assert "Inductive Miner" in window.petri_net_panel.model_label.text()
        assert window.evaluation_panel.result is None
        assert window.sidebar.item("discovery").badge.text() == "Inductive"
        assert window.sidebar.item("evaluation").badge.text() == "Ready"

        # Evaluasi Inductive Miner
        window.evaluation_panel.run()
        _wait_for_workers(window)
        assert window.evaluation_panel.result is not None
        assert set(window.evaluation_panel.comparison_results) == {
            "alpha",
            "heuristics",
            "inductive",
        }
        for column in range(1, 4):
            assert (
                window.evaluation_panel.comparison_table.item(0, column).text()
                != "Belum dievaluasi"
            )

        # Anti-stale: reset global membersihkan hasil discovery & evaluasi tetapi menjaga store
        window.action_bar.reset_button.click()
        assert window.dataset_panel.store() is store
        assert window.discovery_panel.result is None
        assert not window.petri_net_panel.has_model()
        assert window.petri_net_panel.state == "empty"
        assert window.evaluation_panel.result is None
        assert window.evaluation_panel.comparison_results == {}
        assert window.sidebar.item("discovery").badge.text() == "Idle"
        assert window.sidebar.item("visualization").badge.text() == "Waiting"
        assert window.sidebar.item("evaluation").badge.text() == "Waiting"

        # Anti-stale: discovery gagal membersihkan model evaluasi
        window.discovery_panel.discovery_failed.emit("Simulasi error discovery")
        assert window.petri_net_panel.state == "error"
        assert not window.petri_net_panel.has_model()
        assert window.sidebar.item("visualization").badge.text() == "Error"
        assert not window.evaluation_panel._has_model()
        assert "Evaluasi dibatalkan" in window.evaluation_panel.status_banner.text()

        # Anti-stale: impor file invalid menghapus seluruh state
        window.dataset_panel.load_path(tmp_path / "missing.xes")
        _wait_for_workers(window)
        assert window.dataset_panel.store() is None
        assert window.discovery_panel.result is None
        assert window.petri_net_panel.state == "empty"
        assert window.evaluation_panel.result is None
        assert window.sidebar.item("discovery").badge.text() == "No data"
        assert window.sidebar.item("visualization").badge.text() == "No data"
        assert window.sidebar.item("evaluation").badge.text() == "No data"
    finally:
        _wait_for_workers(window)
        window.close()
