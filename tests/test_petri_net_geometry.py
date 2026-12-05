"""Geometry diagnostics for labels, weights, non-planar graphs, and bounds."""

from src.core.petri_net_viz import render_petri_net
from src.core.petri_layout.validation import LayoutDiagnostics
from tests.petri_net_layout_fixtures import (
    duplicate_label_model,
    k33_model,
    long_label_unicode_model,
    weighted_multi_marking_model,
    sequence_model,
)


def test_long_and_unicode_labels_are_sized_without_hard_violation() -> None:
    result = render_petri_net(*long_label_unicode_model(), force=True)
    transition_widths = [
        node.rect.width
        for node in result.geometry.nodes.values()
        if node.kind == "transition"
    ]

    assert result.diagnostics.hard_violation_count == 0
    assert max(transition_widths) > 112
    assert "超長文字列" in result.svg_bytes.decode("utf-8")


def test_duplicate_labels_do_not_merge_nodes_or_edges() -> None:
    result = render_petri_net(*duplicate_label_model(), force=True)

    assert result.spec.transition_count == 3
    assert len(result.geometry.nodes) == len(result.spec.nodes)
    assert len(result.geometry.edges) == len(result.spec.arcs)
    assert result.diagnostics.semantic_mismatches == ()


def test_weighted_arcs_and_multi_marking_are_visible() -> None:
    result = render_petri_net(*weighted_multi_marking_model(), force=True)
    svg = result.svg_bytes.decode("utf-8")

    assert result.diagnostics.hard_violation_count == 0
    assert ">2<" in svg and ">3<" in svg
    assert "●" in svg


def test_k33_reports_crossings_without_semantic_or_geometry_loss() -> None:
    result = render_petri_net(*k33_model(), force=True)

    assert result.diagnostics.hard_violation_count == 0
    assert result.diagnostics.edge_crossings > 0
    assert result.diagnostics.status == "pass_with_crossings"
    assert len(result.geometry.edges) == 9


def test_every_rendered_item_fits_graphviz_bounds() -> None:
    result = render_petri_net(*long_label_unicode_model(), force=True)

    assert result.diagnostics.clipped_items == ()
    assert result.geometry.bounds.width > 0
    assert result.geometry.bounds.height > 0


def test_normal_and_final_places_share_the_configured_outer_diameter() -> None:
    result = render_petri_net(*sequence_model(), force=True)
    diameters = [
        node.rect.width
        for node in result.geometry.nodes.values()
        if node.kind == "place"
    ]

    assert max(diameters) - min(diameters) < 0.1
    assert all(abs(diameter - 34.0) < 0.1 for diameter in diameters)


def test_diagnostics_distinguish_preview_from_render_blockers() -> None:
    clearance_only = LayoutDiagnostics(edge_node_intersections=("edge|node",))
    semantic_failure = LayoutDiagnostics(semantic_mismatches=("missing edge",))

    assert clearance_only.is_preview_eligible
    assert clearance_only.render_blocker_count == 0
    assert clearance_only.violation_summary() == "edge-node=1"
    assert not semantic_failure.is_preview_eligible
    assert semantic_failure.render_blocker_count == 1
