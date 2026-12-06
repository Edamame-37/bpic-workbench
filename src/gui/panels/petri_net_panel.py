"""Interactive F10 Petri net visualization and image export panel."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from pm4py.objects.petri_net.obj import Marking, PetriNet
from PySide6.QtCore import QByteArray, QRectF, Qt, Signal
from PySide6.QtGui import QPainter, QWheelEvent
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtSvgWidgets import QGraphicsSvgItem
from PySide6.QtWidgets import (
    QFileDialog,
    QGraphicsScene,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from src.core.event_store import EventStore
from src.core.petri_net_viz import (
    PetriNetVisualizationError,
    export_render_result,
    render_petri_net,
)
from src.core.petri_layout.pipeline import PetriNetRenderResult
from src.gui.common import (
    EmptyState,
    PageHeader,
    PrimaryButton,
    SecondaryButton,
    SectionCard,
    StatusBanner,
)

Runner = Callable[[Callable[[], object], Callable[[object], None]], object]


class PetriNetGraphicsView(QGraphicsView):
    """Display an SVG Petri net with bounded zoom and hand-drag panning."""

    zoom_changed = Signal(float)
    MIN_SCALE = 0.1
    MAX_SCALE = 4.0
    INITIAL_READABLE_SCALE = 0.2
    ZOOM_STEP = 1.2

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._scene = QGraphicsScene(self)
        self._renderer: QSvgRenderer | None = None
        self._svg_item: QGraphicsSvgItem | None = None
        self._overview_scale = 1.0
        self._opened_at_readable_scale = False
        self.setScene(self._scene)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setRenderHints(
            QPainter.RenderHint.Antialiasing
            | QPainter.RenderHint.TextAntialiasing
            | QPainter.RenderHint.SmoothPixmapTransform
        )
        self.setMinimumHeight(480)
        self.setStyleSheet(
            "QGraphicsView { background:#ffffff; border:1px solid #d8e0ea; "
            "border-radius:8px; }"
        )

    @property
    def has_svg(self) -> bool:
        return self._svg_item is not None and self._renderer is not None

    @property
    def current_scale(self) -> float:
        return float(self.transform().m11())

    @property
    def overview_scale(self) -> float:
        return self._overview_scale

    @property
    def opened_at_readable_scale(self) -> bool:
        return self._opened_at_readable_scale

    def load_svg(self, svg_bytes: bytes) -> None:
        renderer = QSvgRenderer(QByteArray(svg_bytes), self)
        if not renderer.isValid():
            renderer.deleteLater()
            raise ValueError("Renderer Qt tidak dapat membaca SVG hasil visualisasi.")

        self.clear_svg()
        item = QGraphicsSvgItem()
        item.setSharedRenderer(renderer)
        self._scene.addItem(item)
        bounds = item.boundingRect()
        self._scene.setSceneRect(bounds.adjusted(-24, -24, 24, 24))
        self._renderer = renderer
        self._svg_item = item
        self.open_readable_view()

    def clear_svg(self) -> None:
        self._scene.clear()
        if self._renderer is not None:
            self._renderer.deleteLater()
        self._renderer = None
        self._svg_item = None
        self._overview_scale = 1.0
        self._opened_at_readable_scale = False
        self.resetTransform()
        self._scene.setSceneRect(QRectF())
        self.zoom_changed.emit(1.0)

    def zoom_in(self) -> None:
        self.zoom_by(self.ZOOM_STEP)

    def zoom_out(self) -> None:
        self.zoom_by(1.0 / self.ZOOM_STEP)

    def zoom_by(self, factor: float) -> None:
        current_scale = self.current_scale
        if current_scale <= 0:
            return
        if factor > 1.0 and current_scale < self.MIN_SCALE:
            adjusted_factor = self.MIN_SCALE / current_scale
        else:
            target_scale = current_scale * factor
            if target_scale > self.MAX_SCALE:
                adjusted_factor = self.MAX_SCALE / current_scale
            elif target_scale < self.MIN_SCALE:
                if factor < 1.0 and current_scale > self.MIN_SCALE:
                    adjusted_factor = self.MIN_SCALE / current_scale
                else:
                    return
            else:
                adjusted_factor = factor
        self.scale(adjusted_factor, adjusted_factor)
        self.zoom_changed.emit(self.current_scale)

    def fit_to_view(self) -> None:
        if not self.has_svg or self._svg_item is None:
            return
        self.resetTransform()
        self.fitInView(self._scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
        self._overview_scale = self.current_scale
        self._opened_at_readable_scale = False
        self.zoom_changed.emit(self.current_scale)

    def open_readable_view(self) -> None:
        """Open large diagrams legibly while preserving full overview on demand."""

        if not self.has_svg or self._svg_item is None:
            return
        self.resetTransform()
        self.fitInView(self._scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
        self._overview_scale = self.current_scale
        self._opened_at_readable_scale = (
            self._overview_scale < self.INITIAL_READABLE_SCALE
        )
        if self._opened_at_readable_scale:
            self.resetTransform()
            self.scale(self.INITIAL_READABLE_SCALE, self.INITIAL_READABLE_SCALE)
            self.centerOn(self._scene.sceneRect().center())
        self.zoom_changed.emit(self.current_scale)

    def reset_zoom(self) -> None:
        if not self.has_svg:
            return
        self.resetTransform()
        self.centerOn(self._scene.sceneRect().center())
        self.zoom_changed.emit(1.0)

    def wheelEvent(self, event: QWheelEvent) -> None:
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.zoom_by(
                self.ZOOM_STEP if event.angleDelta().y() > 0 else 1.0 / self.ZOOM_STEP
            )
            event.accept()
            return
        super().wheelEvent(event)


class PetriNetPanel(QWidget):
    """Render, inspect, and export the active model produced by discovery."""

    state_changed = Signal(str)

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
        self._net: PetriNet | None = None
        self._initial_marking: Marking | None = None
        self._final_marking: Marking | None = None
        self._model_name = ""
        self._svg_bytes: bytes | None = None
        self._render_result: PetriNetRenderResult | None = None
        self._generation = 0
        self._running = False
        self.state = "empty"

        self.export_button = PrimaryButton("Ekspor Gambar", "export")
        self.header = PageHeader(
            "Visualisasi Petri Net",
            "F10 · Periksa place, transition, arc, serta initial/final marking dari model aktif.",
        )
        self.header.actions.addWidget(self.export_button)
        self.header.setVisible(show_header)

        self.status_banner = StatusBanner(
            "Impor event log dan jalankan Process Discovery terlebih dahulu."
        )
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setVisible(False)
        self.model_label = QLabel("Model aktif: Belum ada")
        self.model_label.setProperty("role", "sectionSubtitle")
        self.model_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )

        self.zoom_out_button = SecondaryButton("Zoom Out")
        self.zoom_in_button = SecondaryButton("Zoom In")
        self.fit_button = SecondaryButton("Fit to View")
        self.reset_zoom_button = SecondaryButton("Reset 100%", "reset")
        self.relayout_button = SecondaryButton("Relayout", "rerun")
        self.zoom_label = QLabel("100%")
        self.zoom_label.setMinimumWidth(64)
        self.zoom_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.toolbar = SectionCard(
            "Kontrol Tampilan",
            "Gunakan tombol, Ctrl + scroll untuk zoom, dan drag untuk menggeser model.",
        )
        toolbar_row = QHBoxLayout()
        toolbar_row.addWidget(self.zoom_out_button)
        toolbar_row.addWidget(self.zoom_in_button)
        toolbar_row.addWidget(self.fit_button)
        toolbar_row.addWidget(self.reset_zoom_button)
        toolbar_row.addWidget(self.relayout_button)
        toolbar_row.addWidget(self.zoom_label)
        toolbar_row.addStretch(1)
        self.toolbar.body.addLayout(toolbar_row)

        self.empty_state = EmptyState(
            "Belum ada model",
            "Jalankan Alpha Miner atau Inductive Miner pada halaman Process Discovery.",
            "analytics",
        )
        self.graphics_view = PetriNetGraphicsView()
        self.content_stack = QStackedWidget()
        self.content_stack.addWidget(self.empty_state)
        self.content_stack.addWidget(self.graphics_view)

        self.legend = QLabel(
            "Initial marking ditampilkan sebagai place awal bertanda; final marking sebagai double circle."
        )
        self.legend.setProperty("role", "sectionSubtitle")
        self.legend.setWordWrap(True)
        self.diagnostics_label = QLabel(
            "Places: 0 | Transitions: 0 | Arcs: 0 | Layout: Waiting"
        )
        self.diagnostics_label.setProperty("role", "sectionSubtitle")
        self.diagnostics_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)
        layout.addWidget(self.header)
        layout.addWidget(self.progress)
        layout.addWidget(self.status_banner)
        layout.addWidget(self.model_label)
        layout.addWidget(self.toolbar)
        layout.addWidget(self.content_stack, 1)
        layout.addWidget(self.diagnostics_label)
        layout.addWidget(self.legend)

        self.zoom_out_button.clicked.connect(self.graphics_view.zoom_out)
        self.zoom_in_button.clicked.connect(self.graphics_view.zoom_in)
        self.fit_button.clicked.connect(self.graphics_view.fit_to_view)
        self.reset_zoom_button.clicked.connect(self.graphics_view.reset_zoom)
        self.relayout_button.clicked.connect(self.relayout)
        self.graphics_view.zoom_changed.connect(self._show_zoom)
        self.export_button.clicked.connect(self.export_image)
        self._refresh_controls()

    def set_store(self, store: EventStore | None) -> None:
        self._store = store
        self.clear()

    def set_model(
        self,
        net: PetriNet,
        initial_marking: Marking,
        final_marking: Marking,
        *,
        model_name: str = "",
    ) -> None:
        """Render a newly discovered model and invalidate the previous view."""
        self._generation += 1
        self._net = net
        self._initial_marking = initial_marking
        self._final_marking = final_marking
        self._model_name = model_name.strip() or getattr(net, "name", "Petri Net")
        self._start_render(force=False)

    def relayout(self) -> None:
        """Recompute geometry without deleting the discovery result."""

        if self._net is None or self._initial_marking is None or self._final_marking is None:
            return
        self._generation += 1
        self._start_render(force=True)

    def _start_render(self, *, force: bool) -> None:
        net = self._net
        initial_marking = self._initial_marking
        final_marking = self._final_marking
        if net is None or initial_marking is None or final_marking is None:
            return
        generation = self._generation
        self._running = True
        self.graphics_view.clear_svg()
        self.content_stack.setCurrentWidget(self.empty_state)
        self.empty_state.title.setText("Merender model")
        self.empty_state.message.setText(
            "Menyusun layout Petri net menggunakan PM4Py dan Graphviz."
        )
        self.model_label.setText(f"Model aktif: {self._model_name}")
        verb = "Menghitung ulang layout" if force else "Merender"
        self.status_banner.set_loading(f"{verb} {self._model_name}…")
        self.progress.setVisible(True)
        self._set_state("rendering")
        self._refresh_controls()

        errors: list[BaseException] = []

        def job() -> PetriNetRenderResult | None:
            try:
                return render_petri_net(
                    net,
                    initial_marking,
                    final_marking,
                    force=force,
                )
            except BaseException as exc:
                errors.append(exc)
                return None

        def on_done(result: object) -> None:
            if generation != self._generation:
                return
            self._running = False
            self.progress.setVisible(False)
            if errors or not isinstance(result, PetriNetRenderResult):
                self._apply_error(errors[0] if errors else RuntimeError("tanpa hasil layout"))
                return
            try:
                self.graphics_view.load_svg(result.svg_bytes)
            except Exception as exc:
                self._apply_error(exc)
                return
            self._render_result = result
            self._svg_bytes = result.svg_bytes
            self.content_stack.setCurrentWidget(self.graphics_view)
            diagnostics = result.diagnostics
            spec = result.spec
            readable_view_message = ""
            if self.graphics_view.opened_at_readable_scale:
                readable_view_message = (
                    f" Model besar dibuka pada {self.graphics_view.current_scale * 100:.0f}% "
                    "agar terbaca; Fit to View menampilkan overview penuh."
                )
            self.diagnostics_label.setText(
                f"Places: {spec.place_count} | Transitions: {spec.transition_count} | "
                f"Arcs: {len(spec.arcs)} | Profile: {result.profile.name} | "
                f"Layout: {'preview' if result.is_best_effort_preview else diagnostics.status} | "
                f"Crossings: {diagnostics.edge_crossings}"
            )
            if result.is_best_effort_preview:
                self.status_banner.set_warning(
                    f"{self._model_name} ditampilkan sebagai best-effort preview; "
                    f"{diagnostics.violation_summary()}, "
                    f"crossings={diagnostics.edge_crossings}, "
                    f"profile={result.profile.name}. Topologi tetap dipertahankan."
                    f"{readable_view_message}"
                )
            else:
                self.status_banner.set_success(
                    f"{self._model_name} siap; {diagnostics.summary()}. "
                    "Gunakan zoom, fit, atau drag untuk menelusuri model."
                    f"{readable_view_message}"
                )
            self._set_state("ready")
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

    def clear(self, message: str | None = None) -> None:
        self._generation += 1
        self._running = False
        self._net = None
        self._initial_marking = None
        self._final_marking = None
        self._model_name = ""
        self._svg_bytes = None
        self._render_result = None
        self.progress.setVisible(False)
        self.graphics_view.clear_svg()
        self.content_stack.setCurrentWidget(self.empty_state)
        self.empty_state.title.setText("Belum ada model")
        self.empty_state.message.setText(
            "Jalankan Alpha Miner atau Inductive Miner pada halaman Process Discovery."
        )
        self.model_label.setText("Model aktif: Belum ada")
        self.diagnostics_label.setText(
            "Places: 0 | Transitions: 0 | Arcs: 0 | Layout: Waiting"
        )
        if message:
            self.status_banner.set_idle(message)
        elif self._store is None:
            self.status_banner.set_idle(
                "Impor event log dan jalankan Process Discovery terlebih dahulu."
            )
        else:
            self.status_banner.set_idle(
                "Dataset siap. Jalankan Process Discovery untuk membuat model."
            )
        self._set_state("empty")
        self._refresh_controls()

    def show_error(self, message: str) -> None:
        self.clear()
        self.empty_state.title.setText("Visualisasi tidak tersedia")
        self.empty_state.message.setText(message)
        self.status_banner.set_error(message)
        self._set_state("error")
        self._refresh_controls()

    def has_model(self) -> bool:
        return (
            self.state == "ready"
            and self._net is not None
            and self._svg_bytes is not None
            and self._render_result is not None
            and self.graphics_view.has_svg
        )

    def export_image(self) -> None:
        if not self.has_model() or self._running:
            return
        selected_path, selected_filter = QFileDialog.getSaveFileName(
            self,
            "Ekspor Gambar Petri Net",
            "petri-net.svg",
            "SVG (*.svg);;PNG (*.png)",
        )
        if not selected_path:
            return

        destination = Path(selected_path)
        if not destination.suffix:
            destination = destination.with_suffix(
                ".png" if "PNG" in selected_filter.upper() else ".svg"
            )
        if destination.suffix.lower() not in {".svg", ".png"}:
            self.status_banner.set_error("Format ekspor harus SVG atau PNG.")
            return

        render_result = self._render_result
        if render_result is None:
            return

        generation = self._generation
        self._running = True
        self.status_banner.set_loading(f"Mengekspor gambar ke {destination}…")
        self._set_state("exporting")
        self._refresh_controls()
        errors: list[BaseException] = []

        def job() -> Path | None:
            try:
                return export_render_result(render_result, destination)
            except BaseException as exc:
                errors.append(exc)
                return None

        def on_done(result: object) -> None:
            if generation != self._generation:
                return
            self._running = False
            if errors or not isinstance(result, Path):
                error = errors[0] if errors else RuntimeError("tanpa file hasil")
                self.status_banner.set_error(self._error_message(error))
                self._set_state("ready")
                self._refresh_controls()
                return
            self.status_banner.set_success(f"Gambar Petri net disimpan: {result}")
            self._set_state("ready")
            self._refresh_controls()

        if self._runner is None:
            on_done(job())
            return
        try:
            self._runner(job, on_done)
        except Exception as exc:
            if generation == self._generation:
                self._running = False
                self.status_banner.set_error(self._error_message(exc))
                self._set_state("ready")
                self._refresh_controls()

    def _apply_error(self, error: BaseException) -> None:
        message = self._error_message(error)
        self._svg_bytes = None
        self._render_result = None
        self.progress.setVisible(False)
        self.graphics_view.clear_svg()
        self.content_stack.setCurrentWidget(self.empty_state)
        self.empty_state.title.setText("Visualisasi gagal")
        self.empty_state.message.setText(message)
        self.status_banner.set_error(message)
        self._set_state("error")
        self._refresh_controls()

    @staticmethod
    def _error_message(error: BaseException) -> str:
        if isinstance(error, PetriNetVisualizationError):
            return str(error)
        detail = str(error).strip()
        suffix = f": {detail}" if detail else ""
        return f"Visualisasi Petri net gagal: {type(error).__name__}{suffix}"

    def _set_state(self, state: str) -> None:
        if self.state == state:
            return
        self.state = state
        self.state_changed.emit(state)

    def _refresh_controls(self) -> None:
        ready = self.has_model() and not self._running
        for button in (
            self.zoom_out_button,
            self.zoom_in_button,
            self.fit_button,
            self.reset_zoom_button,
            self.relayout_button,
            self.export_button,
        ):
            button.setEnabled(ready)

    def _show_zoom(self, scale: float) -> None:
        self.zoom_label.setText(f"{scale * 100:.0f}%")
