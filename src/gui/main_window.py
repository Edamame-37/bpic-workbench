"""Disco-inspired application workspace for BPIC17 analysis panels."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, Qt, Signal
from PySide6.QtGui import QAction, QKeyEvent, QKeySequence
from PySide6.QtWidgets import (
    QFrame,
    QMainWindow,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from src.core.event_store import EventStore
from src.core.result import AnalysisResult
from src.gui.common import (
    NAVIGATION_ROUTES,
    ROUTES_BY_ID,
    APP_STYLESHEET,
    DrawerScrim,
    GlobalActionBar,
    NavigationSidebar,
    WorkspaceHeader,
)
from src.gui.panels.about_panel import AboutPanel
from src.gui.panels.case_explorer_panel import CaseExplorerPanel
from src.gui.panels.dataset_panel import DatasetPanel
from src.gui.panels.discovery_panel import DiscoveryPanel
from src.gui.panels.evaluation_panel import EvaluationPanel
from src.gui.panels.exercise_11_7_panel import Exercise117Panel
from src.gui.panels.export_panel import ExportPanel
from src.gui.panels.overview_panel import OverviewPanel
from src.gui.panels.petri_net_panel import PetriNetPanel
from src.gui.panels.rework_panel import ReworkPanel
from src.gui.panels.sequence_panel import SequencePanel

try:  # Panel filtering UAS (A3). Selama belum tersedia, tampilkan placeholder.
    from src.gui.panels.filtering_panel import FilteringPanel
except ImportError:  # pragma: no cover - bergantung pada merge panel A3
    FilteringPanel = None
from src.gui.worker import WorkerManager

APPLICATION_TITLE = "Process Mining Desktop Workbench"
NAVIGATION_AREAS = tuple(
    (route.title, route.description) for route in NAVIGATION_ROUTES
)


class WorkspaceRoot(QWidget):
    resized = Signal()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.resized.emit()


class PageScrollArea(QScrollArea):
    """Scrollable viewport for a workspace page taller than the window."""

    def __init__(self, content: QWidget) -> None:
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setWidget(content)
        self.setStyleSheet(
            "QScrollArea { background:transparent; }"
            "QScrollArea > QWidget > QWidget { background:transparent; }"
            "QScrollBar:vertical { background:#eef2f7;width:10px;margin:0; }"
            "QScrollBar::handle:vertical { background:#c3cede;border-radius:5px;min-height:32px; }"
            "QScrollBar::handle:vertical:hover { background:#94a3b8; }"
            "QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical { height:0; }"
            "QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical { background:transparent; }"
        )


class MainWindow(QMainWindow):
    """Coordinate dataset state, navigation, analyses, and global actions."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(APPLICATION_TITLE)
        self.resize(1280, 820)
        self.setStyleSheet(APP_STYLESHEET)

        self.worker_manager = WorkerManager(self)
        runner = self.worker_manager.run

        self.dataset_panel = DatasetPanel(runner=runner)
        self.overview_panel = OverviewPanel(runner=runner)
        self.filtering_panel = _build_filtering_panel(runner)
        self.exercise_11_7_panel = Exercise117Panel(runner=runner)
        self.rework_panel = ReworkPanel(runner=runner)
        self.sequence_panel = SequencePanel(runner=runner)
        self.case_explorer_panel = CaseExplorerPanel()
        self.discovery_panel = DiscoveryPanel(runner=runner)
        self.petri_net_panel = PetriNetPanel(runner=runner)
        self.evaluation_panel = EvaluationPanel(runner=runner)
        self.export_panel = ExportPanel(runner=runner)
        self.about_panel = AboutPanel()

        self._panels: dict[str, QWidget] = {
            "dataset": self.dataset_panel,
            "overview": self.overview_panel,
            "filtering": self.filtering_panel,
            "exercise_11_7": self.exercise_11_7_panel,
            "rework": self.rework_panel,
            "sequence": self.sequence_panel,
            "explorer": self.case_explorer_panel,
            "discovery": self.discovery_panel,
            "visualization": self.petri_net_panel,
            "evaluation": self.evaluation_panel,
            "export": self.export_panel,
            "about": self.about_panel,
        }

        self.root = WorkspaceRoot()
        self.root.setObjectName("workspaceRoot")
        self.sidebar = NavigationSidebar(self.root)
        self.scrim = DrawerScrim(self.root)
        self.header = WorkspaceHeader()
        self.action_bar = GlobalActionBar()
        self.pages = QStackedWidget()
        self._page_indexes: dict[str, int] = {}
        self._page_views: dict[str, PageScrollArea] = {}
        for route in NAVIGATION_ROUTES:
            view = PageScrollArea(self._panels[route.route_id])
            self._page_views[route.route_id] = view
            self._page_indexes[route.route_id] = self.pages.addWidget(view)

        central_layout = QVBoxLayout(self.root)
        central_layout.setContentsMargins(0, 0, 0, 0)
        central_layout.setSpacing(0)
        central_layout.addWidget(self.header)
        central_layout.addWidget(self.pages, 1)
        central_layout.addWidget(self.action_bar)
        self.setCentralWidget(self.root)

        self._navigation_open = False
        self._drawer_animation = QPropertyAnimation(self.sidebar, b"pos", self)
        self._drawer_animation.setDuration(180)
        self._drawer_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._drawer_animation.finished.connect(self._on_drawer_animation_finished)
        self.scrim.hide()

        self._history = ["dataset"]
        self._history_index = 0
        self._shortcut_actions: dict[str, QAction] = {}

        self._connect_signals()
        self._install_shortcuts()
        self.action_bar.set_dataset_active(False)
        self.navigate("dataset", record_history=False)
        self._refresh_navigation_state()
        self.root.resized.connect(self._position_overlays)
        self._position_overlays()

    def _connect_signals(self) -> None:
        self.sidebar.route_requested.connect(self._navigate_from_drawer)
        self.sidebar.close_requested.connect(self.close_navigation)
        self.scrim.clicked.connect(self.close_navigation)
        self.header.menu_requested.connect(self.toggle_navigation)
        self.header.back_requested.connect(self.go_back)
        self.header.forward_requested.connect(self.go_forward)

        self.action_bar.import_requested.connect(self._import_dataset)
        self.action_bar.reset_requested.connect(self._reset_results)
        self.action_bar.rerun_requested.connect(self._rerun_results)
        self.action_bar.export_requested.connect(lambda: self.navigate("export"))
        self.action_bar.about_requested.connect(lambda: self.navigate("about"))

        self.dataset_panel.store_changed.connect(self._set_store)
        self.dataset_panel.load_started.connect(self._on_load_started)
        self.dataset_panel.load_failed.connect(self._on_load_failed)
        self.overview_panel.open_case_requested.connect(self._open_case)
        if hasattr(self.filtering_panel, "open_case_requested"):
            self.filtering_panel.open_case_requested.connect(self._open_case)
        self._filtering_state = "idle"
        if hasattr(self.filtering_panel, "state_changed"):
            self.filtering_panel.state_changed.connect(self._on_filtering_state_changed)
        self.exercise_11_7_panel.open_case_requested.connect(self._open_case)
        self.rework_panel.open_case_requested.connect(self._open_case)
        self.sequence_panel.open_case_requested.connect(self._open_case)
        self.exercise_11_7_panel.results_changed.connect(self._sync_export_results)
        self.rework_panel.results_changed.connect(self._sync_export_results)
        self.sequence_panel.results_changed.connect(self._sync_export_results)
        self.case_explorer_panel.case_changed.connect(self._on_case_changed)
        self.discovery_panel.model_cleared.connect(self._on_discovery_cleared)
        self.discovery_panel.model_discovered.connect(self._on_model_discovered)
        self.discovery_panel.discovery_failed.connect(self._on_discovery_failed)
        self.petri_net_panel.state_changed.connect(self._refresh_navigation_state)
        self.evaluation_panel.evaluation_changed.connect(self._refresh_navigation_state)
        self.export_panel.reset_requested.connect(self._reset_results)
        self.export_panel.rerun_requested.connect(self._rerun_results)
        self.export_panel.state_changed.connect(self._on_export_state_changed)

    def _install_shortcuts(self) -> None:
        route_shortcuts = {
            "dataset": "Ctrl+1",
            "overview": "Ctrl+2",
            "filtering": "Ctrl+Shift+F",
            "exercise_11_7": "Ctrl+3",
            "rework": "Ctrl+4",
            "sequence": "Ctrl+5",
            "explorer": "Ctrl+6",
            "discovery": "Ctrl+9",
            "visualization": "Ctrl+Shift+9",
            "evaluation": "Ctrl+0",
            "export": "Ctrl+7",
            "about": "Ctrl+8",
        }
        for route_id, shortcut in route_shortcuts.items():
            self._add_shortcut(
                f"route:{route_id}", shortcut, lambda route=route_id: self.navigate(route)
            )
        self._add_shortcut("import", "Ctrl+O", self._import_dataset)
        self._add_shortcut("rerun", "Ctrl+R", self._rerun_results)
        self._add_shortcut("back", "Alt+Left", self.go_back)
        self._add_shortcut("forward", "Alt+Right", self.go_forward)
        self._add_shortcut("about", "F1", lambda: self.navigate("about"))
        self._add_shortcut("navigation", "Ctrl+B", self.toggle_navigation)

    def _add_shortcut(
        self,
        name: str,
        shortcut: str,
        callback: Callable[[], None],
    ) -> None:
        action = QAction(self)
        action.setShortcut(QKeySequence(shortcut))
        action.triggered.connect(lambda _checked=False: callback())
        self.addAction(action)
        self._shortcut_actions[name] = action

    def navigate(self, route_id: str, record_history: bool = True) -> None:
        """Show one workspace route and optionally add it to navigation history."""

        if route_id not in self._page_indexes:
            raise ValueError(f"Unknown navigation route: {route_id}")
        if record_history and self.current_route() != route_id:
            self._history = self._history[: self._history_index + 1]
            self._history.append(route_id)
            self._history_index = len(self._history) - 1

        self.pages.setCurrentIndex(self._page_indexes[route_id])
        self.sidebar.set_current(route_id)
        route = ROUTES_BY_ID[route_id]
        context = ""
        if route_id == "explorer" and self.case_explorer_panel.current_case:
            context = f"Case {self.case_explorer_panel.current_case}"
        self.header.set_route(route.title, context)
        self._update_history_actions()

    def _navigate_from_drawer(self, route_id: str) -> None:
        self.navigate(route_id)
        self.close_navigation()

    def is_navigation_open(self) -> bool:
        return self._navigation_open

    def open_navigation(self) -> None:
        if self._navigation_open:
            return
        self._navigation_open = True
        self.scrim.setGeometry(self.root.rect())
        self.scrim.show()
        self.scrim.raise_()
        self.sidebar.setGeometry(
            self.sidebar.x(), 0, self.sidebar.DRAWER_WIDTH, self.root.height()
        )
        self.sidebar.show()
        self.sidebar.raise_()
        self._animate_drawer(QPoint(0, 0))

    def close_navigation(self) -> None:
        if not self._navigation_open:
            return
        self._navigation_open = False
        self._animate_drawer(QPoint(-self.sidebar.DRAWER_WIDTH, 0))

    def toggle_navigation(self) -> None:
        if self._navigation_open:
            self.close_navigation()
        else:
            self.open_navigation()

    def _animate_drawer(self, target: QPoint) -> None:
        self._drawer_animation.stop()
        self._drawer_animation.setStartValue(self.sidebar.pos())
        self._drawer_animation.setEndValue(target)
        self._drawer_animation.start()

    def _on_drawer_animation_finished(self) -> None:
        if not self._navigation_open:
            self.scrim.hide()

    def _position_overlays(self) -> None:
        self.scrim.setGeometry(self.root.rect())
        x = 0 if self._navigation_open else -self.sidebar.DRAWER_WIDTH
        self.sidebar.setGeometry(x, 0, self.sidebar.DRAWER_WIDTH, self.root.height())
        if self._navigation_open:
            self.scrim.raise_()
            self.sidebar.raise_()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape and self._navigation_open:
            self.close_navigation()
            event.accept()
            return
        super().keyPressEvent(event)

    def current_route(self) -> str:
        current = self.pages.currentWidget()
        for route_id, view in self._page_views.items():
            if view is current:
                return route_id
        return "dataset"

    def go_back(self) -> None:
        if self._history_index <= 0:
            return
        self._history_index -= 1
        self.navigate(self._history[self._history_index], record_history=False)

    def go_forward(self) -> None:
        if self._history_index >= len(self._history) - 1:
            return
        self._history_index += 1
        self.navigate(self._history[self._history_index], record_history=False)

    def _update_history_actions(self) -> None:
        self.header.set_history_available(
            back=self._history_index > 0,
            forward=self._history_index < len(self._history) - 1,
        )

    def _import_dataset(self) -> None:
        self.navigate("dataset")
        self.dataset_panel.choose_file()

    def _on_load_started(self, path: str) -> None:
        self.sidebar.set_status("dataset", "Loading", "loading")
        self.header.set_dataset(f"Memuat: {path}")
        self.sidebar.set_dataset_context("Loading dataset", path)
        self.action_bar.status.setText("Import XES berjalan...")

    def _on_load_failed(self, message: str) -> None:
        self.sidebar.set_status("dataset", "Error", "error")
        self.header.set_dataset("Import gagal")
        self.sidebar.set_dataset_context("Import failed", message)
        self.action_bar.status.setText(message)
        self.navigate("dataset")

    def _set_store(self, store: EventStore | None) -> None:
        self.export_panel.set_store(store)
        self.about_panel.set_store(store)
        self.overview_panel.set_store(store)
        self.filtering_panel.set_store(store)
        self.exercise_11_7_panel.set_store(store)
        self.rework_panel.set_store(store)
        self.sequence_panel.set_store(store)
        self.case_explorer_panel.set_store(store)
        self.discovery_panel.set_store(store)
        self.petri_net_panel.set_store(store)
        self.evaluation_panel.set_store(store)
        self._sync_export_results()

        if store is None:
            self.header.set_dataset("Tidak ada dataset aktif")
            self.sidebar.set_dataset_context("No active dataset", "Import an XES file to begin")
            self.action_bar.status.setText("Tidak ada dataset aktif")
            self.action_bar.set_dataset_active(False)
            self.navigate("dataset")
        else:
            metadata = store.metadata
            name = metadata.get("file_name", metadata.get("dataset_name", "-"))
            cases = metadata.get("case_count", "-")
            events = metadata.get("event_count", "-")
            self.header.set_dataset(f"{name} | {cases} case | {events} event")
            self.sidebar.set_dataset_context(str(name), f"{cases} case | {events} event")
            self.action_bar.status.setText(f"Dataset aktif: {name}")
            self.action_bar.set_dataset_active(True)
            self.navigate("overview")
        self._refresh_navigation_state()

    def _on_filtering_state_changed(self, state: object = "idle") -> None:
        """FilteringPanel.state_changed(str): idle/ready/running/filtered/error."""
        self._filtering_state = str(state or "idle")
        self._refresh_navigation_state()

    def _open_case(self, case_id: str, row_ids: list[object]) -> None:
        self.case_explorer_panel.open_case(case_id, row_ids)
        self.navigate("explorer")

    def _on_case_changed(self, case_id: object) -> None:
        self._refresh_navigation_state()
        if self.current_route() == "explorer":
            context = f"Case {case_id}" if case_id else ""
            self.header.set_route(ROUTES_BY_ID["explorer"].title, context)

    def _collect_results(self) -> list[AnalysisResult]:
        return [
            *self.exercise_11_7_panel.results(),
            *self.rework_panel.results(),
            *self.sequence_panel.results(),
        ]

    def _sync_export_results(self) -> None:
        self.export_panel.set_results(self._collect_results())
        self._refresh_navigation_state()

    def _on_discovery_cleared(self) -> None:
        self.evaluation_panel.set_discovered_model(None, None, None)
        self.petri_net_panel.clear()
        self._refresh_navigation_state()

    def _on_model_discovered(self, result: object) -> None:
        self.evaluation_panel.set_discovered_model(
            result.net,
            result.initial_marking,
            result.final_marking,
            model_name=result.model_name,
            log_override=result.log,
        )
        self.petri_net_panel.set_model(
            result.net,
            result.initial_marking,
            result.final_marking,
            model_name=result.model_name,
        )
        self._refresh_navigation_state()

    def _on_discovery_failed(self, message: str) -> None:
        self.evaluation_panel.notify_discovery_failed(message)
        self.petri_net_panel.show_error(message)
        self._refresh_navigation_state()

    def _reset_results(self) -> None:
        """Clear derived results while preserving the parsed EventStore."""

        self.overview_panel.reset()
        self.exercise_11_7_panel.reset()
        self.rework_panel.reset_results()
        self.sequence_panel.reset()
        self.case_explorer_panel.clear_selection()
        self.discovery_panel.reset()
        self.petri_net_panel.clear()
        self.evaluation_panel.reset()
        self._sync_export_results()

    def _rerun_results(self) -> None:
        """Recompute all analyses from the active store without parsing XES again."""

        if self.dataset_panel.store() is None:
            return
        self._reset_results()
        self.overview_panel.refresh()
        self.exercise_11_7_panel.run()
        self.rework_panel.run_analysis()
        self.sequence_panel.run()

    def _on_export_state_changed(self, state: str) -> None:
        if state == "exporting":
            self.sidebar.set_status("export", "Exporting", "loading")
        elif state == "success":
            self.sidebar.set_status("export", "Saved", "ready")
        elif state == "error":
            self.sidebar.set_status("export", "Error", "error")
        else:
            self._refresh_navigation_state()

    def _refresh_navigation_state(self) -> None:
        store = self.dataset_panel.store()
        self.sidebar.set_status("about", "Info", "ready")
        if store is None:
            self.sidebar.set_status("dataset", "No data", "warning")
            for route_id in (
                "overview",
                "filtering",
                "exercise_11_7",
                "rework",
                "sequence",
                "explorer",
                "discovery",
                "visualization",
                "evaluation",
                "export",
            ):
                self.sidebar.set_status(route_id, "No data", "idle")
            return

        self.sidebar.set_status("dataset", "Ready", "ready")
        self.sidebar.set_status("overview", "Ready", "ready")
        if getattr(self.filtering_panel, "is_placeholder", False):
            self.sidebar.set_status("filtering", "Belum ada", "warning")
        else:
            filtering_states = {
                "filtered": ("Filtered", "ready"),
                "running": ("Running", "loading"),
                "loading": ("Running", "loading"),
                "saving": ("Saving", "loading"),
                "error": ("Error", "error"),
            }
            text, style = filtering_states.get(self._filtering_state, ("Ready", "idle"))
            self.sidebar.set_status("filtering", text, style)
        self._set_result_status(
            "exercise_11_7", self.exercise_11_7_panel.results(), 5
        )
        self._set_result_status("rework", self.rework_panel.results(), 2)
        self._set_result_status("sequence", self.sequence_panel.results(), 1)
        case_id = self.case_explorer_panel.current_case
        self.sidebar.set_status(
            "explorer",
            f"Case {case_id}" if case_id else "Ready",
            "ready" if case_id else "idle",
        )
        discovery_res = self.discovery_panel.result
        if discovery_res is not None:
            self.sidebar.set_status("discovery", discovery_res.algorithm.title(), "ready")
        else:
            self.sidebar.set_status("discovery", "Idle", "idle")

        visualization_states = {
            "rendering": ("Rendering", "loading"),
            "exporting": ("Exporting", "loading"),
            "ready": ("Ready", "ready"),
            "error": ("Error", "error"),
            "empty": ("Waiting", "idle"),
        }
        visualization_text, visualization_style = visualization_states.get(
            self.petri_net_panel.state,
            ("Waiting", "idle"),
        )
        self.sidebar.set_status(
            "visualization",
            visualization_text,
            visualization_style,
        )

        eval_res = self.evaluation_panel.result
        if eval_res is not None:
            soundness_status = eval_res.soundness.status
            eval_state = "ready" if soundness_status == "Sound" else "warning"
            self.sidebar.set_status("evaluation", soundness_status, eval_state)
        elif discovery_res is not None:
            self.sidebar.set_status("evaluation", "Ready", "warning")
        else:
            self.sidebar.set_status("evaluation", "Waiting", "idle")

        results = self._collect_results()
        export_ready = len(results) == 8
        self.sidebar.set_status(
            "export",
            "Ready" if export_ready else "Waiting",
            "ready" if export_ready else "idle",
        )

    def _set_result_status(
        self,
        route_id: str,
        results: list[AnalysisResult],
        expected: int,
    ) -> None:
        if not results:
            self.sidebar.set_status(route_id, "Idle", "idle")
            return
        all_ok = len(results) >= expected and all(result.status == "ok" for result in results)
        self.sidebar.set_status(
            route_id,
            "Ready" if all_ok else "Partial",
            "ready" if all_ok else "warning",
        )


class _FilteringPlaceholder(QWidget):
    """Ditampilkan bila panel filtering (A3) belum di-merge."""

    is_placeholder = True

    def __init__(self) -> None:
        super().__init__()
        from src.gui.common.components import EmptyState

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.addWidget(
            EmptyState(
                "Event Log Filtering belum tersedia",
                "Modul src/gui/panels/filtering_panel.py (FilteringPanel) belum ada di "
                "branch ini. Merge panel filtering untuk Soal UAS A.1-A.7.",
            )
        )
        layout.addStretch(1)

    def set_store(self, _store: object) -> None:
        return None


def _build_filtering_panel(runner):
    """FilteringPanel(runner=...) bila tersedia; bila tidak, placeholder."""
    if FilteringPanel is None:
        return _FilteringPlaceholder()
    return FilteringPanel(runner=runner)
