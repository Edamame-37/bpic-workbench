"""Semantic and geometric quality checks independent of the GUI renderer."""

from __future__ import annotations

from dataclasses import dataclass
import math

from src.core.petri_layout.config import LayoutConfig
from src.core.petri_layout.geometry import EdgeGeometry, LayoutGeometry, NodeGeometry, Point, Rect
from src.core.petri_layout.model import NetSpec


@dataclass(frozen=True, slots=True)
class LayoutDiagnostics:
    semantic_mismatches: tuple[str, ...] = ()
    node_overlaps: tuple[str, ...] = ()
    label_overlaps: tuple[str, ...] = ()
    edge_node_intersections: tuple[str, ...] = ()
    edge_label_intersections: tuple[str, ...] = ()
    attachment_violations: tuple[str, ...] = ()
    ambiguous_shared_segments: tuple[str, ...] = ()
    clipped_items: tuple[str, ...] = ()
    edge_crossings: int = 0
    bend_count: int = 0
    total_edge_length: float = 0.0
    scene_area: float = 0.0

    @property
    def hard_violation_count(self) -> int:
        return sum(
            len(items)
            for items in (
                self.semantic_mismatches,
                self.node_overlaps,
                self.label_overlaps,
                self.edge_node_intersections,
                self.edge_label_intersections,
                self.attachment_violations,
                self.ambiguous_shared_segments,
                self.clipped_items,
            )
        )

    @property
    def render_blocker_count(self) -> int:
        """Violations that make even a labelled best-effort preview unsafe."""

        return sum(
            len(items)
            for items in (
                self.semantic_mismatches,
                self.attachment_violations,
                self.clipped_items,
            )
        )

    @property
    def is_preview_eligible(self) -> bool:
        return self.render_blocker_count == 0

    @property
    def status(self) -> str:
        if self.hard_violation_count:
            return "fail"
        return "pass" if self.edge_crossings == 0 else "pass_with_crossings"

    def summary(self) -> str:
        return (
            f"{self.status}: hard={self.hard_violation_count}, "
            f"crossings={self.edge_crossings}, bends={self.bend_count}"
        )

    def violation_summary(self) -> str:
        categories = (
            ("semantic", self.semantic_mismatches),
            ("node-overlap", self.node_overlaps),
            ("label-overlap", self.label_overlaps),
            ("edge-node", self.edge_node_intersections),
            ("edge-label", self.edge_label_intersections),
            ("attachment", self.attachment_violations),
            ("shared-segment", self.ambiguous_shared_segments),
            ("clipped", self.clipped_items),
        )
        populated = [f"{name}={len(items)}" for name, items in categories if items]
        return ", ".join(populated) if populated else "tidak ada hard violation"


def _segments(edge: EdgeGeometry):
    return zip(edge.points, edge.points[1:])


def _points_bounds(points: tuple[Point, ...]) -> Rect:
    if not points:
        return Rect(0.0, 0.0, 0.0, 0.0)
    minimum_x = min(point.x for point in points)
    maximum_x = max(point.x for point in points)
    minimum_y = min(point.y for point in points)
    maximum_y = max(point.y for point in points)
    return Rect(minimum_x, minimum_y, maximum_x - minimum_x, maximum_y - minimum_y)


def _bounds_overlap(first: Rect, second: Rect, margin: float = 0.0) -> bool:
    return not (
        first.right + margin < second.left
        or second.right + margin < first.left
        or first.bottom + margin < second.top
        or second.bottom + margin < first.top
    )


def _distance_point_segment(point: Point, start: Point, end: Point) -> float:
    dx = end.x - start.x
    dy = end.y - start.y
    if dx == 0 and dy == 0:
        return math.hypot(point.x - start.x, point.y - start.y)
    t = ((point.x - start.x) * dx + (point.y - start.y) * dy) / (dx * dx + dy * dy)
    t = max(0.0, min(1.0, t))
    projected = Point(start.x + t * dx, start.y + t * dy)
    return math.hypot(point.x - projected.x, point.y - projected.y)


def _simplify_points(points: tuple[Point, ...], tolerance: float = 1.5) -> tuple[Point, ...]:
    if len(points) <= 2:
        return points
    start, end = points[0], points[-1]
    distances = [
        _distance_point_segment(point, start, end) for point in points[1:-1]
    ]
    maximum = max(distances, default=0.0)
    if maximum <= tolerance:
        return (start, end)
    pivot = distances.index(maximum) + 1
    left = _simplify_points(points[: pivot + 1], tolerance)
    right = _simplify_points(points[pivot:], tolerance)
    return (*left[:-1], *right)


