"""Candidate layout orchestration, validation, scoring, caching, and rendering."""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, replace
import threading
import time

from pm4py.objects.petri_net.obj import Marking, PetriNet

from src.core.petri_layout.config import DEFAULT_CONFIG, LayoutConfig, LayoutProfile
from src.core.petri_layout.geometry import LayoutGeometry, parse_graphviz_geometry
from src.core.petri_layout.graphviz_engine import (
    GraphvizLayoutError,
    build_dot_source,
    layout_json,
    run_graphviz,
)
from src.core.petri_layout.model import NetSpec, adapt_pm4py_model
from src.core.petri_layout.validation import LayoutDiagnostics, validate_layout


class PetriNetLayoutError(RuntimeError):
    """Raised when no candidate is safe enough to render or preview."""


@dataclass(frozen=True, slots=True)
class PetriNetRenderResult:
    spec: NetSpec
    geometry: LayoutGeometry
    diagnostics: LayoutDiagnostics
    profile: LayoutProfile
    dot_source: str
    svg_bytes: bytes
    duration_seconds: float
    from_cache: bool = False
    is_best_effort_preview: bool = False


_CACHE_LIMIT = 16
_CACHE: OrderedDict[str, PetriNetRenderResult] = OrderedDict()
_CACHE_LOCK = threading.Lock()


def _cache_key(spec: NetSpec, config: LayoutConfig) -> str:
    profile_data = ",".join(
        f"{item.name}:{item.spacing_scale}:{item.splines}:{item.relax_feedback_constraints}"
        for item in config.profiles
    )
    return f"{spec.fingerprint()}|{config}|{profile_data}"


def _score(result: tuple[LayoutProfile, str, LayoutGeometry, LayoutDiagnostics]):
    profile, _source, geometry, diagnostics = result
    return (
        diagnostics.edge_crossings,
        len(diagnostics.ambiguous_shared_segments),
        diagnostics.bend_count,
        round(diagnostics.total_edge_length, 3),
        round(diagnostics.scene_area, 3),
        profile.name,
    )


def _preview_score(
    result: tuple[LayoutProfile, str, LayoutGeometry, LayoutDiagnostics],
):
    profile, _source, geometry, diagnostics = result
    return (
        diagnostics.hard_violation_count,
        diagnostics.edge_crossings,
        len(diagnostics.ambiguous_shared_segments),
        diagnostics.bend_count,
        round(diagnostics.total_edge_length, 3),
        round(diagnostics.scene_area, 3),
        profile.name,
    )


def render_petri_net(
    net: PetriNet,
    initial_marking: Marking,
    final_marking: Marking,
    *,
    config: LayoutConfig = DEFAULT_CONFIG,
    force: bool = False,
) -> PetriNetRenderResult:
    started = time.perf_counter()
    spec = adapt_pm4py_model(net, initial_marking, final_marking)
    key = _cache_key(spec, config)
    if not force:
        with _CACHE_LOCK:
            cached = _CACHE.get(key)
            if cached is not None:
                _CACHE.move_to_end(key)
                return replace(cached, from_cache=True, duration_seconds=time.perf_counter() - started)

    candidates: list[tuple[LayoutProfile, str, LayoutGeometry, LayoutDiagnostics]] = []
    errors: list[str] = []
    for profile in config.profiles:
        try:
            dot_source = build_dot_source(spec, config, profile)
            document = layout_json(dot_source, config)
            geometry = parse_graphviz_geometry(spec, document, config)
            diagnostics = validate_layout(spec, geometry, config)
            candidates.append((profile, dot_source, geometry, diagnostics))
            if diagnostics.hard_violation_count == 0 and diagnostics.edge_crossings == 0:
                break
        except Exception as exc:
            errors.append(f"{profile.name}: {type(exc).__name__}: {exc}")

    valid = [item for item in candidates if item[3].hard_violation_count == 0]
    is_best_effort_preview = False
    if valid:
        profile, dot_source, geometry, diagnostics = min(valid, key=_score)
    else:
        preview_candidates = [
            item for item in candidates if item[3].is_preview_eligible
        ]
        if preview_candidates:
            profile, dot_source, geometry, diagnostics = min(
                preview_candidates,
                key=_preview_score,
            )
            is_best_effort_preview = True
        else:
            summaries = [f"{item[0].name}: {item[3].summary()}" for item in candidates]
            detail = "; ".join([*summaries, *errors]) or "tidak ada kandidat"
            raise PetriNetLayoutError(
                "Tidak ada layout Petri net yang aman untuk dirender. " + detail
            )

    try:
        svg_bytes = run_graphviz(dot_source, "svg", config.dot_timeout_seconds)
    except GraphvizLayoutError as exc:
        raise PetriNetLayoutError(str(exc)) from exc
    result = PetriNetRenderResult(
        spec=spec,
        geometry=geometry,
        diagnostics=diagnostics,
        profile=profile,
        dot_source=dot_source,
        svg_bytes=svg_bytes,
        duration_seconds=time.perf_counter() - started,
        is_best_effort_preview=is_best_effort_preview,
    )
    with _CACHE_LOCK:
        _CACHE[key] = result
        _CACHE.move_to_end(key)
        while len(_CACHE) > _CACHE_LIMIT:
            _CACHE.popitem(last=False)
    return result


def clear_layout_cache() -> None:
    with _CACHE_LOCK:
        _CACHE.clear()
