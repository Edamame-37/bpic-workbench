"""Deterministic Graphviz-dot graph construction and bounded subprocess calls."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
from typing import Any

from graphviz import Digraph

from src.core.petri_layout.config import LayoutConfig, LayoutProfile
from src.core.petri_layout.model import NetSpec
from src.core.petri_layout.text_metrics import measure_label, transition_size


class GraphvizLayoutError(RuntimeError):
    """Raised when Graphviz is unavailable, times out, or rejects the DOT graph."""


DOUBLE_RING_EXPANSION_PX = 8.0 * 96.0 / 72.0


def find_graphviz() -> Path:
    discovered = shutil.which("dot")
    if discovered:
        return Path(discovered)
    if os.name == "nt":
        for variable in ("ProgramFiles", "ProgramFiles(x86)"):
            base = os.environ.get(variable)
            if not base:
                continue
            candidate = Path(base) / "Graphviz" / "bin" / "dot.exe"
            if candidate.is_file():
                graphviz_bin = str(candidate.parent)
                if graphviz_bin not in os.environ.get("PATH", "").split(os.pathsep):
                    os.environ["PATH"] = graphviz_bin + os.pathsep + os.environ.get("PATH", "")
                return candidate
    raise GraphvizLayoutError(
        "Graphviz 'dot' tidak ditemukan. Instal Graphviz, tambahkan folder bin ke PATH, "
        "lalu verifikasi dengan 'dot -V'."
    )


def graphviz_version() -> str:
    executable = find_graphviz()
    completed = subprocess.run(
        [str(executable), "-V"],
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    )
    return (completed.stderr or completed.stdout).strip()


def run_graphviz(dot_source: str, output_format: str, timeout: float) -> bytes:
    executable = find_graphviz()
    try:
        completed = subprocess.run(
            [str(executable), f"-T{output_format}"],
            input=dot_source.encode("utf-8"),
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise GraphvizLayoutError(
            f"Graphviz melewati timeout {timeout:.1f} detik."
        ) from exc
    except OSError as exc:
        raise GraphvizLayoutError(f"Gagal menjalankan Graphviz: {exc}") from exc
    if completed.returncode != 0:
        detail = completed.stderr.decode("utf-8", errors="replace").strip()
        raise GraphvizLayoutError(f"Graphviz gagal ({completed.returncode}): {detail}")
    if not completed.stdout:
        raise GraphvizLayoutError(f"Graphviz menghasilkan output {output_format} kosong.")
    return completed.stdout


def _feedback_arc_ids(spec: NetSpec) -> frozenset[str]:
    adjacency: dict[str, list[tuple[str, str]]] = {node_id: [] for node_id in spec.nodes}
    for arc in spec.arcs:
        adjacency[arc.source_id].append((arc.target_id, arc.id))
    for items in adjacency.values():
        items.sort()

    colors: dict[str, int] = {node_id: 0 for node_id in spec.nodes}
    feedback: set[str] = set()

    def visit(node_id: str) -> None:
        colors[node_id] = 1
        for target_id, arc_id in adjacency[node_id]:
            if colors[target_id] == 0:
                visit(target_id)
            elif colors[target_id] == 1:
                feedback.add(arc_id)
        colors[node_id] = 2

    starts = sorted(spec.initial_marking) + [
        node_id for node_id in sorted(spec.nodes) if node_id not in spec.initial_marking
    ]
    for node_id in starts:
        if colors[node_id] == 0:
            visit(node_id)
    return frozenset(feedback)


def _token_label(count: int) -> str:
    if count <= 0:
        return ""
    if count == 1:
        return "●"
    if count == 2:
        return "● ●"
    if count == 3:
        return "● ●\n●"
    if count == 4:
        return "● ●\n● ●"
    return str(count)


def build_dot_source(
    spec: NetSpec,
    config: LayoutConfig,
    profile: LayoutProfile,
) -> str:
    scale = profile.spacing_scale
    graph = Digraph(name="petri_net", engine="dot", strict=False)
    graph.attr(
        "graph",
        rankdir="LR",
        nodesep=f"{config.node_gap * scale / 96.0:.4f}",
        ranksep=f"{config.rank_gap * scale / 96.0:.4f}",
        splines=profile.splines,
        concentrate="false",
        pad=f"{config.scene_padding / 96.0:.4f}",
        bgcolor=config.canvas_color,
        outputorder="edgesfirst",
        fontname=config.font_family,
        dpi="96",
        forcelabels="true",
    )
    graph.attr(
        "node",
        fontname=config.font_family,
        fontsize=f"{config.label_font_px * 72.0 / 96.0:.2f}",
        penwidth=str(config.node_stroke),
        color=config.node_outline,
        fontcolor=config.text_color,
        margin="0",
    )
    graph.attr(
        "edge",
        fontname=config.font_family,
        fontsize=f"{config.small_font_px * 72.0 / 96.0:.2f}",
        color=config.arc_color,
        fontcolor=config.text_color,
        penwidth=str(config.arc_stroke),
        arrowsize=f"{config.arrowhead_length / 10.5:.3f}",
    )

    node_keys = {
        node_id: f"n{index}"
        for index, node_id in enumerate(sorted(spec.nodes))
    }
    for node in sorted(spec.nodes.values(), key=lambda item: item.id):
        common = {
            "id": f"node_{node.id}",
            "tooltip": f"{node.id} | {node.label or node.source_name}",
        }
        if node.kind == "place":
            token_count = spec.initial_marking.get(node.id, 0)
            is_final = node.id in spec.final_marking
            shape = "doublecircle" if is_final else "circle"
            requested_diameter = config.place_diameter
            if is_final:
                requested_diameter = max(
                    1.0,
                    config.place_diameter - DOUBLE_RING_EXPANSION_PX,
                )
            graph.node(
                node_keys[node.id],
                label=_token_label(token_count),
                shape=shape,
                fixedsize="true",
                width=f"{requested_diameter / 96.0:.4f}",
                height=f"{requested_diameter / 96.0:.4f}",
                style="filled",
                fillcolor=config.node_fill,
                fontsize=f"{config.small_font_px * 72.0 / 96.0:.2f}",
                **common,
            )
        elif node.is_silent:
            graph.node(
                node_keys[node.id],
                label="τ",
                shape="box",
                fixedsize="true",
                width=f"{config.silent_transition_width / 96.0:.4f}",
                height=f"{config.silent_transition_height / 96.0:.4f}",
                style="filled",
                fillcolor=config.silent_fill,
                fontcolor="#FFFFFF",
                **common,
            )
        else:
            measured = measure_label(node.label or "", config)
            width, height = transition_size(measured, config)
            graph.node(
                node_keys[node.id],
                label=measured.wrapped,
                shape="box",
                fixedsize="true",
                width=f"{width / 96.0:.4f}",
                height=f"{height / 96.0:.4f}",
                style="filled,rounded",
                fillcolor=config.node_fill,
                **common,
            )

    feedback_ids = _feedback_arc_ids(spec)
    for arc in spec.arcs:
        attributes: dict[str, str] = {
            "id": f"edge_{arc.id}",
            "tooltip": f"{arc.id} | {arc.source_id} -> {arc.target_id}",
        }
        if arc.weight > 1:
            attributes["label"] = str(arc.weight)
        if profile.relax_feedback_constraints and arc.id in feedback_ids:
            attributes["constraint"] = "false"
            attributes["minlen"] = "2"
        graph.edge(node_keys[arc.source_id], node_keys[arc.target_id], **attributes)
    return graph.source


def layout_json(dot_source: str, config: LayoutConfig) -> dict[str, Any]:
    raw = run_graphviz(dot_source, "json", config.dot_timeout_seconds)
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise GraphvizLayoutError("Output JSON Graphviz tidak valid.") from exc
