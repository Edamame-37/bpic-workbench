"""Tahap 1 (revisi): analisis 11.7 / 11.22 / rework general-purpose.

Nama aktivitas bisa diatur dari parameter; default tetap nama BPIC17 sehingga
perilaku lama tidak berubah. Log di sini memakai aktivitas non-BPIC17.
"""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from src.core.activity_options import activity_choices, pick_defaults
from src.core.ex_11_7 import run_11_7
from src.core.ex_11_22 import RULE, build_rule, run_11_22
from tests.test_11_7 import build_empty_store, build_store

# Log bergaya rumah sakit (bukan BPIC17).
GENERIC = {
    "p1": [
        ("Registration", "2024-01-01 08:00"),
        ("Discharge", "2024-01-02 08:00"),
        ("Readmission", "2024-01-03 08:00"),
        ("Discharge", "2024-01-05 08:00"),
    ],
    "p2": [("Registration", "2024-02-01 08:00"), ("Transfer", "2024-02-02 08:00")],
    "p3": [
        ("Registration", "2024-03-01 08:00"),
        ("Complaint", "2024-03-01 09:00"),
        ("Observation", "2024-03-02 09:00"),
        ("Discharge", "2024-03-04 09:00"),
    ],
}


def _by_id(results):
    return {r.exercise_id: r for r in results}


# ------------------------------- 11.7 ------------------------------------ #
def test_11_7_accepts_custom_activity_names() -> None:
    res = _by_id(
        run_11_7(
            build_store(GENERIC),
            accepted="Discharge",
            refused="Complaint",
            cancelled="Transfer",
        )
    )
    assert res["11.7 A"].count == 3
    assert res["11.7 C"].case_ids == ["p1", "p3"]  # contains, case dihitung 1x
    assert res["11.7 D"].case_ids == ["p3"]
    assert res["11.7 E"].case_ids == ["p2"]  # event TERAKHIR = Transfer
    assert "Discharge" in res["11.7 C"].rule_description
    assert "Transfer" in res["11.7 E"].rule_description


def test_11_7_cancelled_means_last_event_only_for_custom_name() -> None:
    res = _by_id(
        run_11_7(build_store(GENERIC), accepted="Discharge", refused="Complaint", cancelled="Registration")
    )
    assert res["11.7 E"].count == 0  # Registration muncul, tapi tidak pernah terakhir


def test_11_7_defaults_equal_explicit_bpic17_names() -> None:
    store = build_store(
        {
            "c1": [("O_Refused", "2024-01-01 10:00"), ("O_Accepted", "2024-01-03 10:00")],
            "c2": [("A_Other", "2024-01-01 10:00"), ("O_Cancelled", "2024-01-02 10:00")],
        }
    )
    default = run_11_7(store)
    explicit = run_11_7(store, "O_Accepted", "O_Refused", "O_Cancelled")
    assert [(r.exercise_id, r.count, r.case_ids, r.rule_description) for r in default] == [
        (r.exercise_id, r.count, r.case_ids, r.rule_description) for r in explicit
    ]


def test_11_7_blank_activity_is_unavailable_not_zero() -> None:
    res = _by_id(run_11_7(build_store(GENERIC), accepted="", refused="Complaint", cancelled="Transfer"))
    assert res["11.7 C"].status == "unavailable"
    assert "belum dipilih" in res["11.7 C"].notes.lower()
    assert res["11.7 D"].status == "ok" and res["11.7 E"].status == "ok"
    assert res["11.7 A"].status == "ok"


def test_11_7_activity_absent_from_log_is_ok_zero_with_note() -> None:
    res = _by_id(run_11_7(build_store(GENERIC), accepted="Tidak Ada", refused="Complaint", cancelled="Transfer"))
    assert res["11.7 C"].status == "ok" and res["11.7 C"].count == 0
    assert "Tidak Ada" in res["11.7 C"].notes and "tidak ditemukan" in res["11.7 C"].notes


def test_11_7_empty_log_still_unavailable_with_custom_names() -> None:
    results = run_11_7(build_empty_store(), "X", "Y", "Z")
    assert [r.status for r in results] == ["unavailable"] * 5
    assert "X" in results[2].rule_description


# ------------------------------- 11.22 ----------------------------------- #
def test_11_22_custom_pair_is_eventually_follows_not_adjacent() -> None:
    r = run_11_22(build_store(GENERIC), "Complaint", "Discharge")
    assert r.status == "ok"
    assert r.case_ids == ["p3"]  # Complaint -> Observation -> Discharge (tidak bertetangga)
    assert r.count == 1 and r.denominator == 3
    assert r.percentage == pytest.approx(100.0 / 3)
    assert "Complaint" in r.rule_description and "Discharge" in r.rule_description


def test_11_22_order_matters_for_custom_pair() -> None:
    r = run_11_22(build_store(GENERIC), "Readmission", "Registration")
    assert r.status == "ok" and r.count == 0  # Registration tidak pernah SESUDAH Readmission


