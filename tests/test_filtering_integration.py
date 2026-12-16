"""A5 - Integrasi halaman Event Log Filtering (UAS) ke MainWindow.

Kontrak FilteringPanel (A3) yang diharapkan main window:
    FilteringPanel(runner=...)                  # konstruktor
    .set_store(store | None)                    # dataset baru / kosong
    .open_case_requested = Signal(str, list)    # opsional: buka case di explorer
    .state_changed = Signal(str)                # opsional: idle/ready/running/filtered/error
"""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QApplication, QWidget

import src.gui.main_window as main_window_module
from src.gui.common import NAVIGATION_ROUTES
from src.gui.main_window import MainWindow
from tests.test_ordering import build_store

_app = QApplication.instance() or QApplication([])


class StubFilteringPanel(QWidget):
    open_case_requested = Signal(str, list)
    state_changed = Signal(str)

    def __init__(self, runner=None) -> None:
        super().__init__()
        self.runner = runner
        self.stores: list = []
        self.result = None

    def set_store(self, store) -> None:
        self.stores.append(store)
        self.result = None


def test_filtering_route_is_registered_in_workspace_group():
    route = next(r for r in NAVIGATION_ROUTES if r.route_id == "filtering")
    assert route.title == "Event Log Filtering"
    assert route.group == "WORKSPACE"
    assert route.shortcut == "Ctrl+Shift+F"


def test_placeholder_used_when_panel_missing(monkeypatch):
    monkeypatch.setattr(main_window_module, "FilteringPanel", None)
    window = MainWindow()
    try:
        assert getattr(window.filtering_panel, "is_placeholder", False)
        window.navigate("filtering")
        assert window.current_route() == "filtering"
        window._set_store(build_store({"c1": ["A", "B"]}))  # tidak boleh error
    finally:
        window.close()


def test_real_panel_contract_is_wired(monkeypatch):
    monkeypatch.setattr(main_window_module, "FilteringPanel", StubFilteringPanel)
    window = MainWindow()
    try:
        panel = window.filtering_panel
        assert isinstance(panel, StubFilteringPanel)
        assert panel.runner is not None  # memakai worker aplikasi

        store = build_store({"c1": ["A_SUBMITTED", "A_DECLINED"], "c2": ["A_SUBMITTED"]})
        window._set_store(store)
        assert panel.stores[-1] is store

        window.navigate("filtering")
        assert window.current_route() == "filtering"

        panel.open_case_requested.emit("c1", [0, 1])
        assert window.current_route() == "explorer"
        assert window.case_explorer_panel.current_case == "c1"

        monkeypatch.setattr(window.dataset_panel, "store", lambda: store)
        panel.state_changed.emit("filtered")
        assert "Filtered" in window.sidebar.item("filtering").badge.text()

        window._set_store(None)
        assert panel.stores[-1] is None
    finally:
        window.close()


def test_panel_from_main_loads_or_falls_back():
    """Panel A3 di main memakai src.core.filtering (A2); bila belum ada -> placeholder."""
    window = MainWindow()
    try:
        assert "filtering" in window.sidebar.route_ids()
        window.navigate("filtering")
        assert window.current_route() == "filtering"
    finally:
        window.close()
