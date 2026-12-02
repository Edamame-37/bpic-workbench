from __future__ import annotations

import pandas as pd
import pm4py
from pm4py.objects.petri_net.obj import Marking, PetriNet
from pm4py.objects.petri_net.utils import petri_utils
import pytest

from src.core.cycle_time import compute_case_durations
from src.core.event_store import EventStore
from src.core.evaluation import (
    QualityMetric,
    SoundnessEvaluation,
    evaluate_fitness,
    evaluate_model,
    evaluate_soundness,
    to_pm4py_event_log,
)


def build_store(
    cases: dict[str, list[str]],
    *,
    same_timestamp: bool = False,
    shuffle: bool = False,
) -> EventStore:
    # membuat EventStore sintetis dari peta
    rows: list[dict[str, object]] = []
    row_id = 0
    base_ts = pd.Timestamp("2026-01-01T08:00:00Z")

    for case_id, activities in cases.items():
        for pos, activity in enumerate(activities):
            rows.append(
                {
                    "case:concept:name": case_id,
                    "concept:name": activity,
                    "time:timestamp": (
                        base_ts if same_timestamp else base_ts + pd.Timedelta(minutes=pos)
                    ),
                    "lifecycle:transition": "complete",
                    "org:resource": "R01",
                    "_trace_pos": pos,
                    "_row_id": row_id,
                }
            )
            row_id += 1

    events = pd.DataFrame(rows)
    if shuffle:
        events = events.sample(frac=1, random_state=42).reset_index(drop=True)

    return EventStore(
        events=events,
        case_durations=compute_case_durations(events),
        metadata={"dataset_name": "synthetic_eval"},
    )


def build_empty_store() -> EventStore:
    events = pd.DataFrame(
        {
            "case:concept:name": pd.Series(dtype="object"),
            "concept:name": pd.Series(dtype="object"),
            "time:timestamp": pd.Series(dtype="datetime64[ns, UTC]"),
            "_trace_pos": pd.Series(dtype="int64"),
            "_row_id": pd.Series(dtype="int64"),
        }
    )
    return EventStore(
        events=events,
        case_durations=compute_case_durations(events),
        metadata={"dataset_name": "empty_eval"},
    )


def build_unsound_petri_net() -> tuple[PetriNet, Marking, Marking]:
    net = PetriNet("unsound_two_sinks")
    p_start = PetriNet.Place("p_start")
    p_sink_1 = PetriNet.Place("p_sink_1")
    p_sink_2 = PetriNet.Place("p_sink_2")
    t_a = PetriNet.Transition("t_a", "Start")

    net.places.update({p_start, p_sink_1, p_sink_2})
    net.transitions.add(t_a)

    petri_utils.add_arc_from_to(p_start, t_a, net)
    petri_utils.add_arc_from_to(t_a, p_sink_1, net)
    petri_utils.add_arc_from_to(t_a, p_sink_2, net)

    im = Marking({p_start: 1})
    fm = Marking({p_sink_1: 1})
    return net, im, fm


# Kontrak Data & Anti-Zero Invariant 


def test_contract_na_metric_forbids_zero_or_numeric_value() -> None:
    with pytest.raises(ValueError, match="wajib bernilai None"):
        QualityMetric(dimension="Fitness", value=0.0, status="na", reason="gagal")

    with pytest.raises(ValueError, match="wajib menyertakan alasan"):
        QualityMetric(dimension="Fitness", value=None, status="na", reason="   ")


def test_contract_soundness_status_matches_boolean() -> None:
    with pytest.raises(ValueError):
        SoundnessEvaluation(status="Sound", is_sound=False)
    with pytest.raises(ValueError):
        SoundnessEvaluation(status="Not Sound", is_sound=True)
    with pytest.raises(ValueError):
        SoundnessEvaluation(status="N/A", is_sound=False)


# F11: Correctness / Soundness


def test_soundness_on_inductive_miner_model_is_sound() -> None:
    store = build_store(
        {
            "c1": ["Start", "Approve", "End"],
            "c2": ["Start", "Reject", "End"],
        }
    )
    event_log = to_pm4py_event_log(store)
    net, im, fm = pm4py.discover_petri_net_inductive(event_log, noise_threshold=0.0)

    res = evaluate_soundness(net, im, fm)
    assert res.status == "Sound"
    assert res.is_sound is True
    assert res.diagnostic_text != ""


def test_soundness_on_unsound_net_reads_tuple_boolean_as_not_sound() -> None:
    net, im, fm = build_unsound_petri_net()

    res = evaluate_soundness(net, im, fm)
    assert res.status == "Not Sound"
    assert res.is_sound is False
    assert "sink" in res.diagnostic_text.lower() or len(res.diagnostics) > 0


