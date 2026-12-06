"""Semantic-integrity tests for the Petri-net layout adapter."""

import pytest
from pm4py.objects.petri_net.obj import Marking, PetriNet
from pm4py.objects.petri_net import semantics

from src.core.petri_layout.model import (
    PetriNetSemanticError,
    adapt_pm4py_model,
    semantic_snapshot,
)
from tests.petri_net_layout_fixtures import (
    combined_order_fulfillment_model,
    duplicate_label_model,
    multiple_initial_final_model,
    sequence_model,
    weighted_multi_marking_model,
)


def test_sequence_contract_preserves_topology_and_markings() -> None:
    net, initial, final = sequence_model()
    spec = adapt_pm4py_model(net, initial, final)

    assert spec.place_count == 4
    assert spec.transition_count == 3
    assert len(spec.arcs) == 6
    assert sum(spec.initial_marking.values()) == 1
    assert sum(spec.final_marking.values()) == 1
    assert all(
        spec.nodes[arc.source_id].kind != spec.nodes[arc.target_id].kind
        for arc in spec.arcs
    )


def test_combined_case_matches_required_counts() -> None:
    net, initial, final = combined_order_fulfillment_model()
    spec = adapt_pm4py_model(net, initial, final)

    assert (spec.place_count, spec.transition_count, len(spec.arcs)) == (8, 8, 18)
    assert sum(node.is_silent for node in spec.nodes.values()) == 1


def test_duplicate_labels_keep_distinct_stable_ids() -> None:
    first = adapt_pm4py_model(*duplicate_label_model())
    second = adapt_pm4py_model(*duplicate_label_model())
    reviews = [node for node in first.nodes.values() if node.label == "Review"]

    assert len(reviews) == 2
    assert reviews[0].id != reviews[1].id
    assert semantic_snapshot(first) == semantic_snapshot(second)
    assert first.fingerprint() == second.fingerprint()


def test_weight_and_multi_token_marking_are_preserved() -> None:
    spec = adapt_pm4py_model(*weighted_multi_marking_model())

    assert sorted(arc.weight for arc in spec.arcs) == [2, 3]
    assert list(spec.initial_marking.values()) == [3]
    assert list(spec.final_marking.values()) == [2]


def test_multiple_initial_and_final_places_are_not_simplified() -> None:
    spec = adapt_pm4py_model(*multiple_initial_final_model())

    assert sorted(spec.initial_marking.values()) == [1, 2]
    assert sorted(spec.final_marking.values()) == [1, 2]


def _can_replay_transition_names(model, visible_trace: list[str]) -> bool:
    net, initial_marking, final_marking = model
    ordered_places = sorted(net.places, key=lambda place: str(place.name))

    def marking_key(marking: Marking) -> tuple[int, ...]:
        return tuple(int(marking.get(place, 0)) for place in ordered_places)

    pending: list[tuple[Marking, int, int]] = [(initial_marking, 0, 0)]
    visited: set[tuple[tuple[int, ...], int]] = set()
    step_limit = len(visible_trace) + len(net.transitions) * 2
    while pending:
        marking, trace_index, steps = pending.pop()
        state = (marking_key(marking), trace_index)
        if state in visited or steps > step_limit:
            continue
        visited.add(state)
        if trace_index == len(visible_trace) and marking == final_marking:
            return True
        for transition in semantics.enabled_transitions(net, marking):
            if transition.label is None:
                next_index = trace_index
            elif (
                trace_index < len(visible_trace)
                and str(transition.name) == visible_trace[trace_index]
            ):
                next_index = trace_index + 1
            else:
                continue
            next_marking = semantics.execute(transition, net, marking)
            if next_marking is not None:
                pending.append((next_marking, next_index, steps + 1))
    return False


@pytest.mark.parametrize(
    "trace",
    [
        ["t:A", "t:B", "t:C", "t:D", "t:F"],
        ["t:A", "t:C", "t:B", "t:D", "t:F"],
        ["t:A", "t:B", "t:C", "t:D", "t:E", "t:D", "t:F"],
        ["t:A", "t:C", "t:B", "t:D", "t:G"],
    ],
)
def test_combined_case_accepts_required_visible_traces(trace: list[str]) -> None:
    assert _can_replay_transition_names(combined_order_fulfillment_model(), trace)


@pytest.mark.parametrize(
    "trace",
    [
        ["t:A", "t:B", "t:D", "t:F"],
        ["t:A", "t:B", "t:C", "t:D", "t:E", "t:F"],
        ["t:A", "t:B", "t:C", "t:D", "t:F", "t:G"],
    ],
)
def test_combined_case_rejects_invalid_visible_traces(trace: list[str]) -> None:
    assert not _can_replay_transition_names(combined_order_fulfillment_model(), trace)


def test_invalid_same_kind_arc_is_rejected_by_source_model() -> None:
    first = PetriNet.Place("first")
    second = PetriNet.Place("second")

    with pytest.raises(Exception, match="bipartite"):
        PetriNet.Arc(first, second)


def test_dangling_marking_is_rejected_by_adapter() -> None:
    net, _initial, final = sequence_model()
    foreign_place = PetriNet.Place("foreign")

    with pytest.raises(PetriNetSemanticError, match="di luar"):
        adapt_pm4py_model(net, Marking({foreign_place: 1}), final)


def test_empty_model_is_rejected() -> None:
    with pytest.raises(PetriNetSemanticError, match="kosong"):
        adapt_pm4py_model(PetriNet("empty"), Marking(), Marking())
