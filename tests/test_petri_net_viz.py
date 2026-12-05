"""Tests for F10 Petri net rendering and image export."""

from pathlib import Path

import pytest
from pm4py.objects.petri_net.obj import Marking, PetriNet
from pm4py.objects.petri_net.utils import petri_utils

import src.core.petri_net_viz as viz_module
from src.core.petri_net_viz import (
    PetriNetVisualizationError,
    ensure_graphviz_available,
    export_petri_net_image,
    render_petri_net_svg,
)


def _simple_model() -> tuple[PetriNet, Marking, Marking]:
    net = PetriNet("simple")
    source = PetriNet.Place("source")
    sink = PetriNet.Place("sink")
    transition = PetriNet.Transition("approve", "Approve Request")
    net.places.update({source, sink})
    net.transitions.add(transition)
    petri_utils.add_arc_from_to(source, transition, net)
    petri_utils.add_arc_from_to(transition, sink, net)
    return net, Marking({source: 1}), Marking({sink: 1})


def test_graphviz_runtime_is_available() -> None:
    executable = ensure_graphviz_available()
    assert executable.is_file()


def test_render_svg_contains_activity_and_marking_symbols() -> None:
    net, initial_marking, final_marking = _simple_model()
    svg = render_petri_net_svg(net, initial_marking, final_marking)
    decoded = svg.decode("utf-8")

    assert svg.startswith(b"<?xml") or b"<svg" in svg[:500]
    assert "Approve Request" in decoded
    assert "doublecircle" in decoded or "ellipse" in decoded


@pytest.mark.parametrize("extension", ["svg", "png"])
def test_export_creates_non_empty_image(tmp_path: Path, extension: str) -> None:
    net, initial_marking, final_marking = _simple_model()
    destination = tmp_path / f"petri model.{extension}"

    exported = export_petri_net_image(
        net,
        initial_marking,
        final_marking,
        destination,
    )

    assert exported == destination
    assert destination.stat().st_size > 0
    if extension == "png":
        assert destination.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")


def test_unsupported_export_extension_is_rejected(tmp_path: Path) -> None:
    net, initial_marking, final_marking = _simple_model()
    with pytest.raises(PetriNetVisualizationError, match="Ekstensi output"):
        export_petri_net_image(
            net,
            initial_marking,
            final_marking,
            tmp_path / "model.pdf",
        )


@pytest.mark.parametrize(
    ("net", "initial_marking", "final_marking", "message"),
    [
        (object(), Marking(), Marking(), "PetriNet"),
        (PetriNet("x"), object(), Marking(), "Initial marking"),
        (PetriNet("x"), Marking(), object(), "Final marking"),
        (PetriNet("x"), Marking(), Marking(), "Petri net kosong"),
    ],
)
def test_invalid_model_is_rejected(
    net: object,
    initial_marking: object,
    final_marking: object,
    message: str,
) -> None:
    with pytest.raises(PetriNetVisualizationError, match=message):
        render_petri_net_svg(net, initial_marking, final_marking)  # type: ignore[arg-type]


def test_missing_graphviz_has_actionable_message(monkeypatch) -> None:
    net, initial_marking, final_marking = _simple_model()
    monkeypatch.setattr(viz_module.shutil, "which", lambda _name: None)
    monkeypatch.setattr(viz_module, "_graphviz_candidates", lambda: ())

    with pytest.raises(PetriNetVisualizationError, match="dot -V"):
        render_petri_net_svg(net, initial_marking, final_marking)


def test_renderer_exception_is_wrapped(monkeypatch) -> None:
    net, initial_marking, final_marking = _simple_model()
    monkeypatch.setattr(viz_module, "ensure_graphviz_available", lambda: Path("dot"))

    def fail(*_args, **_kwargs):
        raise RuntimeError("layout failed")

    monkeypatch.setattr(viz_module.visualizer, "apply", fail)
    with pytest.raises(PetriNetVisualizationError, match="layout failed"):
        render_petri_net_svg(net, initial_marking, final_marking)


def test_failed_write_leaves_no_partial_file(tmp_path: Path, monkeypatch) -> None:
    net, initial_marking, final_marking = _simple_model()
    destination = tmp_path / "model.svg"
    monkeypatch.setattr(
        viz_module,
        "_render_image_bytes",
        lambda *_args, **_kwargs: b"<svg/>",
    )

    def fail_replace(self: Path, target: Path):
        raise OSError("disk full")

    monkeypatch.setattr(Path, "replace", fail_replace)
    with pytest.raises(PetriNetVisualizationError, match="disk full"):
        export_petri_net_image(net, initial_marking, final_marking, destination)

    assert not destination.exists()
    assert list(tmp_path.iterdir()) == []
