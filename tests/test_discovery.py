"""A2 - Uji core process discovery (F09)."""

import time

import pm4py
import pytest
from pm4py.objects.log.obj import EventLog
from pm4py.objects.petri_net.obj import Marking, PetriNet

import src.core.discovery as discovery_module
from src.core.discovery import (
    ALPHA,
    HEURISTICS,
    INDUCTIVE,
    DiscoveryError,
    DiscoveryResult,
    discover,
    format_parameters,
    results_to_frame,
    select_case_subset,
)
from src.core.evaluation import evaluate_model
from tests.test_ordering import build_empty_store, build_store


def sample_store():
    """Log kecil: A lalu (B || C) lalu D, plus satu varian dengan E."""
    return build_store({
        "c1": ["A", "B", "C", "D"],
        "c2": ["A", "C", "B", "D"],
        "c3": ["A", "B", "C", "D"],
        "c4": ["A", "C", "B", "E", "D"],
        "c5": ["A", "B", "C", "D"],
    })


@pytest.mark.parametrize("algorithm", [ALPHA, HEURISTICS, INDUCTIVE])
def test_discovery_returns_net_markings_and_metadata(algorithm):
    result = discover(sample_store(), algorithm)
    assert isinstance(result, DiscoveryResult)
    assert isinstance(result.net, PetriNet)
    assert isinstance(result.initial_marking, Marking) and result.initial_marking
    assert isinstance(result.final_marking, Marking) and result.final_marking
    assert result.algorithm == algorithm
    assert result.pm4py_version == pm4py.__version__
    assert result.duration_seconds >= 0
    assert (result.case_count, result.event_count) == (5, 21)
    assert result.total_case_count == 5 and result.subset_label is None
    assert {t.label for t in result.net.transitions if t.label} == {"A", "B", "C", "D", "E"}


def test_default_parameters_are_baseline():
    assert dict(discover(sample_store(), ALPHA).parameters) == {}
    assert dict(discover(sample_store(), HEURISTICS).parameters) == {
        "dependency_threshold": 0.5,
        "and_threshold": 0.65,
        "loop_two_threshold": 0.5,
    }
    assert dict(discover(sample_store(), INDUCTIVE).parameters) == {"noise_threshold": 0.0}
    assert format_parameters({}) == "default PM4Py"


def test_all_algorithms_receive_identical_log():
    store = sample_store()
    alpha = discover(store, ALPHA)
    heuristics = discover(store, HEURISTICS)
    inductive = discover(store, INDUCTIVE)
    assert alpha.log is heuristics.log is inductive.log is store.pm4py_log
    sequences = [[e["concept:name"] for e in trace] for trace in alpha.log]
    assert sequences[1] == ["A", "C", "B", "D"]  # urutan asli XES, bukan sort timestamp


def test_inductive_noise_zero_replays_every_trace():
    result = discover(sample_store(), INDUCTIVE)
    fitness = pm4py.fitness_token_based_replay(
        result.log, result.net, result.initial_marking, result.final_marking
    )
    assert fitness["log_fitness"] == pytest.approx(1.0)


def test_subset_is_deterministic_and_identical_for_all_algorithms():
    store = sample_store()
    alpha = discover(store, ALPHA, max_cases=3)
    heuristics = discover(store, HEURISTICS, max_cases=3)
    inductive = discover(store, INDUCTIVE, max_cases=3)
    ids = lambda r: [t.attributes["concept:name"] for t in r.log]  # noqa: E731
    assert ids(alpha) == ids(heuristics) == ids(inductive) == ["c1", "c2", "c3"]
    assert alpha.subset_label == heuristics.subset_label == inductive.subset_label
    assert "3 case pertama dari 5" in alpha.subset_label
    assert (alpha.case_count, alpha.total_case_count) == (3, 5)


def test_subset_larger_than_log_means_full_log():
    log = sample_store().pm4py_log
    same, label = select_case_subset(log, 999)
    assert same is log and label is None


def test_duration_measures_only_discovery_call(monkeypatch):
    real_call = discovery_module._call_pm4py

    def slow_call(*args, **kwargs):
        time.sleep(0.05)
        return real_call(*args, **kwargs)

    monkeypatch.setattr(discovery_module, "_call_pm4py", slow_call)
    result = discover(sample_store(), ALPHA)
    assert 0.05 <= result.duration_seconds < 1.0


def test_pm4py_exception_becomes_discovery_error(monkeypatch):
    def boom(*_args, **_kwargs):
        raise MemoryError("out of memory")

    monkeypatch.setattr(pm4py, "discover_petri_net_alpha", boom)
    with pytest.raises(DiscoveryError, match="Alpha Miner gagal: MemoryError: out of memory"):
        discover(sample_store(), ALPHA)


def test_invalid_inputs_raise_clear_errors():
    with pytest.raises(DiscoveryError, match="tidak dikenal"):
        discover(sample_store(), "unknown")
    with pytest.raises(DiscoveryError, match="kosong"):
        discover(build_empty_store(), INDUCTIVE)
    with pytest.raises(DiscoveryError, match="kosong"):
        discover(EventLog(), ALPHA)
    with pytest.raises(DiscoveryError, match="noise_threshold"):
        discover(sample_store(), INDUCTIVE, parameters={"noise_threshold": 2})
    with pytest.raises(DiscoveryError, match="dependency_threshold"):
        discover(sample_store(), HEURISTICS, parameters={"dependency_threshold": -0.1})
    with pytest.raises(DiscoveryError, match="tidak dikenal"):
        discover(sample_store(), HEURISTICS, parameters={"unexpected": 0.5})
    with pytest.raises(DiscoveryError, match="default"):
        discover(sample_store(), ALPHA, parameters={"foo": 1})
    with pytest.raises(DiscoveryError, match="minimal 1"):
        discover(sample_store(), ALPHA, max_cases=0)


def test_result_is_usable_by_evaluation_module():
    """Kontrak A2 -> A4: net/im/fm + log yang sama bisa langsung dievaluasi."""
    result = discover(sample_store(), INDUCTIVE)
    evaluation = evaluate_model(
        result.log,
        result.net,
        result.initial_marking,
        result.final_marking,
        model_name=result.model_name,
    )
    assert evaluation.soundness.status == "Sound"
    assert evaluation.fitness.status == "ok"
    assert evaluation.case_count == result.case_count
    assert evaluation.model_name == "Inductive Miner (noise_threshold=0.0)"


def test_metadata_and_history_frame():
    result = discover(sample_store(), ALPHA, max_cases=2)
    rows = dict(result.metadata_rows())
    assert rows["Versi PM4Py"] == pm4py.__version__
    assert rows["Fungsi PM4Py"] == "pm4py.discover_petri_net_alpha"
    assert "2 dari 5 case" in rows["Case dievaluasi"]
    frame = results_to_frame([result])
    assert frame.loc[0, "algoritma"] == "Alpha Miner"
    assert frame.loc[0, "case"] == 2