def _orientation(first: Point, second: Point, third: Point) -> float:
    return (second.x - first.x) * (third.y - first.y) - (second.y - first.y) * (third.x - first.x)


def _proper_intersection(a: Point, b: Point, c: Point, d: Point, epsilon: float) -> bool:
    first = _orientation(a, b, c)
    second = _orientation(a, b, d)
    third = _orientation(c, d, a)
    fourth = _orientation(c, d, b)
    return (
        first * second < -(epsilon**2)
        and third * fourth < -(epsilon**2)
    )


def _segment_intersects_rect(start: Point, end: Point, rect: Rect) -> bool:
    if rect.contains(start) or rect.contains(end):
        return True
    corners = (
        Point(rect.left, rect.top), Point(rect.right, rect.top),
        Point(rect.right, rect.bottom), Point(rect.left, rect.bottom),
    )
    sides = zip(corners, corners[1:] + corners[:1])
    return any(_proper_intersection(start, end, a, b, 0.01) for a, b in sides)


def _edge_hits_node(edge: EdgeGeometry, node: NodeGeometry, clearance: float) -> bool:
    if node.kind == "place":
        radius = max(node.rect.width, node.rect.height) / 2 + clearance
        return any(
            _distance_point_segment(node.center, start, end) < radius
            for start, end in _segments(edge)
        )
    obstacle = node.rect.expanded(clearance)
    return any(_segment_intersects_rect(start, end, obstacle) for start, end in _segments(edge))


def _attachment_valid(edge: EdgeGeometry, node: NodeGeometry, source: bool) -> bool:
    if not edge.points:
        return False
    point = edge.points[0] if source else edge.points[-1]
    if node.kind == "place":
        radius = max(node.rect.width, node.rect.height) / 2
        actual = math.hypot(point.x - node.center.x, point.y - node.center.y)
        return abs(actual - radius) <= 10.0
    expanded = node.rect.expanded(5.0)
    inner = Rect(
        node.rect.x + 4.0,
        node.rect.y + 4.0,
        max(0.0, node.rect.width - 8.0),
        max(0.0, node.rect.height - 8.0),
    )
    return expanded.contains(point) and not inner.contains(point)


def _inside_bounds(rect: Rect, bounds: Rect, epsilon: float) -> bool:
    return (
        rect.left >= bounds.left - epsilon
        and rect.top >= bounds.top - epsilon
        and rect.right <= bounds.right + epsilon
        and rect.bottom <= bounds.bottom + epsilon
    )