def test_11_22_default_rule_and_behaviour_unchanged() -> None:
    assert RULE == build_rule("O_Cancelled", "O_Accepted")
    store = build_store(
        {"c1": [("O_Cancelled", "2024-01-01 10:00"), ("X", "2024-01-02 10:00"), ("O_Accepted", "2024-01-03 10:00")]}
    )
    assert run_11_22(store).case_ids == ["c1"]
    assert run_11_22(store).rule_description == RULE


def test_11_22_blank_or_missing_activity_is_unavailable() -> None:
    blank = run_11_22(build_store(GENERIC), "", "Discharge")
    assert blank.status == "unavailable" and "belum dipilih" in blank.notes.lower()

    missing = run_11_22(build_store(GENERIC), "Complaint", "Tidak Ada")
    assert missing.status == "unavailable"
    assert "Tidak Ada" in missing.notes and missing.percentage is None


# --------------------------- activity_options ---------------------------- #
def test_activity_choices_sorted_by_frequency_then_name() -> None:
    choices = activity_choices(build_store(GENERIC))
    assert choices[0] in {"Discharge", "Registration"}  # masing-masing 3x
    assert choices[:2] == ["Discharge", "Registration"]
    assert set(choices) == {
        "Registration", "Discharge", "Readmission", "Transfer", "Complaint", "Observation",
    }
    assert activity_choices(None) == [] and activity_choices(build_empty_store()) == []


def test_pick_defaults_keeps_bpic17_names_only_when_log_looks_like_bpic17() -> None:
    defaults = ("O_Accepted", "O_Refused", "O_Cancelled")
    assert pick_defaults([], defaults) == list(defaults)  # log kosong / belum ada dataset
    assert pick_defaults(["O_Accepted", "A_Other"], defaults) == list(defaults)  # sebagian ada
    assert pick_defaults(["Registration", "Discharge"], defaults) == ["", "", ""]  # log lain


# ------------------------------ panel (Qt) ------------------------------- #
from PySide6.QtWidgets import QApplication  # noqa: E402

from src.gui.panels.exercise_11_7_panel import Exercise117Panel  # noqa: E402
from src.gui.panels.rework_panel import ReworkPanel  # noqa: E402
from src.gui.panels.sequence_panel import SequencePanel  # noqa: E402

_app = QApplication.instance() or QApplication([])


def test_11_7_panel_blank_defaults_for_generic_log_then_run_with_selection() -> None:
    panel = Exercise117Panel()
    panel.set_store(build_store(GENERIC))

    assert [c.value() for c in panel._activity_combos()] == ["", "", ""]
    assert panel.accepted_combo.findText("Discharge") >= 0

    panel.accepted_combo.setCurrentText("Discharge")
    panel.refused_combo.setCurrentText("Complaint")
    panel.cancelled_combo.setCurrentText("Transfer")
    panel.run()

    counts = [panel.summary.item(row, 2).text() for row in range(5)]
    assert counts == ["3", "3", "2", "1", "1"]


def test_11_7_panel_changing_parameter_discards_stale_results() -> None:
    panel = Exercise117Panel()
    panel.set_store(build_store(GENERIC))
    panel.accepted_combo.setCurrentText("Discharge")
    panel.refused_combo.setCurrentText("Complaint")
    panel.cancelled_combo.setCurrentText("Transfer")
    panel.run()
    assert panel.results()

    panel.accepted_combo.setCurrentText("Transfer")

    assert panel.results() == []
    assert panel.summary.item(0, 0) is None


def test_11_7_panel_keeps_bpic17_defaults_for_bpic17_like_log() -> None:
    panel = Exercise117Panel()
    panel.set_store(build_store({"c1": [("O_Refused", "2024-01-01 10:00"), ("O_Accepted", "2024-01-02 10:00")]}))

    assert [c.value() for c in panel._activity_combos()] == ["O_Accepted", "O_Refused", "O_Cancelled"]


def test_sequence_panel_runs_custom_pair_and_labels_timeline() -> None:
    panel = SequencePanel()
    panel.set_store(build_store(GENERIC))
    assert panel.first_combo.value() == "" and panel.then_combo.value() == ""

    panel.first_combo.setCurrentText("Complaint")
    panel.then_combo.setCurrentText("Discharge")
    panel.run()

    assert panel.count_label.text() == "Count: 1"
    assert "Complaint" in panel.cancel_step.label.text()
    assert "Discharge" in panel.accept_step.label.text()
    panel.table.selectRow(0)
    assert "Complaint" in panel.timeline.text() and "Discharge" in panel.timeline.text()


def test_sequence_panel_parameter_change_discards_result() -> None:
    panel = SequencePanel()
    panel.set_store(build_store(GENERIC))
    panel.first_combo.setCurrentText("Complaint")
    panel.then_combo.setCurrentText("Discharge")
    panel.run()
    assert panel.result is not None

    panel.then_combo.setCurrentText("Transfer")

    assert panel.result is None
    assert panel.count_label.text() == "Count: N/A"


def test_rework_panel_offers_all_activities_for_non_fraud_log() -> None:
    panel = ReworkPanel()
    panel.set_store(build_store(GENERIC))

    items = [panel.activity.itemText(i) for i in range(panel.activity.count())]
    assert set(items) == set(activity_choices(build_store(GENERIC)))
    assert panel.activity.currentText() == ""
