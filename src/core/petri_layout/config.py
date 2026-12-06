"""Single source of layout, spacing, typography, and palette settings."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class LayoutProfile:
    name: str
    spacing_scale: float = 1.0
    splines: str = "polyline"
    relax_feedback_constraints: bool = False


@dataclass(frozen=True, slots=True)
class LayoutConfig:
    place_diameter: float = 34.0
    transition_min_width: float = 112.0
    transition_min_height: float = 42.0
    silent_transition_width: float = 18.0
    silent_transition_height: float = 42.0
    label_font_px: float = 14.0
    small_font_px: float = 12.0
    label_max_width: float = 190.0
    padding_x: float = 12.0
    padding_y: float = 8.0
    rank_gap: float = 72.0
    node_gap: float = 44.0
    edge_node_clearance: float = 10.0
    lane_spacing: float = 14.0
    label_clearance: float = 6.0
    loop_lane_spacing: float = 24.0
    component_gap: float = 80.0
    scene_padding: float = 40.0
    arc_stroke: float = 1.5
    node_stroke: float = 1.5
    arrowhead_length: float = 8.0
    epsilon: float = 0.5
    dot_timeout_seconds: float = 15.0
    font_family: str = "Arial"
    canvas_color: str = "#FFFFFF"
    node_fill: str = "#FFFFFF"
    node_outline: str = "#334155"
    text_color: str = "#111827"
    arc_color: str = "#475569"
    silent_fill: str = "#334155"
    selection_color: str = "#2563EB"
    error_color: str = "#B91C1C"

    @property
    def profiles(self) -> tuple[LayoutProfile, ...]:
        return (
            LayoutProfile("polyline-balanced"),
            LayoutProfile("polyline-spacious", 1.30),
            LayoutProfile("polyline-wide", 1.60),
            LayoutProfile("spline-wide-feedback", 1.60, "spline", True),
            LayoutProfile("spline-extra-wide-feedback", 2.50, "spline", True),
            LayoutProfile("polyline-ultra-wide-feedback", 4.00, "polyline", True),
        )


DEFAULT_CONFIG = LayoutConfig()
