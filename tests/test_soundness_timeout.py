
"""Uji batas waktu pemeriksaan soundness (F11) di proses terpisah."""

import pm4py
import pytest

import src.core.evaluation as evaluation
from src.core.evaluation import (
    DEFAULT_SOUNDNESS_TIMEOUT_SECONDS,
    check_soundness_by_reachability,
    evaluate_model,
    evaluate_soundness,
    soundness_timeout_seconds,
    to_pm4py_event_log,
)
from tests.test_evaluation import build_store, build_unsound_petri_net


def _inductive_model():
    store = build_store({"c1": ["A", "B", "C"], "c2": ["A", "C", "B"]})
    log = to_pm4py_event_log(store)
    net, im, fm = pm4py.discover_petri_net_inductive(log, noise_threshold=0.0)
    return store, net, im, fm


def test_subprocess_check_returns_sound_for_inductive_model():
    _store, net, im, fm = _inductive_model()
    result = evaluate_soundness(net, im, fm, timeout_seconds=60)
    assert result.status == "Sound" and result.is_sound is True


def test_subprocess_check_reads_tuple_boolean_as_not_sound():
    net, im, fm = build_unsound_petri_net()
    result = evaluate_soundness(net, im, fm, timeout_seconds=60)
    assert result.status == "Not Sound" and result.is_sound is False


def test_timeout_gives_na_with_reason_never_a_status():
    _store, net, im, fm = _inductive_model()
    # Proses anak tidak mungkin selesai dalam 1 ms (memuat PM4Py saja butuh detik).
    result = evaluate_soundness(net, im, fm, timeout_seconds=0.001)
    assert result.status == "N/A" and result.is_sound is None
    assert "melebihi batas waktu" in result.reason
    assert "0.001 detik" in result.reason


def test_timeout_in_evaluate_model_keeps_other_metrics():
    store, net, im, fm = _inductive_model()
    # batas sangat kecil: Woflan dan cadangan sama-sama tidak sempat selesai
    result = evaluate_model(store, net, im, fm, soundness_timeout=0.001)
    assert result.soundness.status == "N/A"
    assert "melebihi batas waktu" in result.soundness.diagnostic_text
    for metric in result.quality_metrics:
        assert metric.status == "ok" and metric.value is not None


def test_invalid_timeout_rejected():
    _store, net, im, fm = _inductive_model()
    with pytest.raises(ValueError):
        evaluate_soundness(net, im, fm, timeout_seconds=0)


def test_timeout_setting_from_environment(monkeypatch):
    monkeypatch.delenv("BPIC_SOUNDNESS_TIMEOUT", raising=False)
    assert soundness_timeout_seconds() == DEFAULT_SOUNDNESS_TIMEOUT_SECONDS
    monkeypatch.setenv("BPIC_SOUNDNESS_TIMEOUT", "30")
    assert soundness_timeout_seconds() == 30.0
    monkeypatch.setenv("BPIC_SOUNDNESS_TIMEOUT", "0")
    assert soundness_timeout_seconds() is None
    monkeypatch.setenv("BPIC_SOUNDNESS_TIMEOUT", "abc")
    assert soundness_timeout_seconds() == DEFAULT_SOUNDNESS_TIMEOUT_SECONDS


def test_default_evaluate_model_uses_configured_timeout(monkeypatch):
    seen = []
    real = evaluation.evaluate_soundness

    def spy(net, im, fm, *, timeout_seconds=None, fallback_timeout_seconds=None):
        seen.append((timeout_seconds, fallback_timeout_seconds))
        return real(net, im, fm, timeout_seconds=None)

    monkeypatch.setattr(evaluation, "evaluate_soundness", spy)
    monkeypatch.setenv("BPIC_SOUNDNESS_TIMEOUT", "45")
    store, net, im, fm = _inductive_model()
    evaluate_model(store, net, im, fm)
    assert seen == [(45.0, 45.0)]


# ---- cadangan reachability graph ------------------------------------------
def test_reachability_check_sound_for_inductive_model():
    _store, net, im, fm = _inductive_model()
    result = check_soundness_by_reachability(net, im, fm)
    assert result.status == "Sound"
    assert "reachability graph PM4Py" in result.diagnostic_text


def test_reachability_check_matches_woflan_on_unsound_net():
    net, im, fm = build_unsound_petri_net()
    assert evaluate_soundness(net, im, fm).status == "Not Sound"
    assert check_soundness_by_reachability(net, im, fm).status == "Not Sound"


def test_reachability_check_detects_dead_transition():
    from pm4py.objects.petri_net.obj import Marking, PetriNet
    from pm4py.objects.petri_net.utils import petri_utils

    net = PetriNet("dead")
    src, p1, p2, sink = (PetriNet.Place(n) for n in ("src", "p1", "p2", "sink"))
    for p in (src, p1, p2, sink):
        net.places.add(p)
    t_a, t_b, t_c, t_d = (PetriNet.Transition(n, n) for n in ("A", "B", "C", "D"))
    for t in (t_a, t_b, t_c, t_d):
        net.transitions.add(t)
    # pilihan A atau B; D butuh token dari kedua cabang -> tidak pernah aktif
    for a, b in ((src, t_a), (t_a, p1), (p1, t_c), (t_c, sink),
                 (src, t_b), (t_b, p2), (p1, t_d), (p2, t_d), (t_d, sink)):
        petri_utils.add_arc_from_to(a, b, net)
    im, fm = Marking({src: 1}), Marking({sink: 1})
    result = check_soundness_by_reachability(net, im, fm)
    assert result.status == "Not Sound"
    text = result.diagnostic_text
    assert "Dead transitions (1): D" in text
    assert "Option to complete dilanggar" in text
    assert evaluate_soundness(net, im, fm).status == "Not Sound"  # sama dengan Woflan


def test_reachability_check_rejects_non_workflow_net():
    from pm4py.objects.petri_net.obj import Marking, PetriNet
    from pm4py.objects.petri_net.utils import petri_utils

    net = PetriNet("loop_back")
    src, sink = PetriNet.Place("src"), PetriNet.Place("sink")
    net.places.update({src, sink})
    t_a, t_back = PetriNet.Transition("A", "A"), PetriNet.Transition("R", "R")
    net.transitions.update({t_a, t_back})
    for a, b in ((src, t_a), (t_a, sink), (sink, t_back), (t_back, src)):
        petri_utils.add_arc_from_to(a, b, net)
    result = check_soundness_by_reachability(net, Marking({src: 1}), Marking({sink: 1}))
    assert result.status == "Not Sound"
    assert "Bukan workflow net" in result.diagnostic_text


def test_woflan_timeout_falls_back_to_reachability():
    _store, net, im, fm = _inductive_model()
    result = evaluate_soundness(
        net, im, fm, timeout_seconds=0.001, fallback_timeout_seconds=60
    )
    assert result.status == "Sound" and result.is_sound is True
    text = result.diagnostic_text
    assert "pm4py.check_soundness (Woflan) melebihi batas waktu" in text
    assert "reachability graph PM4Py" in text
