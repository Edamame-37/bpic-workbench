"""Synthetic Petri-net fixtures required by the visualization specification."""

from __future__ import annotations

from collections.abc import Iterable

from pm4py.objects.petri_net.obj import Marking, PetriNet
from pm4py.objects.petri_net.utils import petri_utils

PetriModel = tuple[PetriNet, Marking, Marking]


def _build(
    name: str,
    places: Iterable[str],
    transitions: dict[str, str | None],
    arcs: Iterable[tuple[str, str] | tuple[str, str, int]],
    *,
    initial: dict[str, int] | None = None,
    final: dict[str, int] | None = None,
) -> PetriModel:
    net = PetriNet(name)
    place_objects = {key: PetriNet.Place(key) for key in places}
    transition_objects = {
        key: PetriNet.Transition(key, label) for key, label in transitions.items()
    }
    net.places.update(place_objects.values())
    net.transitions.update(transition_objects.values())
    objects = {**place_objects, **transition_objects}
    for arc in arcs:
        source, target, *weight = arc
        petri_utils.add_arc_from_to(
            objects[source],
            objects[target],
            net,
            weight=weight[0] if weight else 1,
        )
    initial_marking = Marking(
        {place_objects[key]: value for key, value in (initial or {}).items()}
    )
    final_marking = Marking(
        {place_objects[key]: value for key, value in (final or {}).items()}
    )
    return net, initial_marking, final_marking


def sequence_model() -> PetriModel:
    return _build(
        "sequence",
        ["p:i", "p:1", "p:2", "p:o"],
        {"t:A": "A", "t:B": "B", "t:C": "C"},
        [
            ("p:i", "t:A"), ("t:A", "p:1"),
            ("p:1", "t:B"), ("t:B", "p:2"),
            ("p:2", "t:C"), ("t:C", "p:o"),
        ],
        initial={"p:i": 1},
        final={"p:o": 1},
    )


def xor_model() -> PetriModel:
    return _build(
        "xor",
        ["p:i", "p:1", "p:2", "p:o"],
        {"t:A": "A", "t:B": "B", "t:C": "C", "t:D": "D"},
        [
            ("p:i", "t:A"), ("t:A", "p:1"),
            ("p:1", "t:B"), ("t:B", "p:2"),
            ("p:1", "t:C"), ("t:C", "p:2"),
            ("p:2", "t:D"), ("t:D", "p:o"),
        ],
        initial={"p:i": 1},
        final={"p:o": 1},
    )


def and_model() -> PetriModel:
    return _build(
        "and",
        ["p:i", "p:1", "p:2", "p:3", "p:4", "p:o"],
        {"t:A": "A", "t:B": "B", "t:C": "C", "t:D": "D"},
        [
            ("p:i", "t:A"),
            ("t:A", "p:1"), ("p:1", "t:B"), ("t:B", "p:3"),
            ("t:A", "p:2"), ("p:2", "t:C"), ("t:C", "p:4"),
            ("p:3", "t:D"), ("p:4", "t:D"), ("t:D", "p:o"),
        ],
        initial={"p:i": 1},
        final={"p:o": 1},
    )


def loop_model() -> PetriModel:
    return _build(
        "loop",
        ["p:i", "p:1", "p:2", "p:o"],
        {"t:A": "A", "t:B": "B", "t:C": "C", "t:D": "D"},
        [
            ("p:i", "t:A"), ("t:A", "p:1"),
            ("p:1", "t:B"), ("t:B", "p:2"),
            ("p:2", "t:D"), ("t:D", "p:o"),
            ("p:2", "t:C"), ("t:C", "p:1"),
        ],
        initial={"p:i": 1},
        final={"p:o": 1},
    )


def optional_model() -> PetriModel:
    return _build(
        "optional",
        ["p:i", "p:1", "p:2", "p:o"],
        {"t:A": "A", "t:B": "B", "t:tau": None, "t:D": "D"},
        [
            ("p:i", "t:A"), ("t:A", "p:1"),
            ("p:1", "t:B"), ("t:B", "p:2"),
            ("p:1", "t:tau"), ("t:tau", "p:2"),
            ("p:2", "t:D"), ("t:D", "p:o"),
        ],
        initial={"p:i": 1},
        final={"p:o": 1},
    )


def combined_order_fulfillment_model() -> PetriModel:
    return _build(
        "order_fulfillment",
        ["p:i", "p:1", "p:2", "p:3", "p:4", "p:5", "p:6", "p:o"],
        {
            "t:A": "Terima pesanan",
            "t:B": "Verifikasi pembayaran",
            "t:C": "Siapkan barang",
            "t:join": None,
            "t:D": "Quality control",
            "t:E": "Perbaikan",
            "t:F": "Pengiriman",
            "t:G": "Pembatalan",
        },
        [
            ("p:i", "t:A"),
            ("t:A", "p:1"), ("p:1", "t:B"), ("t:B", "p:3"), ("p:3", "t:join"),
            ("t:A", "p:2"), ("p:2", "t:C"), ("t:C", "p:4"), ("p:4", "t:join"),
            ("t:join", "p:5"), ("p:5", "t:D"), ("t:D", "p:6"),
            ("p:6", "t:E"), ("t:E", "p:5"),
            ("p:6", "t:F"), ("t:F", "p:o"),
            ("p:6", "t:G"), ("t:G", "p:o"),
        ],
        initial={"p:i": 1},
        final={"p:o": 1},
    )


def duplicate_label_model() -> PetriModel:
    return _build(
        "duplicate_labels",
        ["p:i", "p:1", "p:2", "p:o"],
        {"t:A1": "Review", "t:A2": "Review", "t:B": "Complete"},
        [
            ("p:i", "t:A1"), ("t:A1", "p:1"),
            ("p:i", "t:A2"), ("t:A2", "p:2"),
            ("p:1", "t:B"), ("p:2", "t:B"), ("t:B", "p:o"),
        ],
        initial={"p:i": 1},
        final={"p:o": 1},
    )


