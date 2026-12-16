from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
import math
import multiprocessing
import os
import pickle
from types import MappingProxyType
from typing import Any, Final, Literal
import warnings

import pandas as pd
import pm4py
from pm4py.objects.log.obj import EventLog
from pm4py.objects.petri_net.obj import Marking, PetriNet

from src.core.event_store import EventStore
from src.core.pm4py_log import build_pm4py_log

SoundnessStatus = Literal["Sound", "Not Sound", "N/A"]
MetricStatus = Literal["ok", "na"]

VALID_SOUNDNESS_STATUSES: Final[frozenset[str]] = frozenset(
    {"Sound", "Not Sound", "N/A"}
)
VALID_METRIC_STATUSES: Final[frozenset[str]] = frozenset({"ok", "na"})

# Batas waktu pemeriksaan soundness (detik). Woflan pada model dengan banyak
# transisi silent (mis. Inductive Miner pada Sepsis Log) dapat berjalan sangat
# lama; lewat batas ini hasilnya N/A beserta alasannya, bukan nilai lain.
# Dapat diubah lewat variabel lingkungan BPIC_SOUNDNESS_TIMEOUT.
DEFAULT_SOUNDNESS_TIMEOUT_SECONDS: Final[float] = 120.0


def soundness_timeout_seconds() -> float | None:
    """Batas waktu aktif; nilai <= 0 pada env berarti tanpa batas waktu."""
    raw = os.environ.get("BPIC_SOUNDNESS_TIMEOUT", "").strip()
    if not raw:
        return DEFAULT_SOUNDNESS_TIMEOUT_SECONDS
    try:
        value = float(raw)
    except ValueError:
        return DEFAULT_SOUNDNESS_TIMEOUT_SECONDS
    return value if value > 0 else None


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
    if isinstance(log_source, EventStore):
        return log_source.pm4py_log
    if isinstance(log_source, pd.DataFrame):
        return build_pm4py_log(log_source)
    raise TypeError(
        f"Sumber event log harus berupa EventStore, DataFrame, atau EventLog, "
        f"bukan {type(log_source).__name__}."
    )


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


def _interpret_soundness_output(raw_result: Any) -> SoundnessEvaluation:
    """Ubah keluaran pm4py.check_soundness (tuple atau bool) menjadi status."""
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


def check_soundness_by_reachability(
    net: PetriNet,
    im: Marking,
    fm: Marking,
    *,
    max_seconds: float | None = None,
) -> SoundnessEvaluation:
    """Soundness menurut definisi (van der Aalst) dari reachability graph PM4Py.

    Dipakai sebagai cadangan bila Woflan (pm4py.check_soundness) melebihi batas
    waktu. Syarat yang diperiksa pada workflow net:
    1. option to complete: final marking dapat dicapai dari setiap marking yang reachable;
    2. proper completion: tidak ada marking reachable yang mencakup final marking
       tetapi masih menyisakan token lain;
    3. no dead transitions: setiap transition dapat dijalankan pada suatu marking reachable.
    Ruang state ditelusuri dengan ``ClassicSemantics`` PM4Py (enabled_transitions dan
    weak_execute), tanpa algoritma Petri net buatan sendiri.
    """
    from pm4py.objects.petri_net.semantics import ClassicSemantics
    import time

    method = "reachability graph PM4Py (semantik ClassicSemantics)"
    wf_error = _workflow_net_error(net, im, fm)
    if wf_error is not None:
        return SoundnessEvaluation(
            status="Not Sound",
            is_sound=False,
            diagnostics=(f"Bukan workflow net: {wf_error}",),
            reason=method,
        )

    semantics = ClassicSemantics()
    started = time.monotonic()
    incoming: dict[Any, None] = {im: None}
    outgoing: dict[Any, dict[Any, Any]] = {}
    stack = [im]
    while stack:
        if max_seconds and time.monotonic() - started >= max_seconds:
            return SoundnessEvaluation(
                status="N/A",
                is_sound=None,
                reason=(
                    f"Reachability graph belum selesai dibangun dalam {max_seconds:g} detik "
                    f"({len(incoming):,} marking ditemukan); ruang state model terlalu besar "
                    f"atau net tidak bounded."
                ),
            )
        marking = stack.pop()
        edges: dict[Any, Any] = {}
        for transition in semantics.enabled_transitions(net, marking):
            successor = semantics.weak_execute(transition, net, marking)
            edges[transition] = successor
            if successor not in incoming:
                incoming[successor] = None
                stack.append(successor)
        outgoing[marking] = edges

    markings = list(incoming)
    problems: list[str] = []

    final_reached = fm in incoming
    if not final_reached:
        problems.append("Final marking tidak pernah tercapai dari initial marking.")
    else:
        predecessors: dict[Any, list[Any]] = {m: [] for m in markings}
        for source, edges in outgoing.items():
            for target in edges.values():
                predecessors[target].append(source)
        can_finish = {fm}
        stack = [fm]
        while stack:
            current = stack.pop()
            for previous in predecessors[current]:
                if previous not in can_finish:
                    can_finish.add(previous)
                    stack.append(previous)
        stuck = len(markings) - len(can_finish)
        if stuck:
            problems.append(
                f"Option to complete dilanggar: {stuck:,} marking reachable tidak dapat "
                f"mencapai final marking (deadlock/livelock)."
            )

    improper = [
        m for m in markings
        if m != fm and all(m.get(p, 0) >= n for p, n in fm.items())
    ]
    if improper:
        problems.append(
            f"Proper completion dilanggar: {len(improper):,} marking mencapai final "
            f"place tetapi masih menyisakan token lain."
        )

    fired = {t for edges in outgoing.values() for t in edges}
    dead = sorted(
        str(t.label or t.name) for t in net.transitions if t not in fired
    )
    if dead:
        problems.append(f"Dead transitions ({len(dead)}): {', '.join(dead)}")

    summary = (
        f"Diperiksa dengan {method}: {len(markings):,} marking reachable, "
        f"{sum(len(e) for e in outgoing.values()):,} perpindahan."
    )
    if problems:
        return SoundnessEvaluation(
            status="Not Sound",
            is_sound=False,
            diagnostics=(summary, *problems),
        )
    return SoundnessEvaluation(
        status="Sound",
        is_sound=True,
        diagnostics=(
            summary,
            "Option to complete, proper completion, dan no dead transitions terpenuhi.",
        ),
    )


