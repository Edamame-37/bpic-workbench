"""GUI tests for the F10 interactive Petri net panel."""

from dataclasses import replace
from pathlib import Path

from PySide6.QtWidgets import QApplication, QGraphicsView

import src.gui.panels.petri_net_panel as panel_module
from src.core.petri_layout.config import LayoutProfile
from src.core.petri_layout.geometry import LayoutGeometry, Rect
from src.core.petri_layout.model import adapt_pm4py_model
from src.core.petri_layout.pipeline import PetriNetRenderResult
from src.core.petri_layout.validation import LayoutDiagnostics
from src.gui.panels.discovery_panel import DiscoveryPanel
from src.gui.panels.petri_net_panel import PetriNetGraphicsView, PetriNetPanel
from tests.test_discovery import sample_store
from tests.test_petri_net_viz import _simple_model


_app = QApplication.instance() or QApplication([])

VALID_SVG = b"""<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="320" height="120" viewBox="0 0 320 120">
  <circle cx="40" cy="60" r="20" fill="white" stroke="black"/>
  <rect x="130" y="35" width="80" height="50" fill="white" stroke="black"/>
  <circle cx="280" cy="60" r="20" fill="white" stroke="black"/>
</svg>"""

WIDE_SVG = b"""<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="24000" height="6500"
     viewBox="0 0 24000 6500">
  <rect x="20" y="20" width="23960" height="6460" fill="white" stroke="black"/>
  <circle cx="12000" cy="3250" r="120" fill="white" stroke="black"/>
</svg>"""


def _fake_render_result() -> PetriNetRenderResult:
    net, initial_marking, final_marking = _simple_model()
    return PetriNetRenderResult(
        spec=adapt_pm4py_model(net, initial_marking, final_marking),
        geometry=LayoutGeometry({}, {}, Rect(0, 0, 320, 120)),
        diagnostics=LayoutDiagnostics(),
        profile=LayoutProfile("test-profile"),
        dot_source="digraph test {}",
        svg_bytes=VALID_SVG,
        duration_seconds=0.0,
    )


def _ready_panel(monkeypatch) -> PetriNetPanel:
    result = _fake_render_result()
    monkeypatch.setattr(panel_module, "render_petri_net", lambda *_args, **_kwargs: result)
    panel = PetriNetPanel()
    panel.set_store(sample_store())
    panel.set_model(*_simple_model(), model_name="Test Model")
    return panel


def test_initial_state_is_empty_and_controls_are_disabled() -> None:
    panel = PetriNetPanel()

    assert panel.state == "empty"
    assert not panel.has_model()
    assert not panel.export_button.isEnabled()
    assert panel.content_stack.currentWidget() is panel.empty_state


def test_valid_model_loads_svg_and_enables_controls(monkeypatch) -> None:
    panel = _ready_panel(monkeypatch)

    assert panel.state == "ready"
    assert panel.has_model()
    assert panel.graphics_view.has_svg
    assert panel.content_stack.currentWidget() is panel.graphics_view
    assert panel.export_button.isEnabled()
    assert "Test Model" in panel.model_label.text()


def test_best_effort_preview_loads_svg_with_warning(monkeypatch) -> None:
    preview = replace(
        _fake_render_result(),
        diagnostics=LayoutDiagnostics(edge_node_intersections=("edge|node",)),
        is_best_effort_preview=True,
    )
    monkeypatch.setattr(
        panel_module,
        "render_petri_net",
        lambda *_args, **_kwargs: preview,
    )
    panel = PetriNetPanel()
    panel.set_store(sample_store())
    panel.set_model(*_simple_model(), model_name="Dense Model")

    assert panel.has_model()
    assert panel.graphics_view.has_svg
    assert panel.status_banner.property("statusState") == "warning"
    assert "best-effort preview" in panel.status_banner.text()
    assert panel.export_button.isEnabled()


def test_zoom_fit_reset_and_pan_controls(monkeypatch) -> None:
    panel = _ready_panel(monkeypatch)
    panel.graphics_view.reset_zoom()
    assert panel.graphics_view.current_scale == 1.0

    panel.zoom_in_button.click()
    assert panel.graphics_view.current_scale > 1.0
    panel.zoom_out_button.click()
    assert abs(panel.graphics_view.current_scale - 1.0) < 0.001

    panel.fit_button.click()
    assert panel.graphics_view.current_scale > 0
    panel.reset_zoom_button.click()
    assert panel.graphics_view.current_scale == 1.0
    assert panel.graphics_view.dragMode() == QGraphicsView.DragMode.ScrollHandDrag


def test_large_svg_opens_readably_and_zoom_recovers_from_full_overview() -> None:
    view = PetriNetGraphicsView()
    view.resize(1200, 650)
    view.show()
    QApplication.processEvents()

    view.load_svg(WIDE_SVG)

    assert view.opened_at_readable_scale
    assert abs(view.current_scale - view.INITIAL_READABLE_SCALE) < 0.001
    assert view.overview_scale < view.MIN_SCALE

    view.fit_to_view()
    assert view.current_scale < view.MIN_SCALE

    view.zoom_in()
    assert abs(view.current_scale - view.MIN_SCALE) < 0.001
    view.zoom_in()
    assert view.current_scale > view.MIN_SCALE
    view.close()


