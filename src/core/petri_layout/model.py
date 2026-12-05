"""Stable semantic adapter from PM4Py objects to layout-safe contracts."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import hashlib
import json
from typing import Literal

from pm4py.objects.petri_net.obj import Marking, PetriNet

NodeKind = Literal["place", "transition"]


class PetriNetSemanticError(ValueError):
    """Raised when the source model cannot be represented without semantic loss."""


@dataclass(frozen=True, slots=True)
class NodeSpec:
    id: str
    source_name: str
    kind: NodeKind
    label: str | None
    is_silent: bool = False


@dataclass(frozen=True, slots=True)
class ArcSpec:
    id: str
    source_id: str
    target_id: str
    weight: int = 1


@dataclass(frozen=True, slots=True)
class NetSpec:
    name: str
    nodes: dict[str, NodeSpec]
    arcs: tuple[ArcSpec, ...]
    initial_marking: dict[str, int]
    final_marking: dict[str, int]

    @property
    def place_count(self) -> int:
        return sum(node.kind == "place" for node in self.nodes.values())

    @property
    def transition_count(self) -> int:
        return sum(node.kind == "transition" for node in self.nodes.values())

    def fingerprint(self) -> str:
        payload = {
            "name": self.name,
            "nodes": [
                (node.id, node.kind, node.label, node.is_silent)
                for node in sorted(self.nodes.values(), key=lambda item: item.id)
            ],
            "arcs": [
                (arc.id, arc.source_id, arc.target_id, arc.weight)
                for arc in self.arcs
            ],
            "initial": sorted(self.initial_marking.items()),
            "final": sorted(self.final_marking.items()),
        }
        encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class SemanticSnapshot:
    node_ids: frozenset[str]
    arcs: tuple[tuple[str, str, int], ...]
    initial_marking: tuple[tuple[str, int], ...]
    final_marking: tuple[tuple[str, int], ...]


def semantic_snapshot(spec: NetSpec) -> SemanticSnapshot:
    return SemanticSnapshot(
        node_ids=frozenset(spec.nodes),
        arcs=tuple(sorted((arc.source_id, arc.target_id, arc.weight) for arc in spec.arcs)),
        initial_marking=tuple(sorted(spec.initial_marking.items())),
        final_marking=tuple(sorted(spec.final_marking.items())),
    )


def _stable_object_ids(
    places: list[PetriNet.Place],
    transitions: list[PetriNet.Transition],
) -> dict[object, str]:
    object_ids: dict[object, str] = {}
    for prefix, objects in (("p", places), ("t", transitions)):
        ordered = sorted(
            objects,
            key=lambda item: (
                str(item.name),
                str(getattr(item, "label", "") or ""),
            ),
        )
        totals = Counter(str(item.name) for item in ordered)
        seen: Counter[str] = Counter()
        for item in ordered:
            source_name = str(item.name)
            seen[source_name] += 1
            suffix = f"#{seen[source_name]}" if totals[source_name] > 1 else ""
            object_ids[item] = f"{prefix}:{source_name}{suffix}"
    return object_ids


def _marking_to_ids(
    marking: Marking,
    object_ids: dict[object, str],
    label: str,
) -> dict[str, int]:
    result: dict[str, int] = {}
    for place, raw_count in marking.items():
        if place not in object_ids:
            raise PetriNetSemanticError(f"{label} merujuk place di luar Petri net.")
        count = int(raw_count)
        if count < 0:
            raise PetriNetSemanticError(f"{label} tidak boleh memiliki token negatif.")
        if count:
            result[object_ids[place]] = count
    return result


def adapt_pm4py_model(
    net: PetriNet,
    initial_marking: Marking,
    final_marking: Marking,
) -> NetSpec:
    if not isinstance(net, PetriNet):
        raise PetriNetSemanticError("Model harus berupa PetriNet PM4Py.")
    if not isinstance(initial_marking, Marking):
        raise PetriNetSemanticError("Initial marking harus berupa Marking PM4Py.")
    if not isinstance(final_marking, Marking):
        raise PetriNetSemanticError("Final marking harus berupa Marking PM4Py.")
    if not net.places and not net.transitions:
        raise PetriNetSemanticError("Petri net kosong.")

    places = list(net.places)
    transitions = list(net.transitions)
    object_ids = _stable_object_ids(places, transitions)
    nodes: dict[str, NodeSpec] = {}
    for place in places:
        node_id = object_ids[place]
        nodes[node_id] = NodeSpec(node_id, str(place.name), "place", None, False)
    for transition in transitions:
        node_id = object_ids[transition]
        label = None if transition.label is None else str(transition.label)
        nodes[node_id] = NodeSpec(
            node_id,
            str(transition.name),
            "transition",
            label,
            label is None,
        )

    raw_arcs: list[tuple[str, str, int]] = []
    for arc in net.arcs:
        if arc.source not in object_ids or arc.target not in object_ids:
            raise PetriNetSemanticError("Arc memiliki endpoint di luar Petri net.")
        source_id = object_ids[arc.source]
        target_id = object_ids[arc.target]
        source_kind = nodes[source_id].kind
        target_kind = nodes[target_id].kind
        if source_kind == target_kind:
            raise PetriNetSemanticError(
                f"Arc ordinary Petri net tidak valid: {source_id} -> {target_id}."
            )
        arc_type = str(getattr(arc, "properties", {}).get("arctype", "") or "")
        if arc_type:
            raise PetriNetSemanticError(
                f"Extended arc '{arc_type}' belum didukung oleh visualizer."
            )
        weight = int(arc.weight)
        if weight <= 0:
            raise PetriNetSemanticError("Bobot arc harus positif.")
        raw_arcs.append((source_id, target_id, weight))

    raw_arcs.sort()
    occurrences: Counter[tuple[str, str, int]] = Counter()
    arcs: list[ArcSpec] = []
    for source_id, target_id, weight in raw_arcs:
        key = (source_id, target_id, weight)
        occurrences[key] += 1
        arc_id = f"a:{source_id}->{target_id}:w{weight}:n{occurrences[key]}"
        arcs.append(ArcSpec(arc_id, source_id, target_id, weight))

    spec = NetSpec(
        name=str(net.name),
        nodes=dict(sorted(nodes.items())),
        arcs=tuple(arcs),
        initial_marking=_marking_to_ids(initial_marking, object_ids, "Initial marking"),
        final_marking=_marking_to_ids(final_marking, object_ids, "Final marking"),
    )
    _validate_unique_contract(spec)
    return spec


def _validate_unique_contract(spec: NetSpec) -> None:
    if len(spec.nodes) != len(set(spec.nodes)):
        raise PetriNetSemanticError("ID node layout tidak unik.")
    arc_ids = [arc.id for arc in spec.arcs]
    if len(arc_ids) != len(set(arc_ids)):
        raise PetriNetSemanticError("ID arc layout tidak unik.")
    for arc in spec.arcs:
        if arc.source_id not in spec.nodes or arc.target_id not in spec.nodes:
            raise PetriNetSemanticError(f"Arc {arc.id} memiliki dangling endpoint.")
