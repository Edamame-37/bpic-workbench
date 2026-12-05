"""Required structured-pattern tests for hierarchical Petri-net layout."""

import pytest

import src.core.petri_layout.pipeline as pipeline_module
from src.core.petri_layout.config import DEFAULT_CONFIG
from src.core.petri_layout.geometry import LayoutGeometry, Rect
from src.core.petri_layout.pipeline import PetriNetLayoutError
from src.core.petri_layout.validation import LayoutDiagnostics
from src.core.petri_net_viz import render_petri_net
from tests.petri_net_layout_fixtures import (
    and_model,
    combined_order_fulfillment_model,
    dense_alpha_style_model,
    disconnected_component_model,
    loop_model,
    multiple_initial_final_model,
    optional_model,
    parallel_three_branch_model,
    reciprocal_arc_model,
    sequence_model,
    xor_model,
)


@pytest.mark.parametrize(
    "builder",
    [
        sequence_model,
        xor_model,
        and_model,
        loop_model,
        optional_model,
        combined_order_fulfillment_model,
        parallel_three_branch_model,
        reciprocal_arc_model,
        disconnected_component_model,
        multiple_initial_final_model,
    ],
)
def test_required_structured_patterns_have_no_hard_violation_or_crossing(builder) -> None:
    result = render_petri_net(*builder(), force=True)

    assert result.diagnostics.hard_violation_count == 0
    assert result.diagnostics.edge_crossings == 0
    assert result.diagnostics.status == "pass"
    assert result.svg_bytes.startswith(b"<?xml") or b"<svg" in result.svg_bytes[:500]


def test_sequence_flows_left_to_right_on_one_baseline() -> None:
    result = render_petri_net(*sequence_model(), force=True)
    ordered = sorted(result.geometry.nodes.values(), key=lambda node: node.center.x)

    assert all(first.center.x < second.center.x for first, second in zip(ordered, ordered[1:]))
    assert max(node.center.y for node in ordered) - min(node.center.y for node in ordered) < 1.0


def test_loop_feedback_route_is_separate_from_forward_baseline() -> None:
    result = render_petri_net(*loop_model(), force=True)
    feedback = next(
        edge
        for edge in result.geometry.edges.values()
        if "t:t:C->p:p:1" in edge.id
    )
    source_y = result.geometry.nodes[feedback.source_id].center.y
    target_y = result.geometry.nodes[feedback.target_id].center.y

    assert any(abs(point.y - source_y) > 10 for point in feedback.points)
    assert any(abs(point.y - target_y) > 10 for point in feedback.points)


def test_forced_rerun_is_deterministic() -> None:
    model = combined_order_fulfillment_model()
    first = render_petri_net(*model, force=True)
    second = render_petri_net(*model, force=True)

    assert first.profile == second.profile
    assert first.geometry == second.geometry
    assert first.diagnostics == second.diagnostics


def test_profiles_are_bounded_and_include_ultra_wide_fallback() -> None:
    profiles = DEFAULT_CONFIG.profiles

    assert len(profiles) == 6
    assert profiles[0].name == "polyline-balanced"
    assert profiles[-1].name == "polyline-ultra-wide-feedback"
    assert profiles[-1].spacing_scale == 4.0


def test_dense_alpha_style_model_remains_complete_and_renderable() -> None:
    result = render_petri_net(*dense_alpha_style_model(), force=True)

    assert (result.spec.place_count, result.spec.transition_count) == (12, 26)
    assert len(result.spec.arcs) == 55
    assert len(result.geometry.nodes) == 38
    assert len(result.geometry.edges) == 55
    assert result.diagnostics.semantic_mismatches == ()
    assert result.diagnostics.render_blocker_count == 0


def test_pipeline_returns_labelled_preview_for_geometry_only_violation(
    monkeypatch,
) -> None:
    geometry = LayoutGeometry({}, {}, Rect(0, 0, 320, 120))
    diagnostics = LayoutDiagnostics(edge_node_intersections=("edge|node",))
    monkeypatch.setattr(pipeline_module, "build_dot_source", lambda *_args: "digraph {}")
    monkeypatch.setattr(pipeline_module, "layout_json", lambda *_args: {})
    monkeypatch.setattr(
        pipeline_module,
        "parse_graphviz_geometry",
        lambda *_args: geometry,
    )
    monkeypatch.setattr(
        pipeline_module,
        "validate_layout",
        lambda *_args: diagnostics,
    )
    monkeypatch.setattr(
        pipeline_module,
        "run_graphviz",
        lambda *_args: b"<svg xmlns='http://www.w3.org/2000/svg'/>",
    )

    result = pipeline_module.render_petri_net(*sequence_model(), force=True)

    assert result.is_best_effort_preview
    assert result.diagnostics.hard_violation_count == 1
    assert result.diagnostics.is_preview_eligible


def test_pipeline_rejects_preview_with_semantic_mismatch(monkeypatch) -> None:
    geometry = LayoutGeometry({}, {}, Rect(0, 0, 320, 120))
    diagnostics = LayoutDiagnostics(semantic_mismatches=("missing edge",))
    monkeypatch.setattr(pipeline_module, "build_dot_source", lambda *_args: "digraph {}")
    monkeypatch.setattr(pipeline_module, "layout_json", lambda *_args: {})
    monkeypatch.setattr(
        pipeline_module,
        "parse_graphviz_geometry",
        lambda *_args: geometry,
    )
    monkeypatch.setattr(
        pipeline_module,
        "validate_layout",
        lambda *_args: diagnostics,
    )

    with pytest.raises(PetriNetLayoutError, match="aman"):
        pipeline_module.render_petri_net(*sequence_model(), force=True)
