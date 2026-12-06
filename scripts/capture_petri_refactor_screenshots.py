"""Capture deterministic after-refactor screenshots for the audit report."""

from __future__ import annotations

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from PySide6.QtWidgets import QApplication
from pm4py.visualization.petri_net import visualizer

from src.gui.panels.petri_net_panel import PetriNetPanel
from tests.petri_net_layout_fixtures import (
    combined_order_fulfillment_model,
    loop_model,
)


def _legacy_svg(model) -> bytes:
    net, initial_marking, final_marking = model
    graph = visualizer.apply(
        net,
        initial_marking,
        final_marking,
        parameters={
            "format": "svg",
            "set_rankdir": "LR",
            "bgcolor": "white",
            "font_size": "11",
        },
    )
    return graph.pipe(format="svg")


def _capture(name: str, model, version: str) -> Path:
    panel = PetriNetPanel()
    panel.resize(1400, 900)
    panel.set_model(*model, model_name=name)
    if version == "before":
        panel.graphics_view.load_svg(_legacy_svg(model))
        panel.status_banner.set_idle("Baseline renderer PM4Py sebelum refactoring.")
        panel.diagnostics_label.setText("Baseline: geometry validator belum tersedia")
    panel.show()
    QApplication.processEvents()
    panel.graphics_view.fit_to_view()
    QApplication.processEvents()

    destination = (
        PROJECT_ROOT
        / "docs"
        / "screenshots"
        / f"petri-refactor-{version}-{name}.png"
    )
    destination.parent.mkdir(parents=True, exist_ok=True)
    pixmap = panel.grab()
    if not pixmap.save(str(destination), "PNG"):
        raise RuntimeError(f"Gagal menyimpan {destination}")
    panel.close()
    return destination


def main() -> None:
    application = QApplication.instance() or QApplication([])
    outputs = [
        _capture("loop", loop_model(), "before"),
        _capture("loop", loop_model(), "after"),
        _capture("combined", combined_order_fulfillment_model(), "before"),
        _capture("combined", combined_order_fulfillment_model(), "after"),
    ]
    print("\n".join(str(path) for path in outputs))


if __name__ == "__main__":
    main()
