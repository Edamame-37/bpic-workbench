"""Measure validated Petri-net layout runtime and Python memory use."""

from __future__ import annotations

import argparse
import json
import platform
from pathlib import Path
import statistics
import subprocess
import sys
import time
import tracemalloc

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.core.petri_net_viz import ensure_graphviz_available, render_petri_net
from tests.petri_net_layout_fixtures import stress_chain_model


def _graphviz_version() -> str:
    executable = ensure_graphviz_available()
    completed = subprocess.run(
        [str(executable), "-V"],
        check=True,
        capture_output=True,
        text=True,
        timeout=5,
    )
    return (completed.stderr or completed.stdout).strip()


def _percentile_95(samples: list[float]) -> float:
    ordered = sorted(samples)
    index = max(0, int(len(ordered) * 0.95 + 0.9999) - 1)
    return ordered[index]


def benchmark(node_count: int, repeats: int) -> dict[str, object]:
    model = stress_chain_model(node_count)
    durations: list[float] = []
    peak_memory_mib: list[float] = []
    result = None
    for _ in range(repeats):
        tracemalloc.start()
        started = time.perf_counter()
        result = render_petri_net(*model, force=True)
        durations.append(time.perf_counter() - started)
        _, peak_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        peak_memory_mib.append(peak_bytes / (1024 * 1024))

    assert result is not None
    return {
        "nodes": node_count,
        "arcs": len(result.spec.arcs),
        "repeats": repeats,
        "median_seconds": round(statistics.median(durations), 4),
        "p95_seconds": round(_percentile_95(durations), 4),
        "python_peak_mib": round(max(peak_memory_mib), 3),
        "hard_violations": result.diagnostics.hard_violation_count,
        "crossings": result.diagnostics.edge_crossings,
        "profile": result.profile.name,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sizes", nargs="+", type=int, default=[50, 100, 250, 500])
    parser.add_argument("--repeats", type=int, default=3)
    arguments = parser.parse_args()
    if arguments.repeats < 1:
        parser.error("--repeats minimal 1")

    payload = {
        "environment": {
            "platform": platform.platform(),
            "processor": platform.processor() or "unknown",
            "python": platform.python_version(),
            "graphviz": _graphviz_version(),
            "memory_scope": "tracemalloc Python process only; excludes Graphviz subprocess",
        },
        "results": [benchmark(size, arguments.repeats) for size in arguments.sizes],
    }
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