def validate_layout(
    spec: NetSpec,
    geometry: LayoutGeometry,
    config: LayoutConfig,
) -> LayoutDiagnostics:
    semantic: list[str] = []
    node_overlaps: list[str] = []
    label_overlaps: list[str] = []
    edge_node: list[str] = []
    edge_label: list[str] = []
    attachments: list[str] = []
    shared: list[str] = []
    clipped: list[str] = []

    missing_nodes = set(spec.nodes).difference(geometry.nodes)
    extra_nodes = set(geometry.nodes).difference(spec.nodes)
    missing_edges = {arc.id for arc in spec.arcs}.difference(geometry.edges)
    extra_edges = set(geometry.edges).difference(arc.id for arc in spec.arcs)
    semantic.extend(f"missing node {item}" for item in sorted(missing_nodes))
    semantic.extend(f"extra node {item}" for item in sorted(extra_nodes))
    semantic.extend(f"missing edge {item}" for item in sorted(missing_edges))
    semantic.extend(f"extra edge {item}" for item in sorted(extra_edges))

    nodes = list(geometry.nodes.values())
    nodes_by_left = sorted(nodes, key=lambda node: (node.rect.left, node.id))
    for index, first in enumerate(nodes_by_left):
        if not _inside_bounds(first.rect, geometry.bounds, config.epsilon):
            clipped.append(first.id)
        for second in nodes_by_left[index + 1 :]:
            if second.rect.left >= first.rect.right - config.epsilon:
                break
            if first.rect.intersects(second.rect, config.epsilon):
                node_overlaps.append(f"{first.id}|{second.id}")

    edge_labels = [
        (edge.id, edge.label_rect)
        for edge in geometry.edges.values()
        if edge.label_rect is not None
    ]
    for index, (first_id, first_rect) in enumerate(edge_labels):
        assert first_rect is not None
        if not _inside_bounds(first_rect, geometry.bounds, config.epsilon):
            clipped.append(f"label:{first_id}")
        for node in nodes_by_left:
            if first_rect.intersects(node.rect, config.epsilon):
                label_overlaps.append(f"{first_id}|{node.id}")
        for second_id, second_rect in edge_labels[index + 1 :]:
            assert second_rect is not None
            if first_rect.intersects(second_rect, config.epsilon):
                label_overlaps.append(f"{first_id}|{second_id}")

    edge_bounds = {
        edge.id: _points_bounds((*edge.points, *edge.arrowhead))
        for edge in geometry.edges.values()
    }
    for edge in geometry.edges.values():
        source = geometry.nodes.get(edge.source_id)
        target = geometry.nodes.get(edge.target_id)
        if source is None or target is None or len(edge.points) < 2:
            semantic.append(f"invalid geometry {edge.id}")
            continue
        if not _attachment_valid(edge, source, True):
            attachments.append(f"source:{edge.id}")
        if not _attachment_valid(edge, target, False):
            attachments.append(f"target:{edge.id}")
        route_bounds = edge_bounds[edge.id]
        for node in nodes_by_left:
            if node.id in {edge.source_id, edge.target_id}:
                continue
            if node.rect.right + config.edge_node_clearance < route_bounds.left:
                continue
            if node.rect.left - config.edge_node_clearance > route_bounds.right:
                break
            if not _bounds_overlap(
                route_bounds,
                node.rect,
                config.edge_node_clearance,
            ):
                continue
            if _edge_hits_node(edge, node, config.edge_node_clearance):
                edge_node.append(f"{edge.id}|{node.id}")
        for label_owner, label_rect in edge_labels:
            if label_owner == edge.id or label_rect is None:
                continue
            expanded = label_rect.expanded(config.label_clearance)
            if any(_segment_intersects_rect(a, b, expanded) for a, b in _segments(edge)):
                edge_label.append(f"{edge.id}|{label_owner}")
        if any(
            not geometry.bounds.contains(point, config.epsilon)
            for point in (*edge.points, *edge.arrowhead)
        ):
            clipped.append(edge.id)

    crossings = 0
    edges = list(geometry.edges.values())
    segment_owners: dict[tuple[tuple[int, int], tuple[int, int]], str] = {}
    for first in edges:
        for start, end in _segments(first):
            key_points = sorted(
                ((round(start.x), round(start.y)), (round(end.x), round(end.y)))
            )
            key = (key_points[0], key_points[1])
            previous = segment_owners.get(key)
            if previous and previous != first.id:
                previous_edge = geometry.edges[previous]
                if not {previous_edge.source_id, previous_edge.target_id}.intersection(
                    {first.source_id, first.target_id}
                ):
                    shared.append(f"{previous}|{first.id}")
            else:
                segment_owners[key] = first.id
    edges_by_left = sorted(
        edges,
        key=lambda edge: (edge_bounds[edge.id].left, edge.id),
    )
    for index, first in enumerate(edges_by_left):
        first_bounds = edge_bounds[first.id]
        for second in edges_by_left[index + 1 :]:
            second_bounds = edge_bounds[second.id]
            if second_bounds.left > first_bounds.right + config.epsilon:
                break
            if not _bounds_overlap(first_bounds, second_bounds, config.epsilon):
                continue
            if {first.source_id, first.target_id}.intersection(
                {second.source_id, second.target_id}
            ):
                continue
            if any(
                _proper_intersection(a, b, c, d, config.epsilon)
                for a, b in _segments(first)
                for c, d in _segments(second)
            ):
                crossings += 1

    total_length = sum(
        math.hypot(end.x - start.x, end.y - start.y)
        for edge in edges
        for start, end in _segments(edge)
    )
    bend_count = sum(max(0, len(_simplify_points(edge.points)) - 2) for edge in edges)
    return LayoutDiagnostics(
        semantic_mismatches=tuple(sorted(set(semantic))),
        node_overlaps=tuple(sorted(set(node_overlaps))),
        label_overlaps=tuple(sorted(set(label_overlaps))),
        edge_node_intersections=tuple(sorted(set(edge_node))),
        edge_label_intersections=tuple(sorted(set(edge_label))),
        attachment_violations=tuple(sorted(set(attachments))),
        ambiguous_shared_segments=tuple(sorted(set(shared))),
        clipped_items=tuple(sorted(set(clipped))),
        edge_crossings=crossings,
        bend_count=bend_count,
        total_edge_length=total_length,
        scene_area=geometry.bounds.width * geometry.bounds.height,
    )
