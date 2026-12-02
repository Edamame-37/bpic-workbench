from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
import math
from types import MappingProxyType
from typing import Any, Final, Literal
import warnings

import pandas as pd
import pm4py
from pm4py.objects.log.obj import Event, EventLog, Trace
from pm4py.objects.petri_net.obj import Marking, PetriNet

from src.core.event_store import (
    ACTIVITY_COLUMN,
    CASE_ID_COLUMN,
    ROW_ID_COLUMN,
    TIMESTAMP_COLUMN,
    TRACE_POSITION_COLUMN,
    EventStore,
)

SoundnessStatus = Literal["Sound", "Not Sound", "N/A"]
MetricStatus = Literal["ok", "na"]

VALID_SOUNDNESS_STATUSES: Final[frozenset[str]] = frozenset(
    {"Sound", "Not Sound", "N/A"}
)
VALID_METRIC_STATUSES: Final[frozenset[str]] = frozenset({"ok", "na"})


@dataclass(frozen=True, slots=True)
class SoundnessEvaluation:
    status: SoundnessStatus
    is_sound: bool | None
    diagnostics: tuple[str, ...] = ()
    reason: str = ""

    def __post_init__(self) -> None:
        if self.status not in VALID_SOUNDNESS_STATUSES:
            raise ValueError(f"Status soundness tidak dikenal: {self.status}")
        if self.status == "Sound" and self.is_sound is not True:
            raise ValueError("Status 'Sound' wajib memiliki is_sound=True")
        if self.status == "Not Sound" and self.is_sound is not False:
            raise ValueError("Status 'Not Sound' wajib memiliki is_sound=False")
        if self.status == "N/A" and self.is_sound is not None:
            raise ValueError("Status 'N/A' wajib memiliki is_sound=None")

    @property
    def diagnostic_text(self) -> str:
        """Ringkasan teks diagnostik/alasan untuk ditampilkan di GUI."""
        if self.status == "N/A":
            return self.reason or "Pemeriksaan soundness tidak dapat diselesaikan."
        if self.diagnostics:
            return "; ".join(self.diagnostics)
        if self.reason:
            return self.reason
        return (
            "Model memenuhi kriteria workflow net yang sound."
            if self.is_sound
            else "Model tidak memenuhi kriteria soundness."
        )


@dataclass(frozen=True, slots=True)
class QualityMetric:
    dimension: str
    value: float | None
    status: MetricStatus = "ok"
    reason: str = ""
    details: Mapping[str, float] = field(
        default_factory=lambda: MappingProxyType({})
    )

    def __post_init__(self) -> None:
        if self.status not in VALID_METRIC_STATUSES:
            raise ValueError(f"Status metrik tidak dikenal: {self.status}")
        if self.status == "ok":
            if self.value is None or math.isnan(self.value) or math.isinf(self.value):
                raise ValueError(
                    f"Metrik '{self.dimension}' berstatus 'ok' harus memiliki nilai float valid"
                )
        else:
            if self.value is not None:
                raise ValueError(
                    f"Metrik '{self.dimension}' berstatus 'na' wajib bernilai None (bukan 0)"
                )
            if not self.reason.strip():
                raise ValueError(
                    f"Metrik '{self.dimension}' berstatus 'na' wajib menyertakan alasan kegagalan"
                )

    def format_value(self, decimals: int = 4) -> str:
        """Format nilai untuk tampilan GUI ('0.xxxx' atau 'N/A')."""
        if self.status != "ok" or self.value is None:
            return "N/A"
        return f"{self.value:.{decimals}f}"


@dataclass(frozen=True, slots=True)
class ModelEvaluationResult:
    soundness: SoundnessEvaluation
    fitness: QualityMetric
    precision: QualityMetric
    generalization: QualityMetric
    simplicity: QualityMetric
    pm4py_version: str
    case_count: int
    event_count: int
    model_name: str = ""

    @property
    def quality_metrics(self) -> tuple[QualityMetric, ...]:
        return (
            self.fitness,
            self.precision,
            self.generalization,
            self.simplicity,
        )