def test_resize_keeps_the_same_layout_and_model(monkeypatch) -> None:
    result = _fake_render_result()
    render_calls: list[bool] = []

    def fake_render(*_args, force=False, **_kwargs):
        render_calls.append(force)
        return result

    monkeypatch.setattr(panel_module, "render_petri_net", fake_render)
    panel = PetriNetPanel()
    panel.set_store(sample_store())
    panel.set_model(*_simple_model(), model_name="Resizable")
    original_result = panel._render_result

    panel.resize(1280, 720)
    QApplication.processEvents()

    assert render_calls == [False]
    assert panel._render_result is original_result
    assert panel.has_model()


def test_relayout_recomputes_without_clearing_discovery_result(monkeypatch) -> None:
    result = _fake_render_result()
    render_calls: list[bool] = []

    def fake_render(*_args, force=False, **_kwargs):
        render_calls.append(force)
        return result

    monkeypatch.setattr(panel_module, "render_petri_net", fake_render)
    panel = PetriNetPanel()
    panel.set_store(sample_store())
    panel.set_model(*_simple_model(), model_name="Relayout")
    source_net = panel._net

    panel.relayout_button.click()

    assert render_calls == [False, True]
    assert panel._net is source_net
    assert panel.state == "ready"
    assert panel.has_model()


def test_clear_and_error_remove_stale_visualization(monkeypatch) -> None:
    panel = _ready_panel(monkeypatch)
    panel.clear()

    assert panel.state == "empty"
    assert not panel.graphics_view.has_svg
    assert not panel.export_button.isEnabled()

    panel.set_model(*_simple_model(), model_name="Second")
    assert panel.has_model()
    panel.show_error("Discovery gagal")
    assert panel.state == "error"
    assert not panel.has_model()
    assert "Discovery gagal" in panel.status_banner.text()


def test_second_model_replaces_first_model(monkeypatch) -> None:
    panel = _ready_panel(monkeypatch)
    panel.set_model(*_simple_model(), model_name="Second Model")

    assert panel.has_model()
    assert panel.model_label.text() == "Model aktif: Second Model"


def test_stale_render_callback_is_ignored(monkeypatch) -> None:
    pending = []
    result = _fake_render_result()
    monkeypatch.setattr(panel_module, "render_petri_net", lambda *_args, **_kwargs: result)
    panel = PetriNetPanel(runner=lambda job, done: pending.append((job, done)))
    panel.set_store(sample_store())
    panel.set_model(*_simple_model(), model_name="Old Model")
    job, done = pending.pop()

    panel.clear()
    done(job())

    assert panel.state == "empty"
    assert not panel.graphics_view.has_svg


def test_render_failure_disables_controls(monkeypatch) -> None:
    def fail(*_args, **_kwargs):
        raise RuntimeError("invalid SVG")

    monkeypatch.setattr(panel_module, "render_petri_net", fail)
    panel = PetriNetPanel()
    panel.set_store(sample_store())
    panel.set_model(*_simple_model(), model_name="Broken")

    assert panel.state == "error"
    assert not panel.has_model()
    assert not panel.export_button.isEnabled()
    assert "invalid SVG" in panel.status_banner.text()


def test_export_svg_and_automatic_png_extension(tmp_path: Path, monkeypatch) -> None:
    panel = _ready_panel(monkeypatch)
    exported: list[Path] = []

    def fake_export(_result, destination):
        path = Path(destination)
        path.write_bytes(b"image")
        exported.append(path)
        return path

    monkeypatch.setattr(panel_module, "export_render_result", fake_export)
    monkeypatch.setattr(
        panel_module.QFileDialog,
        "getSaveFileName",
        lambda *_args: (str(tmp_path / "model output"), "PNG (*.png)"),
    )

    panel.export_image()

    assert exported == [tmp_path / "model output.png"]
    assert panel.state == "ready"
    assert "disimpan" in panel.status_banner.text()


def test_cancel_export_keeps_ready_state(monkeypatch) -> None:
    panel = _ready_panel(monkeypatch)
    monkeypatch.setattr(
        panel_module.QFileDialog,
        "getSaveFileName",
        lambda *_args: ("", ""),
    )

    panel.export_image()

    assert panel.state == "ready"
    assert panel.has_model()


def test_discovery_signals_feed_and_clear_visualization(monkeypatch) -> None:
    result = _fake_render_result()
    monkeypatch.setattr(panel_module, "render_petri_net", lambda *_args, **_kwargs: result)
    discovery = DiscoveryPanel()
    visualization = PetriNetPanel()
    store = sample_store()
    discovery.set_store(store)
    visualization.set_store(store)
    discovery.model_discovered.connect(
        lambda result: visualization.set_model(
            result.net,
            result.initial_marking,
            result.final_marking,
            model_name=result.model_name,
        )
    )
    discovery.model_cleared.connect(visualization.clear)

    discovery.run()
    assert visualization.has_model()
    discovery.reset()
    assert visualization.state == "empty"
