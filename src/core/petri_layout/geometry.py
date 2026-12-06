"""Graphviz JSON geometry adapter using one coordinate conversion boundary."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any

from src.core.petri_layout.config import LayoutConfig
from src.core.petri_layout.model import NetSpec

POINT_TO_LOGICAL_PX = 96.0 / 72.0


@dataclass(frozen=True, slots=True)
class Point:
    x: float
    y: float


@dataclass(frozen=True, slots=True)
class Rect:
    x: float
    y: float
    width: float
    height: float

    @property
    def left(self) -> float:
        return self.x

    @property
    def right(self) -> float:
        return self.x + self.width

    @property
    def top(self) -> float:
        return self.y

    @property
    def bottom(self) -> float:
        return self.y + self.height

    def expanded(self, amount: float) -> "Rect":
        return Rect(
            self.x - amount,
            self.y - amount,
            self.width + 2 * amount,
            self.height + 2 * amount,
        )

    def intersects(self, other: "Rect", epsilon: float = 0.0) -> bool:
        return not (
            self.right <= other.left + epsilon
            or other.right <= self.left + epsilon
            or self.bottom <= other.top + epsilon
            or other.bottom <= self.top + epsilon
        )

    def contains(self, point: Point, epsilon: float = 0.0) -> bool:
        return (
            self.left - epsilon <= point.x <= self.right + epsilon
            and self.top - epsilon <= point.y <= self.bottom + epsilon
        )


@dataclass(frozen=True, slots=True)
class NodeGeometry:
    id: str
    kind: str
    center: Point
    rect: Rect
    label_rect: Rect | None


@dataclass(frozen=True, slots=True)
class EdgeGeometry:
    id: str
    source_id: str
    target_id: str
    points: tuple[Point, ...]
    label_rect: Rect | None
    arrowhead: tuple[Point, ...]


@dataclass(frozen=True, slots=True)
class LayoutGeometry:
    nodes: dict[str, NodeGeometry]
    edges: dict[str, EdgeGeometry]
    bounds: Rect


def _parse_pair(raw: str) -> tuple[float, float]:
    x_value, y_value = raw.split(",", 1)
    return float(x_value), float(y_value)


def _convert_point(x: float, y: float, graph_height: float) -> Point:
    return Point(x * POINT_TO_LOGICAL_PX, (graph_height - y) * POINT_TO_LOGICAL_PX)


def _flatten_cubic(points: list[Point], steps: int = 12) -> list[Point]:
    if len(points) < 4 or (len(points) - 1) % 3:
        return points
    flattened = [points[0]]
    for index in range(0, len(points) - 1, 3):
        p0, p1, p2, p3 = points[index : index + 4]
        for step in range(1, steps + 1):
            t = step / steps
            inverse = 1.0 - t
            flattened.append(
                Point(
                    inverse**3 * p0.x
                    + 3 * inverse**2 * t * p1.x
                    + 3 * inverse * t**2 * p2.x
                    + t**3 * p3.x,
                    inverse**3 * p0.y
                    + 3 * inverse**2 * t * p1.y
                    + 3 * inverse * t**2 * p2.y
                    + t**3 * p3.y,
                )
            )
    return flattened


def _edge_points(raw_position: str, graph_height: float) -> tuple[Point, ...]:
    result: list[Point] = []
    for raw_spline in raw_position.split(";"):
        tokens = raw_spline.strip().split()
        control_points: list[Point] = []
        start_marker: Point | None = None
        end_marker: Point | None = None
        for token in tokens:
            if token.startswith("e,"):
                x_value, y_value = _parse_pair(token[2:])
                end_marker = _convert_point(x_value, y_value, graph_height)
                continue
            if token.startswith("s,"):
                x_value, y_value = _parse_pair(token[2:])
                start_marker = _convert_point(x_value, y_value, graph_height)
                continue
            x_value, y_value = _parse_pair(token)
            control_points.append(_convert_point(x_value, y_value, graph_height))
        flattened = _flatten_cubic(control_points)
        if start_marker is not None:
            flattened.insert(0, start_marker)
        if end_marker is not None:
            flattened.append(end_marker)
        if result and flattened and result[-1] == flattened[0]:
            result.extend(flattened[1:])
        else:
            result.extend(flattened)
    return tuple(result)


def _arrowhead(draw_operations: list[dict[str, Any]], graph_height: float) -> tuple[Point, ...]:
    for operation in draw_operations:
        if operation.get("op") not in {"P", "p"}:
            continue
        return tuple(
            _convert_point(float(x), float(y), graph_height)
            for x, y in operation.get("points", [])
        )
    return ()


def _edge_label_rect(
    edge_data: dict[str, Any],
    graph_height: float,
    config: LayoutConfig,
) -> Rect | None:
    position = edge_data.get("lp")
    label = str(edge_data.get("label", "") or "")
    if not position or not label:
        return None
    x_value, y_value = _parse_pair(position)
    center = _convert_point(x_value, y_value, graph_height)
    width = max(config.small_font_px, len(label) * config.small_font_px * 0.65)
    height = config.small_font_px * 1.35
    return Rect(center.x - width / 2, center.y - height / 2, width, height)


def parse_graphviz_geometry(
    spec: NetSpec,
    document: dict[str, Any],
    config: LayoutConfig,
) -> LayoutGeometry:
    raw_bounds = [float(value) for value in str(document["bb"]).split(",")]
    graph_width = raw_bounds[2] - raw_bounds[0]
    graph_height = raw_bounds[3] - raw_bounds[1]
    bounds = Rect(0.0, 0.0, graph_width * POINT_TO_LOGICAL_PX, graph_height * POINT_TO_LOGICAL_PX)

    nodes: dict[str, NodeGeometry] = {}
    gvid_to_node: dict[int, str] = {}
    for item in document.get("objects", []):
        raw_id = str(item.get("id", ""))
        node_id = raw_id[len("node_") :] if raw_id.startswith("node_") else str(item.get("name", ""))
        if node_id not in spec.nodes:
            continue
        x_value, y_value = _parse_pair(str(item["pos"]))
        center = _convert_point(x_value, y_value, graph_height)
        width = float(item["width"]) * 96.0
        height = float(item["height"]) * 96.0
        rect = Rect(center.x - width / 2, center.y - height / 2, width, height)
        node = spec.nodes[node_id]
        label_rect = rect if node.kind == "transition" and not node.is_silent else None
        nodes[node_id] = NodeGeometry(node_id, node.kind, center, rect, label_rect)
        gvid_to_node[int(item["_gvid"])] = node_id

    available_arcs: dict[tuple[str, str], list[str]] = {}
    for arc in spec.arcs:
        available_arcs.setdefault((arc.source_id, arc.target_id), []).append(arc.id)
    for arc_ids in available_arcs.values():
        arc_ids.sort()

    edges: dict[str, EdgeGeometry] = {}
    for item in document.get("edges", []):
        source_id = gvid_to_node.get(int(item["tail"]))
        target_id = gvid_to_node.get(int(item["head"]))
        if source_id is None or target_id is None:
            continue
        candidates = available_arcs.get((source_id, target_id), [])
        if not candidates:
            continue
        raw_id = str(item.get("id", ""))
        expected_prefix = "edge_"
        arc_id = raw_id[len(expected_prefix) :] if raw_id.startswith(expected_prefix) else candidates[0]
        if arc_id not in candidates:
            arc_id = candidates[0]
        candidates.remove(arc_id)
        edges[arc_id] = EdgeGeometry(
            id=arc_id,
            source_id=source_id,
            target_id=target_id,
            points=_edge_points(str(item.get("pos", "")), graph_height),
            label_rect=_edge_label_rect(item, graph_height, config),
            arrowhead=_arrowhead(item.get("_hdraw_", []), graph_height),
        )
    return LayoutGeometry(nodes, edges, bounds)


def distance(first: Point, second: Point) -> float:
    return math.hypot(first.x - second.x, first.y - second.y)