def _format_exception(exc: BaseException) -> str:
    message = str(exc).strip()
    exc_name = type(exc).__name__
    return f"{exc_name}: {message}" if message else exc_name


def _validate_petri_net_inputs(
    net: PetriNet | None,
    im: Marking | None,
    fm: Marking | None,
) -> str | None:
    if net is None or im is None or fm is None:
        return "Petri net, initial marking, atau final marking belum tersedia (None)."
    if not isinstance(net, PetriNet):
        return f"Objek model bukan PetriNet PM4Py ({type(net).__name__})."
    if not isinstance(im, Marking) or not isinstance(fm, Marking):
        return "Initial marking atau final marking bukan objek Marking PM4Py."
    if len(net.places) == 0 and len(net.transitions) == 0:
        return "Petri net kosong (tidak memiliki place maupun transition)."
    return None


def to_pm4py_event_log(log_source: EventStore | pd.DataFrame | EventLog) -> EventLog:
    if isinstance(log_source, EventLog):
        return log_source

    events_df = (
        log_source.events if isinstance(log_source, EventStore) else log_source
    )
    if not isinstance(events_df, pd.DataFrame):
        raise TypeError(
            f"Sumber event log harus berupa EventStore, DataFrame, atau EventLog, "
            f"bukan {type(log_source).__name__}."
        )

    required_cols = {CASE_ID_COLUMN, ACTIVITY_COLUMN, TIMESTAMP_COLUMN}
    missing = sorted(required_cols.difference(events_df.columns))
    if missing:
        raise ValueError(
            f"Kolom wajib event log tidak ditemukan: {', '.join(missing)}"
        )

    if events_df.empty:
        return EventLog()

    ordered = events_df
    if ROW_ID_COLUMN in ordered.columns:
        ordered = ordered.sort_values(ROW_ID_COLUMN, kind="stable")
    elif TRACE_POSITION_COLUMN in ordered.columns:
        ordered = ordered.sort_values(
            [CASE_ID_COLUMN, TRACE_POSITION_COLUMN], kind="stable"
        )

    event_log = EventLog()
    for case_id, group in ordered.groupby(CASE_ID_COLUMN, sort=False):
        if TRACE_POSITION_COLUMN in group.columns and not group[
            TRACE_POSITION_COLUMN
        ].is_monotonic_increasing:
            group = group.sort_values(TRACE_POSITION_COLUMN, kind="stable")

        trace = Trace(attributes={"concept:name": str(case_id)})
        activities = group[ACTIVITY_COLUMN].tolist()
        timestamps = group[TIMESTAMP_COLUMN].tolist()
        for act, ts in zip(activities, timestamps, strict=True):
            trace.append(
                Event(
                    {
                        ACTIVITY_COLUMN: str(act),
                        TIMESTAMP_COLUMN: ts,
                    }
                )
            )
        event_log.append(trace)

    return event_log


def _count_log_items(event_log: EventLog) -> tuple[int, int]:
    # Hitung (jumlah_case, jumlah_event) dari EventLog PM4Py
    case_count = len(event_log)
    event_count = sum(len(trace) for trace in event_log)
    return case_count, event_count


def _extract_soundness_diagnostics(raw_detail: Any) -> tuple[str, ...]:
    if raw_detail is None:
        return ()

    if isinstance(raw_detail, str):
        cleaned = raw_detail.strip()
        return (cleaned,) if cleaned else ()

    if isinstance(raw_detail, (list, tuple, set)):
        items = [str(item).strip() for item in raw_detail if str(item).strip()]
        return tuple(items)

    if isinstance(raw_detail, Mapping):
        messages: list[str] = []

        for key, val in raw_detail.items():
            key_name = str(getattr(key, "value", key)).lower()
            if key_name == "diagnostic_messages" and isinstance(
                val, (list, tuple)
            ):
                messages.extend(
                    str(msg).strip() for msg in val if str(msg).strip()
                )

        dead_tasks = raw_detail.get("dead_tasks")
        if isinstance(dead_tasks, (list, tuple, set)) and dead_tasks:
            dead_labels = sorted(
                {
                    str(getattr(t, "label", None) or getattr(t, "name", t))
                    for t in dead_tasks
                }
            )
            messages.append(f"Dead tasks ({len(dead_labels)}): {', '.join(dead_labels)}")

        uncovered = raw_detail.get("uncovered_places_s_component")
        if isinstance(uncovered, (list, tuple, set)) and uncovered:
            place_names = sorted({str(getattr(p, "name", p)) for p in uncovered})
            messages.append(
                f"Uncovered places ({len(place_names)}): {', '.join(place_names)}"
            )

        return tuple(messages)

    return (str(raw_detail).strip(),) if str(raw_detail).strip() else ()


