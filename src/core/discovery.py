"""A2 - Process discovery engine (F09) via PM4Py.

Prinsip protokol eksperimen:
- Algoritma TIDAK dibuat sendiri; hanya memanggil fungsi discovery PM4Py.
- Alpha, Heuristics, dan Inductive Miner menerima EventLog yang SAMA (``EventStore.pm4py_log``
  buatan A1, urutan event = urutan asli XES) dan preprocessing yang sama.
- Subset berbasis case bersifat deterministik (N case pertama menurut urutan XES),
  sehingga identik untuk kedua algoritma.
- ``duration_seconds`` HANYA mengukur pemanggilan fungsi discovery PM4Py, tidak
  termasuk impor XES, konversi log, maupun render visualisasi.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
import time
from types import MappingProxyType
from typing import Any, Final

import pandas as pd
import pm4py
from pm4py.objects.log.obj import EventLog
from pm4py.objects.petri_net.obj import Marking, PetriNet

from src.core.event_store import EventStore

ALPHA: Final = "alpha"
HEURISTICS: Final = "heuristics"
INDUCTIVE: Final = "inductive"

ALGORITHM_LABELS: Final[Mapping[str, str]] = MappingProxyType(
    {
        ALPHA: "Alpha Miner",
        HEURISTICS: "Heuristics Miner",
        INDUCTIVE: "Inductive Miner",
    }
)

ALGORITHM_FUNCTIONS: Final[Mapping[str, str]] = MappingProxyType(
    {
        ALPHA: "pm4py.discover_petri_net_alpha",
        HEURISTICS: "pm4py.discover_petri_net_heuristics",
        INDUCTIVE: "pm4py.discover_petri_net_inductive",
    }
)

# Parameter baseline sesuai instruksi Tahap 2.
DEFAULT_PARAMETERS: Final[Mapping[str, Mapping[str, Any]]] = MappingProxyType(
    {
        ALPHA: MappingProxyType({}),  # pengaturan default PM4Py
        HEURISTICS: MappingProxyType(
            {
                "dependency_threshold": 0.5,
                "and_threshold": 0.65,
                "loop_two_threshold": 0.5,
            }
        ),
        INDUCTIVE: MappingProxyType({"noise_threshold": 0.0}),
    }
)

ACTIVITY_KEY: Final = "concept:name"
TIMESTAMP_KEY: Final = "time:timestamp"
CASE_ID_KEY: Final = "case:concept:name"


class DiscoveryError(RuntimeError):
    """Kegagalan discovery yang pesannya aman ditampilkan langsung di GUI."""


@dataclass(frozen=True, slots=True)
class DiscoveryResult:
    """Kontrak keluaran F09 untuk A3 (visualisasi), A4 (evaluasi), dan A5 (integrasi)."""

    algorithm: str
    parameters: Mapping[str, Any]
    pm4py_version: str
    duration_seconds: float
    case_count: int
    event_count: int
    net: PetriNet
    initial_marking: Marking
    final_marking: Marking
    # Tambahan untuk keterlacakan eksperimen
    log: EventLog = field(repr=False, compare=False, default_factory=EventLog)
    total_case_count: int = 0
    subset_label: str | None = None
    finished_at: str = ""

    @property
    def algorithm_label(self) -> str:
        return ALGORITHM_LABELS.get(self.algorithm, self.algorithm)

    @property
    def pm4py_function(self) -> str:
        return ALGORITHM_FUNCTIONS.get(self.algorithm, "")

    @property
    def is_subset(self) -> bool:
        return self.subset_label is not None

    @property
    def place_count(self) -> int:
        return len(self.net.places)

    @property
    def transition_count(self) -> int:
        return len(self.net.transitions)

    @property
    def visible_transition_count(self) -> int:
        return sum(1 for t in self.net.transitions if t.label is not None)

    @property
    def silent_transition_count(self) -> int:
        return self.transition_count - self.visible_transition_count

    @property
    def arc_count(self) -> int:
        return len(self.net.arcs)

    @property
    def model_name(self) -> str:
        """Nama model untuk panel lain, mis. 'Inductive Miner (noise_threshold=0.0)'."""
        name = f"{self.algorithm_label} ({format_parameters(self.parameters)})"
        return f"{name} [{self.subset_label}]" if self.subset_label else name

    def metadata_rows(self) -> list[tuple[str, str]]:
        """Pasangan (label, nilai) untuk tabel metadata eksekusi / laporan."""
        population = (
            f"{self.case_count:,} dari {self.total_case_count:,} case ({self.subset_label})"
            if self.subset_label
            else f"{self.case_count:,} case (seluruh log)"
        )
        return [
            ("Algoritma", self.algorithm_label),
            ("Fungsi PM4Py", self.pm4py_function),
            ("Parameter", format_parameters(self.parameters)),
            ("Versi PM4Py", self.pm4py_version),
            ("Case dievaluasi", population),
            ("Event dievaluasi", f"{self.event_count:,}"),
            ("Waktu discovery", format_duration(self.duration_seconds)),
            (
                "Struktur Petri net",
                f"{self.place_count} place, {self.transition_count} transition "
                f"({self.visible_transition_count} visible, {self.silent_transition_count} silent), "
                f"{self.arc_count} arc",
            ),
            ("Initial marking", format_marking(self.initial_marking)),
            ("Final marking", format_marking(self.final_marking)),
            ("Selesai", self.finished_at),
        ]


# ---- format helper ----------------------------------------------------------
def format_parameters(parameters: Mapping[str, Any]) -> str:
    if not parameters:
        return "default PM4Py"
    return ", ".join(f"{k}={v}" for k, v in parameters.items())


def format_duration(seconds: float) -> str:
    if seconds < 1:
        return f"{seconds * 1000:.1f} ms ({seconds:.4f} detik)"
    return f"{seconds:.3f} detik"


def format_marking(marking: Marking) -> str:
    if not marking:
        return "(kosong)"
    return ", ".join(f"{place.name}:{tokens}" for place, tokens in marking.items())


def pm4py_version() -> str:
    return str(getattr(pm4py, "__version__", "unknown"))


# ---- persiapan log ----------------------------------------------------------
def resolve_event_log(source: EventStore | EventLog) -> EventLog:
    """EventLog PM4Py yang dipakai discovery (sama untuk kedua algoritma)."""
    if isinstance(source, EventLog):
        return source
    if isinstance(source, EventStore):
        try:
            log = source.pm4py_log
        except Exception as exc:  # pragma: no cover - dijaga oleh tes loader A1
            raise DiscoveryError(f"Gagal menyiapkan EventLog PM4Py: {exc}") from exc
        if not isinstance(log, EventLog):
            raise DiscoveryError(
                f"EventStore.pm4py_log bukan EventLog PM4Py ({type(log).__name__})."
            )
        return log
    raise DiscoveryError(
        f"Sumber log harus EventStore atau EventLog, bukan {type(source).__name__}."
    )


def count_events(log: EventLog) -> int:
    return sum(len(trace) for trace in log)


def select_case_subset(log: EventLog, max_cases: int | None) -> tuple[EventLog, str | None]:
    """N case pertama (urutan XES). Deterministik → identik untuk Alpha & Inductive.

    ``max_cases=None`` atau >= jumlah case berarti seluruh log (label ``None``).
    """
    total = len(log)
    if max_cases is None or max_cases >= total:
        return log, None
    if max_cases < 1:
        raise DiscoveryError("Ukuran subset minimal 1 case.")
    subset = EventLog(
        list(log)[:max_cases],
        attributes=dict(log.attributes),
        extensions=dict(log.extensions),
        omni_present=dict(log.omni_present),
        classifiers=dict(log.classifiers),
        properties=dict(log.properties),
    )
    return subset, f"Subset: {max_cases:,} case pertama dari {total:,} (urutan XES)"


def _validate_log(log: EventLog) -> None:
    if len(log) == 0:
        raise DiscoveryError("Event log kosong (0 case); discovery tidak dapat dijalankan.")
    if count_events(log) == 0:
        raise DiscoveryError("Event log tidak memiliki event; discovery tidak dapat dijalankan.")
    for trace in log:
        for event in trace:
            if ACTIVITY_KEY not in event:
                raise DiscoveryError(
                    f"Ada event tanpa atribut '{ACTIVITY_KEY}'; periksa pemetaan atribut kunci."
                )
            break
        break


def _call_pm4py(
    algorithm: str, log: EventLog, parameters: Mapping[str, Any]
) -> tuple[PetriNet, Marking, Marking]:
    keys = {
        "activity_key": ACTIVITY_KEY,
        "timestamp_key": TIMESTAMP_KEY,
        "case_id_key": CASE_ID_KEY,
    }
    if algorithm == ALPHA:
        return pm4py.discover_petri_net_alpha(log, **keys)
    if algorithm == HEURISTICS:
        return pm4py.discover_petri_net_heuristics(
            log,
            dependency_threshold=float(parameters["dependency_threshold"]),
            and_threshold=float(parameters["and_threshold"]),
            loop_two_threshold=float(parameters["loop_two_threshold"]),
            **keys,
        )
    if algorithm == INDUCTIVE:
        return pm4py.discover_petri_net_inductive(
            log,
            multi_processing=False,
            noise_threshold=float(parameters.get("noise_threshold", 0.0)),
            **keys,
        )
    raise DiscoveryError(f"Algoritma tidak dikenal: {algorithm!r}")


# ---- API utama --------------------------------------------------------------
def discover(
    source: EventStore | EventLog,
    algorithm: str,
    *,
    parameters: Mapping[str, Any] | None = None,
    max_cases: int | None = None,
) -> DiscoveryResult:
    """Jalankan satu algoritma discovery. Melempar ``DiscoveryError`` bila gagal."""
    if algorithm not in ALGORITHM_LABELS:
        raise DiscoveryError(
            f"Algoritma tidak dikenal: {algorithm!r}. Pilihan: {', '.join(ALGORITHM_LABELS)}."
        )
    params: dict[str, Any] = dict(DEFAULT_PARAMETERS[algorithm])
    if parameters:
        params.update(parameters)
    if algorithm == INDUCTIVE:
        threshold = params.get("noise_threshold", 0.0)
        if not isinstance(threshold, (int, float)) or not 0.0 <= float(threshold) <= 1.0:
            raise DiscoveryError("noise_threshold harus angka antara 0.0 dan 1.0.")
        params["noise_threshold"] = float(threshold)
    elif algorithm == HEURISTICS:
        expected_parameters = {
            "dependency_threshold",
            "and_threshold",
            "loop_two_threshold",
        }
        unexpected = set(params).difference(expected_parameters)
        if unexpected:
            raise DiscoveryError(
                "Heuristics Miner menerima hanya parameter threshold berikut: "
                f"{sorted(expected_parameters)}; tidak dikenal: {sorted(unexpected)}."
            )
        for parameter_name in sorted(expected_parameters):
            value = params.get(parameter_name)
            if not isinstance(value, (int, float)) or not 0.0 <= float(value) <= 1.0:
                raise DiscoveryError(
                    f"{parameter_name} harus angka antara 0.0 dan 1.0."
                )
            params[parameter_name] = float(value)
    elif params:
        raise DiscoveryError(
            f"Alpha Miner memakai pengaturan default; parameter tidak dikenal: {sorted(params)}."
        )

    full_log = resolve_event_log(source)
    log, subset_label = select_case_subset(full_log, max_cases)
    _validate_log(log)

    started = time.perf_counter()
    try:
        net, im, fm = _call_pm4py(algorithm, log, params)
    except DiscoveryError:
        raise
    except Exception as exc:
        name = type(exc).__name__
        message = str(exc).strip()
        raise DiscoveryError(
            f"{ALGORITHM_LABELS[algorithm]} gagal: {name}{': ' + message if message else ''}"
        ) from exc
    duration = time.perf_counter() - started

    if not isinstance(net, PetriNet) or not isinstance(im, Marking) or not isinstance(fm, Marking):
        raise DiscoveryError(
            f"{ALGORITHM_LABELS[algorithm]} tidak mengembalikan (PetriNet, Marking, Marking)."
        )

    return DiscoveryResult(
        algorithm=algorithm,
        parameters=MappingProxyType(params),
        pm4py_version=pm4py_version(),
        duration_seconds=duration,
        case_count=len(log),
        event_count=count_events(log),
        net=net,
        initial_marking=im,
        final_marking=fm,
        log=log,
        total_case_count=len(full_log),
        subset_label=subset_label,
        finished_at=datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M:%S %Z"),
    )


def results_to_frame(results: list[DiscoveryResult]) -> pd.DataFrame:
    """Tabel ringkas riwayat eksekusi (untuk GUI dan catatan eksperimen)."""
    rows = [
        {
            "algoritma": r.algorithm_label,
            "parameter": format_parameters(r.parameters),
            "pm4py": r.pm4py_version,
            "case": r.case_count,
            "event": r.event_count,
            "subset": r.subset_label or "seluruh log",
            "waktu_discovery_detik": round(r.duration_seconds, 4),
            "place": r.place_count,
            "transition": r.transition_count,
            "arc": r.arc_count,
            "selesai": r.finished_at,
        }
        for r in results
    ]
    return pd.DataFrame(
        rows,
        columns=[
            "algoritma", "parameter", "pm4py", "case", "event", "subset",
            "waktu_discovery_detik", "place", "transition", "arc", "selesai",
        ],
    )
