"""End-to-end verification of discovery, layout, GUI state, and export on XES."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import time

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

if os.name != "nt":
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from src.core.discovery import ALPHA, INDUCTIVE, discover
from src.core.loader import load_event_log
from src.core.petri_net_viz import export_render_result, render_petri_net
from src.gui.panels.petri_net_panel import PetriNetPanel


def _verify_algorithm(
    store,
    algorithm: str,
    export_directory: Path,
    screenshot_directory: Path | None,
) -> dict[str, object]:
    discovery_started = time.perf_counter()
    discovery = discover(store, algorithm)
    discovery_elapsed = time.perf_counter() - discovery_started

    layout = render_petri_net(
        discovery.net,
        discovery.initial_marking,
        discovery.final_marking,
        force=True,
    )
    expected_node_count = discovery.place_count + discovery.transition_count
    if len(layout.geometry.nodes) != expected_node_count:
        raise RuntimeError(
            f"{algorithm}: node geometry {len(layout.geometry.nodes)} != {expected_node_count}"
        )
    if len(layout.geometry.edges) != discovery.arc_count:
        raise RuntimeError(
            f"{algorithm}: edge geometry {len(layout.geometry.edges)} != {discovery.arc_count}"
        )
    if layout.diagnostics.semantic_mismatches:
        raise RuntimeError(
            f"{algorithm}: semantic mismatch {layout.diagnostics.semantic_mismatches}"
        )
    if not layout.svg_bytes:
        raise RuntimeError(f"{algorithm}: SVG kosong")

    svg_path = export_render_result(layout, export_directory / f"{algorithm}.svg")
    png_path = export_render_result(layout, export_directory / f"{algorithm}.png")
    if not svg_path.read_bytes().lstrip().startswith((b"<?xml", b"<svg")):
        raise RuntimeError(f"{algorithm}: ekspor SVG tidak valid")
    if not png_path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"):
        raise RuntimeError(f"{algorithm}: ekspor PNG tidak valid")

    panel = PetriNetPanel()
    panel.resize(1600, 900)
    panel.show()
    QApplication.processEvents()
    panel.set_store(store)
    panel.set_model(
        discovery.net,
        discovery.initial_marking,
        discovery.final_marking,
        model_name=discovery.model_name,
    )
    QApplication.processEvents()
    if not panel.has_model():
        raise RuntimeError(f"{algorithm}: panel GUI tidak mencapai state ready")
    panel_state = str(panel.status_banner.property("statusState"))
    initial_scale = panel.graphics_view.current_scale
    opened_readably = panel.graphics_view.opened_at_readable_scale
    screenshot_path: Path | None = None
    if screenshot_directory is not None:
        screenshot_directory.mkdir(parents=True, exist_ok=True)
        screenshot_path = screenshot_directory / f"petri-refactor-bpi2017-{algorithm}-after.png"
        if not panel.grab().save(str(screenshot_path), "PNG"):
            raise RuntimeError(f"{algorithm}: gagal menyimpan screenshot {screenshot_path}")

    panel.graphics_view.fit_to_view()
    overview_scale = panel.graphics_view.current_scale
    panel.graphics_view.zoom_in()
    recovered_zoom_scale = panel.graphics_view.current_scale
    if opened_readably and initial_scale < panel.graphics_view.INITIAL_READABLE_SCALE - 0.001:
        raise RuntimeError(f"{algorithm}: initial scale tidak terbaca ({initial_scale:.4f})")
    if (
        overview_scale < panel.graphics_view.MIN_SCALE
        and recovered_zoom_scale < panel.graphics_view.MIN_SCALE - 0.001
    ):
        raise RuntimeError(
            f"{algorithm}: Zoom In gagal memulihkan overview {overview_scale:.4f}"
        )
    panel.close()

    return {
        "algorithm": algorithm,
        "discovery_seconds": round(discovery_elapsed, 3),
        "layout_seconds": round(layout.duration_seconds, 3),
        "places": discovery.place_count,
        "transitions": discovery.transition_count,
        "arcs": discovery.arc_count,
        "profile": layout.profile.name,
        "hard_violations": layout.diagnostics.hard_violation_count,
        "render_blockers": layout.diagnostics.render_blocker_count,
        "crossings": layout.diagnostics.edge_crossings,
        "preview": layout.is_best_effort_preview,
        "panel_state": panel_state,
        "opened_readably": opened_readably,
        "initial_scale": round(initial_scale, 4),
        "overview_scale": round(overview_scale, 4),
        "recovered_zoom_scale": round(recovered_zoom_scale, 4),
        "screenshot": str(screenshot_path) if screenshot_path else None,
        "svg_bytes": svg_path.stat().st_size,
        "png_bytes": png_path.stat().st_size,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("xes_path", type=Path)
    parser.add_argument(
        "--algorithms",
        nargs="+",
        choices=(ALPHA, INDUCTIVE),
        default=[ALPHA, INDUCTIVE],
    )
    parser.add_argument(
        "--require-hard-valid",
        action="store_true",
        help="Fail if any algorithm needs a best-effort preview.",
    )
    parser.add_argument(
        "--screenshot-directory",
        type=Path,
        help="Optional directory for a GUI screenshot per algorithm.",
    )
    arguments = parser.parse_args()

    application = QApplication.instance() or QApplication([])
    load_started = time.perf_counter()
    store = load_event_log(arguments.xes_path)
    load_elapsed = time.perf_counter() - load_started

    with tempfile.TemporaryDirectory(prefix="bpi2017-petri-layout-") as directory:
        results = [
            _verify_algorithm(
                store,
                algorithm,
                Path(directory),
                arguments.screenshot_directory,
            )
            for algorithm in arguments.algorithms
        ]

    if arguments.require_hard_valid and any(
        int(result["hard_violations"]) > 0 for result in results
    ):
        raise SystemExit("Verifikasi gagal: masih ada hard violation.")

    payload = {
        "file": str(arguments.xes_path.resolve()),
        "sha256": store.metadata.get("sha256"),
        "cases": store.metadata.get("case_count"),
        "events": store.metadata.get("event_count"),
        "load_seconds": round(load_elapsed, 3),
        "results": results,
    }
    print(json.dumps(payload, indent=2))
    application.quit()


if __name__ == "__main__":
    main()