def _workflow_net_error(net: PetriNet, im: Marking, fm: Marking) -> str | None:
    """Pesan bila net bukan workflow net (satu source, satu sink, semua node terhubung)."""
    if len(im) != 1 or sum(im.values()) != 1:
        return "initial marking harus berisi tepat satu token pada satu place."
    if len(fm) != 1 or sum(fm.values()) != 1:
        return "final marking harus berisi tepat satu token pada satu place."
    source = next(iter(im))
    sink = next(iter(fm))
    if source.in_arcs:
        return f"place awal '{source.name}' memiliki arc masuk."
    if sink.out_arcs:
        return f"place akhir '{sink.name}' memiliki arc keluar."

    def walk(start: Any, forward: bool) -> set[Any]:
        seen = {start}
        stack = [start]
        while stack:
            node = stack.pop()
            arcs = node.out_arcs if forward else node.in_arcs
            for arc in arcs:
                nxt = arc.target if forward else arc.source
                if nxt not in seen:
                    seen.add(nxt)
                    stack.append(nxt)
        return seen

    nodes = set(net.places) | set(net.transitions)
    if nodes - walk(source, True):
        return "ada node yang tidak dapat dicapai dari place awal."
    if nodes - walk(sink, False):
        return "ada node yang tidak dapat mencapai place akhir."
    return None


def _check_soundness_in_process(
    net: PetriNet, im: Marking, fm: Marking
) -> SoundnessEvaluation:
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
    return _interpret_soundness_output(raw_result)


def _soundness_subprocess_entry(
    payload: bytes, connection: Any, mode: str = "woflan", max_seconds: float | None = None
) -> None:
    """Dijalankan di proses anak: periksa soundness, kirim hasil sederhana."""
    try:
        net, im, fm = pickle.loads(payload)
        if mode == "reachability":
            result = check_soundness_by_reachability(net, im, fm, max_seconds=max_seconds)
        else:
            result = _check_soundness_in_process(net, im, fm)
        connection.send(
            (result.status, result.is_sound, tuple(result.diagnostics), result.reason)
        )
    except BaseException as exc:  # pragma: no cover - dilaporkan ke proses induk
        try:
            connection.send(("N/A", None, (), _format_exception(exc)))
        except Exception:
            pass
    finally:
        connection.close()


_MODE_LABELS: Final[Mapping[str, str]] = MappingProxyType(
    {
        "woflan": "pm4py.check_soundness",
        "reachability": "reachability graph PM4Py",
    }
)