def test_soundness_handles_plain_bool_and_tuple_variants(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    net, im, fm = build_unsound_petri_net()

    monkeypatch.setattr(pm4py, "check_soundness", lambda *_: False)
    res_bool = evaluate_soundness(net, im, fm)
    assert res_bool.status == "Not Sound"
    assert res_bool.is_sound is False

    monkeypatch.setattr(
        pm4py,
        "check_soundness",
        lambda *_: (False, {"diagnostic_messages": ["Model memiliki deadlock."]}),
    )
    res_tuple = evaluate_soundness(net, im, fm)
    assert res_tuple.status == "Not Sound"
    assert res_tuple.is_sound is False
    assert "deadlock" in res_tuple.diagnostic_text.lower()


def test_soundness_returns_na_with_reason_when_pm4py_raises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    net, im, fm = build_unsound_petri_net()

    def _boom(*_args: object) -> object:
        raise RuntimeError("Simulasi kegagalan solver soundness")

    monkeypatch.setattr(pm4py, "check_soundness", _boom)
    res = evaluate_soundness(net, im, fm)
    assert res.status == "N/A"
    assert res.is_sound is None
    assert "Simulasi kegagalan solver soundness" in res.diagnostic_text


# F12: Empat Dimensi Kualitas Model


def test_evaluate_model_computes_all_dimensions_for_alpha_and_inductive() -> None:
    store = build_store(
        {
            "c1": ["Register", "Examine", "Discharge"],
            "c2": ["Register", "LabTest", "Discharge"],
            "c3": ["Register", "Examine", "Discharge"],
        }
    )
    event_log = to_pm4py_event_log(store)

    net_im, im_im, fm_im = pm4py.discover_petri_net_inductive(
        event_log, noise_threshold=0.0
    )
    res_im = evaluate_model(
        store, net_im, im_im, fm_im, model_name="Inductive Miner"
    )

    assert res_im.model_name == "Inductive Miner"
    assert res_im.pm4py_version == pm4py.__version__
    assert res_im.case_count == 3
    assert res_im.event_count == 9
    assert res_im.soundness.status == "Sound"
    for metric in res_im.quality_metrics:
        assert metric.status == "ok"
        assert metric.value is not None
        assert 0.0 <= metric.value <= 1.0
        assert metric.format_value() != "N/A"

    net_am, im_am, fm_am = pm4py.discover_petri_net_alpha(event_log)
    res_am = evaluate_model(store, net_am, im_am, fm_am, model_name="Alpha Miner")
    assert res_am.case_count == 3
    assert len(res_am.quality_metrics) == 4
    for metric in res_am.quality_metrics:
        assert metric.status == "ok"
        assert metric.value is not None


def test_fitness_strictly_uses_log_fitness_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = build_store({"c1": ["A", "B"]})
    event_log = to_pm4py_event_log(store)
    net, im, fm = pm4py.discover_petri_net_inductive(event_log, noise_threshold=0.0)

    monkeypatch.setattr(
        pm4py,
        "fitness_token_based_replay",
        lambda *_: {
            "log_fitness": 0.8125,
            "average_trace_fitness": 0.5000,
            "percentage_of_fitting_traces": 25.0,
        },
    )

    fitness = evaluate_fitness(event_log, net, im, fm)
    assert fitness.status == "ok"
    assert fitness.value == pytest.approx(0.8125)
    assert fitness.format_value(4) == "0.8125"
    assert fitness.details["average_trace_fitness"] == pytest.approx(0.5000)


# ---- Penanganan Gagal (N/A, Bukan 0) & Isolasi Metrik ----------------------


def test_single_metric_failure_becomes_na_without_affecting_other_metrics(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = build_store({"c1": ["A", "B"], "c2": ["A", "B"]})
    event_log = to_pm4py_event_log(store)
    net, im, fm = pm4py.discover_petri_net_inductive(event_log, noise_threshold=0.0)

    def _fail_precision(*_args: object) -> float:
        raise ValueError("Token replay precision gagal pada transisi silent")

    monkeypatch.setattr(pm4py, "precision_token_based_replay", _fail_precision)

    res = evaluate_model(store, net, im, fm)
    assert res.precision.status == "na"
    assert res.precision.value is None  # Tidak boleh diganti 0!
    assert res.precision.format_value() == "N/A"
    assert "Token replay precision gagal" in res.precision.reason

    # Metrik lain tetap berhasil dihitung
    assert res.soundness.status == "Sound"
    assert res.fitness.status == "ok" and res.fitness.value is not None
    assert res.generalization.status == "ok" and res.generalization.value is not None
    assert res.simplicity.status == "ok" and res.simplicity.value is not None


def test_missing_petri_net_returns_all_na_and_never_zero() -> None:
    store = build_store({"c1": ["A", "B"]})
    res = evaluate_model(store, None, None, None)

    assert res.soundness.status == "N/A"
    assert res.soundness.is_sound is None
    for metric in res.quality_metrics:
        assert metric.status == "na"
        assert metric.value is None
        assert metric.format_value() == "N/A"
        assert metric.reason != ""


def test_empty_event_store_marks_log_dependent_metrics_na() -> None:
    non_empty = build_store({"c1": ["A", "B"]})
    net, im, fm = pm4py.discover_petri_net_inductive(
        to_pm4py_event_log(non_empty), noise_threshold=0.0
    )

    empty_store = build_empty_store()
    res = evaluate_model(empty_store, net, im, fm)

    assert res.case_count == 0
    assert res.event_count == 0
    assert res.soundness.status == "Sound"
    assert res.simplicity.status == "ok"

    for log_metric in (res.fitness, res.precision, res.generalization):
        assert log_metric.status == "na"
        assert log_metric.value is None
        assert "kosong" in log_metric.reason.lower()


# Konsistensi Urutan Event
def test_identical_timestamps_preserve_trace_pos_order_in_evaluation() -> None:
    ordered_store = build_store({"c1": ["Step1", "Step2", "Step3"]})
    net, im, fm = pm4py.discover_petri_net_alpha(to_pm4py_event_log(ordered_store))

    shuffled_same_ts = build_store(
        {"c1": ["Step1", "Step2", "Step3"]},
        same_timestamp=True,
        shuffle=True,
    )
    res = evaluate_model(shuffled_same_ts, net, im, fm)

    assert res.fitness.status == "ok"
    assert res.fitness.value == pytest.approx(1.0)