def evaluate_soundness(
    net: PetriNet | None,
    im: Marking | None,
    fm: Marking | None,
) -> SoundnessEvaluation:
    validation_error = _validate_petri_net_inputs(net, im, fm)
    if validation_error is not None:
        return SoundnessEvaluation(
            status="N/A",
            is_sound=None,
            reason=validation_error,
        )

    assert net is not None and im is not None and fm is not None
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            raw_result = pm4py.check_soundness(net, im, fm)
    except Exception as exc:
        return SoundnessEvaluation(
            status="N/A",
            is_sound=None,
            reason=_format_exception(exc),
        )

    if isinstance(raw_result, tuple):
        if len(raw_result) == 0 or not isinstance(raw_result[0], bool):
            return SoundnessEvaluation(
                status="N/A",
                is_sound=None,
                reason=(
                    f"Format keluaran check_soundness tidak dikenali: "
                    f"{type(raw_result).__name__}"
                ),
            )
        is_sound = raw_result[0]
        diagnostics = (
            _extract_soundness_diagnostics(raw_result[1])
            if len(raw_result) > 1
            else ()
        )
    elif isinstance(raw_result, bool):
        is_sound = raw_result
        diagnostics = ()
    else:
        return SoundnessEvaluation(
            status="N/A",
            is_sound=None,
            reason=(
                f"Tipe keluaran check_soundness tidak valid: "
                f"{type(raw_result).__name__}"
            ),
        )

    return SoundnessEvaluation(
        status="Sound" if is_sound else "Not Sound",
        is_sound=is_sound,
        diagnostics=diagnostics,
    )


def _na_metric(dimension: str, reason: str) -> QualityMetric:
    return QualityMetric(
        dimension=dimension,
        value=None,
        status="na",
        reason=reason,
    )


def _validate_numeric(dimension: str, raw_value: Any) -> QualityMetric:
    if raw_value is None or isinstance(raw_value, bool):
        return _na_metric(
            dimension,
            f"PM4Py mengembalikan nilai kosong/tidak valid ({raw_value!r}).",
        )
    try:
        numeric = float(raw_value)
    except (TypeError, ValueError) as exc:
        return _na_metric(dimension, _format_exception(exc))

    if math.isnan(numeric) or math.isinf(numeric):
        return _na_metric(
            dimension,
            f"Hasil perhitungan bernilai {numeric} (tidak terdefinisi).",
        )
    return QualityMetric(dimension=dimension, value=numeric, status="ok")


def evaluate_fitness(
    log: EventLog,
    net: PetriNet | None,
    im: Marking | None,
    fm: Marking | None,
) -> QualityMetric:
    dimension = "Fitness"
    net_err = _validate_petri_net_inputs(net, im, fm)
    if net_err is not None:
        return _na_metric(dimension, net_err)
    if len(log) == 0:
        return _na_metric(dimension, "Event log kosong (0 case).")

    assert net is not None and im is not None and fm is not None
    try:
        raw = pm4py.fitness_token_based_replay(log, net, im, fm)
    except Exception as exc:
        return _na_metric(dimension, _format_exception(exc))

    if not isinstance(raw, Mapping) or "log_fitness" not in raw:
        return _na_metric(
            dimension,
            "Keluaran fitness_token_based_replay tidak memuat kunci 'log_fitness'.",
        )

    base_metric = _validate_numeric(dimension, raw["log_fitness"])
    if base_metric.status != "ok":
        return base_metric

    extra_details: dict[str, float] = {}
    for key in ("average_trace_fitness", "percentage_of_fitting_traces", "perc_fit_traces"):
        val = raw.get(key)
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            float_val = float(val)
            if not (math.isnan(float_val) or math.isinf(float_val)):
                extra_details[key] = float_val

    return QualityMetric(
        dimension=dimension,
        value=base_metric.value,
        status="ok",
        details=MappingProxyType(extra_details),
    )