def _check_soundness_with_timeout(
    net: PetriNet,
    im: Marking,
    fm: Marking,
    timeout_seconds: float,
    *,
    mode: str = "woflan",
) -> SoundnessEvaluation:
    """Jalankan check_soundness di proses terpisah dan hentikan bila melewati batas."""
    try:
        payload = pickle.dumps((net, im, fm))
    except Exception as exc:
        return SoundnessEvaluation(
            status="N/A",
            is_sound=None,
            reason=f"Model tidak dapat dikirim ke proses pemeriksa ({_format_exception(exc)}).",
        )

    context = multiprocessing.get_context("spawn")
    receiver, sender = context.Pipe(duplex=False)
    process = context.Process(
        target=_soundness_subprocess_entry,
        args=(payload, sender, mode, timeout_seconds),
        daemon=True,
    )
    try:
        process.start()
    except Exception as exc:
        receiver.close()
        sender.close()
        return SoundnessEvaluation(
            status="N/A",
            is_sound=None,
            reason=f"Proses pemeriksa soundness gagal dijalankan ({_format_exception(exc)}).",
        )
    sender.close()

    try:
        if not receiver.poll(timeout_seconds):
            return SoundnessEvaluation(
                status="N/A",
                is_sound=None,
                reason=(
                    f"Pemeriksaan soundness ({_MODE_LABELS.get(mode, mode)}) melebihi batas "
                    f"waktu {timeout_seconds:g} detik sehingga dihentikan. Status tidak dapat "
                    f"ditentukan untuk model ini."
                ),
            )
        status, is_sound, diagnostics, reason = receiver.recv()
        return SoundnessEvaluation(
            status=status,
            is_sound=is_sound,
            diagnostics=tuple(diagnostics),
            reason=reason,
        )
    except (EOFError, OSError):
        return SoundnessEvaluation(
            status="N/A",
            is_sound=None,
            reason=(
                "Proses pemeriksa soundness berhenti tanpa hasil "
                f"(exit code {process.exitcode})."
            ),
        )
    finally:
        receiver.close()
        if process.is_alive():
            process.terminate()
        process.join(5)
        if process.is_alive():  # pragma: no cover - terminate biasanya cukup
            process.kill()
            process.join(5)


def evaluate_soundness(
    net: PetriNet | None,
    im: Marking | None,
    fm: Marking | None,
    *,
    timeout_seconds: float | None = None,
    fallback_timeout_seconds: float | None = None,
) -> SoundnessEvaluation:
    """Status soundness dari pm4py.check_soundness.

    ``timeout_seconds=None`` menjalankan pemeriksaan di proses yang sama (tanpa
    batas waktu). Nilai positif menjalankannya di proses terpisah yang dihentikan
    bila melewati batas. Bila ``fallback_timeout_seconds`` diisi dan Woflan
    melewati batas, status ditentukan dari reachability graph PM4Py (dengan batas
    waktu sendiri); keterangan metode tercantum pada diagnostik. Bila keduanya
    gagal, hasilnya N/A beserta alasannya.
    """
    validation_error = _validate_petri_net_inputs(net, im, fm)
    if validation_error is not None:
        return SoundnessEvaluation(
            status="N/A",
            is_sound=None,
            reason=validation_error,
        )

    assert net is not None and im is not None and fm is not None
    if timeout_seconds is None:
        return _check_soundness_in_process(net, im, fm)
    if timeout_seconds <= 0:
        raise ValueError("timeout_seconds harus positif atau None.")

    primary = _check_soundness_with_timeout(net, im, fm, timeout_seconds)
    timed_out = primary.status == "N/A" and "melebihi batas waktu" in primary.reason
    if not timed_out or not fallback_timeout_seconds:
        return primary
    if fallback_timeout_seconds <= 0:
        raise ValueError("fallback_timeout_seconds harus positif atau None.")

    fallback = _check_soundness_with_timeout(
        net, im, fm, fallback_timeout_seconds, mode="reachability"
    )
    note = (
        f"pm4py.check_soundness (Woflan) melebihi batas waktu {timeout_seconds:g} detik; "
        f"status ditentukan dengan memeriksa definisi soundness pada reachability graph PM4Py."
    )
    if fallback.status == "N/A":
        return SoundnessEvaluation(
            status="N/A",
            is_sound=None,
            reason=f"{primary.reason} Cadangan reachability graph juga gagal: {fallback.reason}",
        )
    return SoundnessEvaluation(
        status=fallback.status,
        is_sound=fallback.is_sound,
        diagnostics=(note, *fallback.diagnostics),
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
    soundness_timeout: float | None | Literal["default"] = "default",
) -> ModelEvaluationResult:
    """Evaluasi F11-F12. ``soundness_timeout='default'`` memakai
    ``soundness_timeout_seconds()``; ``None`` berarti tanpa batas waktu."""
    pm4py_version = str(getattr(pm4py, "__version__", "unknown"))

    try:
        event_log = to_pm4py_event_log(log_source)
        case_count, event_count = _count_log_items(event_log)
        log_error: str | None = None
    except Exception as exc:
        event_log = EventLog()
        case_count, event_count = 0, 0
        log_error = f"Gagal menyiapkan event log untuk evaluasi ({_format_exception(exc)})"

    timeout = (
        soundness_timeout_seconds() if soundness_timeout == "default" else soundness_timeout
    )
    soundness = evaluate_soundness(
        net, im, fm, timeout_seconds=timeout, fallback_timeout_seconds=timeout
    )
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