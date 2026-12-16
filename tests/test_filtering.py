"""tes core filtering a.1-a.7 (a2) pada xes sintetis mirip bpi challenge 2012."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import pm4py
import pytest
from pm4py.objects.log.obj import Event, EventLog, Trace

from src.core.filtering import (
    FILTER_ACTIVITY_PREFIX,
    FILTER_CASE_ACTIVITY,
    FILTER_CASE_ATTRIBUTE_RANGE,
    FILTER_LIFECYCLE,
    FILTER_START_END,
    FILTER_TIME_START_MONTH,
    FILTER_TOP_VARIANTS,
    FilterError,
    FilterRequest,
    apply_filter,
    export_filtered_xes,
)
from src.core.loader import load_event_log

cet = timezone(timedelta(hours=1))
cest = timezone(timedelta(hours=2))

# (case id, amount_req sebagai string seperti bpi 2012, daftar (aktivitas, lifecycle, waktu))
approved_tail = ["A_ACCEPTED", "O_SELECTED", "O_CREATED", "O_SENT", "O_ACCEPTED",
                 "A_APPROVED", "A_REGISTERED", "A_ACTIVATED"]


def _case(case_id, amount, start, activities):
    events = []
    ts = start
    for act in activities:
        if act.startswith("W_"):
            for lc in ("SCHEDULE", "START", "COMPLETE"):
                events.append((act, lc, ts))
                ts += timedelta(minutes=5)
        else:
            events.append((act, "COMPLETE", ts))
            ts += timedelta(hours=7)
    return case_id, amount, events


cases = [
    # dimulai 1 nov 00:30 +01:00 -> utc 31 okt (jebakan #2), disetujui, amount di batas
    _case("100", "10000", datetime(2011, 11, 1, 0, 30, tzinfo=cet),
          ["A_SUBMITTED", "A_PARTLYSUBMITTED", "A_PREACCEPTED", "W_Completeren aanvraag",
           *approved_tail]),
    # dimulai 29 nov, menyeberang ke desember, disetujui tanpa O_ACCEPTED (anomali a.4)
    _case("101", "20000", datetime(2011, 11, 29, 10, 0, tzinfo=cet),
          ["A_SUBMITTED", "A_PARTLYSUBMITTED", "A_PREACCEPTED", "A_ACCEPTED", "O_SENT",
           "A_APPROVED", "A_REGISTERED", "A_ACTIVATED", "A_FINALIZED", "A_CANCELLED"]),
    # "150000" sebagai teks ada di antara "10000" dan "20000" -> harus TIDAK ikut a.3
    _case("102", "150000", datetime(2011, 11, 5, 9, 0, tzinfo=cet),
          ["A_SUBMITTED", "A_PARTLYSUBMITTED", "A_DECLINED"]),
    _case("103", "5000", datetime(2011, 10, 31, 23, 30, tzinfo=cet),
          ["A_SUBMITTED", "A_PARTLYSUBMITTED", "A_DECLINED"]),
    _case("104", "12000", datetime(2011, 10, 2, 9, 0, tzinfo=cest),
          ["A_SUBMITTED", "A_PARTLYSUBMITTED", "A_PREACCEPTED", "A_DECLINED"]),
    _case("105", "15000", datetime(2011, 11, 10, 9, 0, tzinfo=cet),
          ["A_SUBMITTED", "A_PARTLYSUBMITTED", "A_DECLINED"]),
    _case("106", "3000", datetime(2011, 11, 12, 9, 0, tzinfo=cet),
          ["A_SUBMITTED", "A_PARTLYSUBMITTED", "A_PREACCEPTED", "W_Afhandelen leads",
           "A_CANCELLED"]),
]


def _write_synthetic_xes(path: Path) -> Path:
    log = EventLog()
    for case_id, amount, events in cases:
        trace = Trace(attributes={"concept:name": case_id, "AMOUNT_REQ": amount,
                                  "REG_DATE": events[0][2]})
        for act, lc, ts in events:
            trace.append(Event({"concept:name": act, "lifecycle:transition": lc,
                                "time:timestamp": ts, "org:resource": "112"}))
        log.append(trace)
    # aktivitas w_ yang hanya pernah dijadwalkan (hilang di a.2)
    log[5].append(Event({"concept:name": "W_Beoordelen fraude", "lifecycle:transition": "SCHEDULE",
                         "time:timestamp": datetime(2011, 11, 10, 23, 0, tzinfo=cet),
                         "org:resource": "112"}))
    pm4py.write_xes(log, str(path))
    return path


def _reference(xes_path: Path) -> dict:
    """versi ringkas skrip verifikasi bagian 5 panduan uas."""
    log = pm4py.read_xes(str(xes_path), return_legacy_log_object=True)
    ref = {}
    a1 = [[e for e in t if e["concept:name"].startswith("A_")] for t in log]
    ref["a1_cancelled"] = sum(1 for t in a1 if t and any(e["concept:name"] == "A_CANCELLED" for e in t))
    acts = {e["concept:name"] for t in log for e in t}
    acts_c = {e["concept:name"] for t in log for e in t if e["lifecycle:transition"].upper() == "COMPLETE"}
    ref["a2_disappeared"] = tuple(sorted(acts - acts_c))
    a3 = [t for t in log if 10000 <= float(t.attributes["AMOUNT_REQ"]) <= 20000]
    ref["a3"] = (len(a3), sum(1 for t in a3 if any(e["concept:name"] == "A_APPROVED" for e in t)))
    a4 = [t for t in log if any(e["concept:name"] == "A_APPROVED" for e in t)]
    ref["a4"] = tuple(t.attributes["concept:name"] for t in a4
                      if not any(e["concept:name"] == "O_ACCEPTED" for e in t))
    a5 = [t for t in a1 if t and t[0]["concept:name"] == "A_SUBMITTED" and t[-1]["concept:name"] == "A_DECLINED"]
    ref["a5"] = sum(1 for t in a5 if any(e["concept:name"] == "A_PREACCEPTED" for e in t))
    # a.6 dari data sumber (zona waktu asli), bukan dari pm4py yang sudah utc
    a6 = [evs for _, _, evs in cases if evs[0][2].year == 2011 and evs[0][2].month == 11]
    ref["a6"] = (len(a6), sum(1 for evs in a6 if any(
        ts.year > 2011 or (ts.year == 2011 and ts.month == 12) for _, _, ts in evs)))
    # versi skrip panduan (pm4py, ternyata utc)
    p6 = [t for t in log if t[0]["time:timestamp"].year == 2011 and t[0]["time:timestamp"].month == 11]
    ref["a6_pm4py_utc"] = len(p6)
    a7 = pm4py.filter_variants_top_k(log, k=5)
    ref["a7"] = (len(a7), sum(1 for t in a7 if any(e["concept:name"] == "A_DECLINED" for e in t)))
    return ref


@pytest.fixture(scope="module")
def synthetic(tmp_path_factory):
    path = _write_synthetic_xes(tmp_path_factory.mktemp("bpic") / "BPI_Challenge_2012.xes")
    return path, load_event_log(path), _reference(path)


def test_a1_activity_prefix_and_saved_sublog(synthetic, tmp_path):
    path, store, ref = synthetic
    result = apply_filter(store, FilterRequest(mode=FILTER_ACTIVITY_PREFIX))
    assert all(a.startswith("A_") for a in result.activities)
    assert result.case_count == len(cases)
    assert result.answer["case_count_with_target"] == ref["a1_cancelled"] == 2

    saved = export_filtered_xes(result.filtered_log, tmp_path / "BPIC2012_A.xes")
    reread = pm4py.read_xes(str(saved), return_legacy_log_object=True)
    assert len(reread) == result.case_count
    assert sum(len(t) for t in reread) == result.event_count
    # atribut trace dan zona waktu asli ikut tersimpan
    assert reread[0].attributes["AMOUNT_REQ"] == "10000"
    assert 'value="2011-11-01T00:30:00+01:00"' in saved.read_text()


def test_a2_lifecycle(synthetic):
    _, store, ref = synthetic
    result = apply_filter(store, FilterRequest(mode=FILTER_LIFECYCLE))
    assert result.answer["disappeared_activities"] == ref["a2_disappeared"] == ("W_Beoordelen fraude",)
    assert result.activity_count == store.metadata["activity_count"] - 1


def test_a3_numeric_range_inclusive(synthetic):
    _, store, ref = synthetic
    result = apply_filter(store, FilterRequest(mode=FILTER_CASE_ATTRIBUTE_RANGE))
    assert (result.answer["group_case_count"], result.answer["target_case_count"]) == ref["a3"] == (4, 2)
    assert "102" not in set(result.events_df["case:concept:name"])  # "150000" tidak ikut
    assert result.answer["percentage"] == 50.0


def test_a4_case_activity_keeps_all_events(synthetic):
    _, store, ref = synthetic
    result = apply_filter(store, FilterRequest(mode=FILTER_CASE_ACTIVITY))
    assert result.answer["missing_case_ids"] == ref["a4"] == ("101",)
    assert any(a.startswith("O_") for a in result.activities)
    assert list(result.evidence_df["case_id"]) == ["101"]


def test_a5_on_saved_sublog(synthetic, tmp_path):
    _, store, ref = synthetic
    a1 = apply_filter(store, FilterRequest(mode=FILTER_ACTIVITY_PREFIX))
    sub_store = load_event_log(export_filtered_xes(a1.filtered_log, tmp_path / "BPIC2012_A.xes"))
    result = apply_filter(sub_store, FilterRequest(mode=FILTER_START_END))
    assert result.answer["case_count_with_check"] == ref["a5"] == 1
    assert not result.warnings

    on_original = apply_filter(store, FilterRequest(mode=FILTER_START_END))
    assert on_original.warnings  # peringatan bila bukan bpic2012_a.xes


def test_a6_original_timezone(synthetic):
    _, store, ref = synthetic
    result = apply_filter(store, FilterRequest(mode=FILTER_TIME_START_MONTH))
    assert (result.answer["group_case_count"], result.answer["after_month_case_count"]) == ref["a6"]
    cases_kept = set(result.events_df["case:concept:name"])
    assert "100" in cases_kept  # 1 nov 00:30 +01:00 tetap november
    assert "103" not in cases_kept  # 31 okt 23:30 +01:00 tetap oktober
    assert list(result.evidence_df["case_id"]) == ["101"]
    # bukti bahwa membaca lewat pm4py (utc) memberi jumlah case berbeda
    assert ref["a6"][0] == 5 and ref["a6_pm4py_utc"] == 4
    # semua event case 101 (termasuk desember) dipertahankan
    assert (result.events_df["case:concept:name"] == "101").sum() == 10


def test_a6_uses_raw_timestamp_column_from_loader(synthetic):
    _, store, _ = synthetic
    from src.core.event_store import EventStore

    events = store.events.copy()
    events["_raw_timestamp"] = events["time:timestamp"].dt.tz_convert("Europe/Amsterdam")
    events["case:AMOUNT_REQ"] = "10000"
    meta = dict(store.metadata, file_path="")
    alt = EventStore(events=events, case_durations=store.case_durations, metadata=meta)
    result = apply_filter(alt, FilterRequest(mode=FILTER_TIME_START_MONTH))
    assert "100" in set(result.events_df["case:concept:name"])
    a3 = apply_filter(alt, FilterRequest(mode=FILTER_CASE_ATTRIBUTE_RANGE))
    assert a3.answer["group_case_count"] == len(cases)


def test_a7_top_variants(synthetic):
    _, store, ref = synthetic
    result = apply_filter(store, FilterRequest(mode=FILTER_TOP_VARIANTS))
    assert (result.answer["top_case_count"], result.answer["target_case_count"]) == ref["a7"]
    assert result.variant_count <= 5


def test_filters_do_not_mutate_store(synthetic):
    _, store, _ = synthetic
    before = store.events.copy()
    for mode in (FILTER_ACTIVITY_PREFIX, FILTER_LIFECYCLE, FILTER_TOP_VARIANTS):
        apply_filter(store, FilterRequest(mode=mode))
    pd.testing.assert_frame_equal(store.events, before)


def test_invalid_requests(synthetic):
    _, store, _ = synthetic
    with pytest.raises(FilterError):
        apply_filter(store, FilterRequest(mode="nope"))
    with pytest.raises(FilterError):
        apply_filter(store, FilterRequest(mode=FILTER_CASE_ATTRIBUTE_RANGE, min_value=5, max_value=1))
    with pytest.raises(FilterError):
        apply_filter(store, FilterRequest(mode=FILTER_ACTIVITY_PREFIX, activity_prefix="Z_"))