def evaluate_precision(
    log: EventLog,
    net: PetriNet | None,
    im: Marking | None,
    fm: Marking | None,
) -> QualityMetric:
    dimension = "Precision"
    net_err = _validate_petri_net_inputs(net, im, fm)
    if net_err is not None:
        return _na_metric(dimension, net_err)
    if len(log) == 0:
        return _na_metric(dimension, "Event log kosong (0 case).")

    assert net is not None and im is not None and fm is not None
    try:
        raw = pm4py.precision_token_based_replay(log, net, im, fm)
    except Exception as exc:
        return _na_metric(dimension, _format_exception(exc))

    return _validate_numeric(dimension, raw)


def evaluate_generalization(
    log: EventLog,
    net: PetriNet | None,
    im: Marking | None,
    fm: Marking | None,
) -> QualityMetric:
    dimension = "Generalization"
    net_err = _validate_petri_net_inputs(net, im, fm)
    if net_err is not None:
        return _na_metric(dimension, net_err)
    if len(log) == 0:
        return _na_metric(dimension, "Event log kosong (0 case).")

    assert net is not None and im is not None and fm is not None
    try:
        raw = pm4py.generalization_tbr(log, net, im, fm)
    except Exception as exc:
        return _na_metric(dimension, _format_exception(exc))

    return _validate_numeric(dimension, raw)


def evaluate_simplicity(
    net: PetriNet | None,
    im: Marking | None,
    fm: Marking | None,
) -> QualityMetric:
    dimension = "Simplicity"
    net_err = _validate_petri_net_inputs(net, im, fm)
    if net_err is not None:
        return _na_metric(dimension, net_err)

    assert net is not None and im is not None and fm is not None
    try:
        raw = pm4py.simplicity_petri_net(net, im, fm)
    except Exception as exc:
        return _na_metric(dimension, _format_exception(exc))

    return _validate_numeric(dimension, raw)


def evaluate_model(
    log_source: EventStore | pd.DataFrame | EventLog,
    net: PetriNet | None,
    im: Marking | None,
    fm: Marking | None,
    *,
    model_name: str = "",
) -> ModelEvaluationResult:
    pm4py_version = str(getattr(pm4py, "__version__", "unknown"))

    try:
        event_log = to_pm4py_event_log(log_source)
        case_count, event_count = _count_log_items(event_log)
        log_error: str | None = None
    except Exception as exc:
        event_log = EventLog()
        case_count, event_count = 0, 0
        log_error = f"Gagal menyiapkan event log untuk evaluasi ({_format_exception(exc)})"

    soundness = evaluate_soundness(net, im, fm)
    simplicity = evaluate_simplicity(net, im, fm)

    if log_error is not None:
        fitness = _na_metric("Fitness", log_error)
        precision = _na_metric("Precision", log_error)
        generalization = _na_metric("Generalization", log_error)
    else:
        fitness = evaluate_fitness(event_log, net, im, fm)
        precision = evaluate_precision(event_log, net, im, fm)
        generalization = evaluate_generalization(event_log, net, im, fm)

    return ModelEvaluationResult(
        soundness=soundness,
        fitness=fitness,
        precision=precision,
        generalization=generalization,
        simplicity=simplicity,
        pm4py_version=pm4py_version,
        case_count=case_count,
        event_count=event_count,
        model_name=model_name,
    )