def weighted_multi_marking_model() -> PetriModel:
    return _build(
        "weighted",
        ["p:i", "p:o"],
        {"t:A": "Batch process"},
        [("p:i", "t:A", 3), ("t:A", "p:o", 2)],
        initial={"p:i": 3},
        final={"p:o": 2},
    )


def long_label_unicode_model() -> PetriModel:
    return _build(
        "long_unicode",
        ["p:i", "p:1", "p:o"],
        {
            "t:A": "Verifikasi pembayaran pelanggan internasional",
            "t:B": "超長文字列TanpaSpasiYangHarusDipecahDenganAman",
        },
        [("p:i", "t:A"), ("t:A", "p:1"), ("p:1", "t:B"), ("t:B", "p:o")],
        initial={"p:i": 1},
        final={"p:o": 1},
    )


def parallel_three_branch_model() -> PetriModel:
    return _build(
        "parallel_three_branch",
        ["p:i", "p:1", "p:2", "p:3", "p:4", "p:5", "p:6", "p:7", "p:o"],
        {
            "t:split": "Split",
            "t:A": "Short branch",
            "t:B1": "Medium branch 1",
            "t:B2": "Medium branch 2",
            "t:C1": "Long branch 1",
            "t:C2": "Long branch 2",
            "t:C3": "Long branch 3",
            "t:join": "Join",
        },
        [
            ("p:i", "t:split"),
            ("t:split", "p:1"), ("p:1", "t:A"), ("t:A", "p:7"),
            ("t:split", "p:2"), ("p:2", "t:B1"), ("t:B1", "p:3"),
            ("p:3", "t:B2"), ("t:B2", "p:7"),
            ("t:split", "p:4"), ("p:4", "t:C1"), ("t:C1", "p:5"),
            ("p:5", "t:C2"), ("t:C2", "p:6"), ("p:6", "t:C3"),
            ("t:C3", "p:7"), ("p:7", "t:join"), ("t:join", "p:o"),
        ],
        initial={"p:i": 1},
        final={"p:o": 1},
    )


def reciprocal_arc_model() -> PetriModel:
    return _build(
        "reciprocal",
        ["p:i", "p:o"],
        {"t:A": "Retry", "t:B": "Finish"},
        [
            ("p:i", "t:A"), ("t:A", "p:i"),
            ("p:i", "t:B"), ("t:B", "p:o"),
        ],
        initial={"p:i": 1},
        final={"p:o": 1},
    )


def multiple_initial_final_model() -> PetriModel:
    return _build(
        "multiple_initial_final",
        ["p:i1", "p:i2", "p:o1", "p:o2"],
        {"t:A": "Branch A", "t:B": "Branch B"},
        [
            ("p:i1", "t:A"), ("t:A", "p:o1"),
            ("p:i2", "t:B"), ("t:B", "p:o2"),
        ],
        initial={"p:i1": 1, "p:i2": 2},
        final={"p:o1": 1, "p:o2": 2},
    )


def disconnected_component_model() -> PetriModel:
    return _build(
        "disconnected",
        ["p:i", "p:o", "p:isolated"],
        {"t:A": "Connected activity", "t:isolated": "Detached activity"},
        [("p:i", "t:A"), ("t:A", "p:o")],
        initial={"p:i": 1},
        final={"p:o": 1},
    )


def dense_alpha_style_model() -> PetriModel:
    """Cyclic 12/26/55 topology mirroring the density of BPI Alpha output."""

    places = [f"p:{index}" for index in range(12)]
    transitions = {
        f"t:{index}": f"Dense activity {index} with descriptive label"
        for index in range(26)
    }
    arcs: list[tuple[str, str]] = []
    for index in range(12):
        arcs.extend(
            [
                (f"p:{index}", f"t:{index}"),
                (f"t:{index}", f"p:{(index + 1) % 12}"),
            ]
        )
    for index in range(12, 26):
        source = (index * 5) % 12
        target = (index * 7 + 3) % 12
        arcs.extend(
            [
                (f"p:{source}", f"t:{index}"),
                (f"t:{index}", f"p:{target}"),
            ]
        )
    arcs.extend(
        [
            ("p:1", "t:12"),
            ("t:15", "p:10"),
            ("p:8", "t:20"),
        ]
    )
    return _build(
        "dense_alpha_style",
        places,
        transitions,
        arcs,
        initial={"p:0": 1},
        final={"p:11": 1},
    )


def k33_model() -> PetriModel:
    places = ["p:1", "p:2", "p:3"]
    transitions = {f"t:{name}": name for name in ("A", "B", "C")}
    arcs = [(place, transition) for place in places for transition in transitions]
    return _build("k33", places, transitions, arcs)


def stress_chain_model(node_count: int) -> PetriModel:
    if node_count < 2:
        raise ValueError("node_count minimal 2")
    places = [f"p:{index}" for index in range((node_count + 1) // 2)]
    transition_count = node_count // 2
    transitions = {
        f"t:{index}": f"Activity {index}" for index in range(transition_count)
    }
    ordered_nodes: list[str] = []
    for index in range(node_count):
        ordered_nodes.append(f"p:{index // 2}" if index % 2 == 0 else f"t:{index // 2}")
    arcs = list(zip(ordered_nodes, ordered_nodes[1:]))
    final_place = next(node for node in reversed(ordered_nodes) if node.startswith("p:"))
    return _build(
        f"stress_{node_count}",
        places,
        transitions,
        arcs,
        initial={"p:0": 1},
        final={final_place: 1},
    )
