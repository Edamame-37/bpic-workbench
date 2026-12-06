"""Functional stress coverage for increasingly large deterministic models."""

import pytest

from src.core.petri_net_viz import render_petri_net
from tests.petri_net_layout_fixtures import stress_chain_model


@pytest.mark.parametrize("node_count", [50, 100, 250, 500])
def test_stress_chain_preserves_every_node_and_arc(node_count: int) -> None:
    result = render_petri_net(*stress_chain_model(node_count), force=True)

    assert len(result.spec.nodes) == node_count
    assert len(result.geometry.nodes) == node_count
    assert len(result.geometry.edges) == node_count - 1
    assert result.diagnostics.hard_violation_count == 0
    assert result.diagnostics.edge_crossings == 0
