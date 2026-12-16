"""Tests for A1 Data Foundation: XES loader, EventStore, overview, panel, and worker."""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pandas as pd
import pytest
from PySide6.QtCore import QThread, Qt
from PySide6.QtWidgets import QApplication

from src.core.ex_11_7 import run_11_7
from src.core.ex_11_15_18 import run_11_15, run_11_18
from src.core.loader import EventLogLoadError, load_event_log
from src.core.overview import get_overview
from src.gui.panels.dataset_panel import DatasetPanel
from src.gui.panels.overview_panel import OverviewPanel
from src.gui.worker import WorkerManager

_app = QApplication.instance() or QApplication([])


def _write_xes(tmp_path: Path, name: str, traces_xml: str) -> Path:
    xes_path = tmp_path / name
    content = (
        '<?xml version="1.0" encoding="UTF-8" ?>\n'
        '<log xes.version="1.0" xes.features="nested-attributes" '
        'xmlns="http://www.xes-standard.org/">\n'
        '  <extension name="Concept" prefix="concept" '
        'uri="http://www.xes-standard.org/concept.xesext"/>\n'
        '  <extension name="Time" prefix="time" '
        'uri="http://www.xes-standard.org/time.xesext"/>\n'
        '  <extension name="Lifecycle" prefix="lifecycle" '
        'uri="http://www.xes-standard.org/lifecycle.xesext"/>\n'
        '  <extension name="Organizational" prefix="org" '
        'uri="http://www.xes-standard.org/org.xesext"/>\n'
        f"{traces_xml}"
        "</log>\n"
    )
    xes_path.write_text(content, encoding="utf-8")
    return xes_path


def _trace_xml(case_id: str | None, events: list[dict[str, str]]) -> str:
    attrs = (
        f'    <string key="concept:name" value="{case_id}"/>\n'
        if case_id is not None
        else ""
    )
    event_blocks = []
    for ev in events:
        lines = ["    <event>"]
        for key, value in ev.items():
            tag = "date" if key == "time:timestamp" else "string"
            lines.append(f'      <{tag} key="{key}" value="{value}"/>')
        lines.append("    </event>")
        event_blocks.append("\n".join(lines))
    return f"  <trace>\n{attrs}" + "\n".join(event_blocks) + "\n  </trace>\n"


def test_t11_preserves_xes_trace_order_for_equal_timestamps(tmp_path: Path) -> None:
    traces = _trace_xml(
        "C001",
        [
            {
                "concept:name": "O_Cancelled",
                "time:timestamp": "2026-01-01T08:00:00+00:00",
                "lifecycle:transition": "complete",
                "org:resource": "U01",
            },
            {
                "concept:name": "O_Accepted",
                "time:timestamp": "2026-01-01T08:00:00+00:00",
                "lifecycle:transition": "complete",
                "org:resource": "U01",
            },
        ],
    )
    path = _write_xes(tmp_path, "equal_ts.xes", traces)

    store = load_event_log(path)
    case_events = store.events[store.events["case:concept:name"] == "C001"]

    assert case_events["time:timestamp"].nunique() == 1
    assert case_events["_trace_pos"].tolist() == [0, 1]
    assert case_events["concept:name"].tolist() == ["O_Cancelled", "O_Accepted"]
    assert store.events["_row_id"].is_unique


def test_leading_zero_case_ids_are_not_merged(tmp_path: Path) -> None:
    traces = _trace_xml(
        "00123",
        [
            {
                "concept:name": "O_Accepted",
                "time:timestamp": "2026-01-01T08:00:00+00:00",
            }
        ],
    ) + _trace_xml(
        "123",
        [
            {
                "concept:name": "O_Refused",
                "time:timestamp": "2026-01-02T08:00:00+00:00",
            }
        ],
    )
    path = _write_xes(tmp_path, "leading_zeros.xes", traces)

    store = load_event_log(path)
    assert sorted(store.case_durations["case:concept:name"].tolist()) == ["00123", "123"]
    assert store.metadata["case_count"] == 2


def test_optional_lifecycle_and_resource_missing_still_imports(tmp_path: Path) -> None:
    traces = _trace_xml(
        "C1",
        [
            {
                "concept:name": "W_Assess potential fraud",
                "time:timestamp": "2026-01-01T08:00:00+00:00",
            },
            {
                "concept:name": "W_Assess potential fraud",
                "time:timestamp": "2026-01-01T09:00:00+00:00",
            },
        ],
    )
    path = _write_xes(tmp_path, "minimal_attrs.xes", traces)

    store = load_event_log(path)
    assert store.metadata["has_lifecycle"] is False
    assert store.metadata["has_resource"] is False
    assert store.metadata["warnings"]

    r15 = run_11_15(store, "W_Assess potential fraud")
    r18 = run_11_18(store, "W_Assess potential fraud")
    assert r15.status == "unavailable"
    assert r18.status == "unavailable"


def test_t13_missing_file_or_corrupt_xes_raises_structured_error(tmp_path: Path) -> None:
    with pytest.raises(EventLogLoadError, match="tidak ditemukan"):
        load_event_log(tmp_path / "does_not_exist.xes")

    corrupt = tmp_path / "corrupt.xes"
    corrupt.write_text("<not-valid-xml", encoding="utf-8")
    with pytest.raises(EventLogLoadError):
        load_event_log(corrupt)


def test_t13_missing_required_attributes_rejected(tmp_path: Path) -> None:
    missing_activity = _trace_xml(
        "C1",
        [{"time:timestamp": "2026-01-01T08:00:00+00:00"}],
    )
    path = _write_xes(tmp_path, "missing_act.xes", missing_activity)
    with pytest.raises(EventLogLoadError, match="concept:name"):
        load_event_log(path)

    missing_case_id = _trace_xml(
        None,
        [
            {
                "concept:name": "O_Accepted",
                "time:timestamp": "2026-01-01T08:00:00+00:00",
            }
        ],
    )
    path_no_case = _write_xes(tmp_path, "missing_case.xes", missing_case_id)
    with pytest.raises(EventLogLoadError, match="case:concept:name"):
        load_event_log(path_no_case)


def test_t15_empty_log_handled_without_divide_by_zero(tmp_path: Path) -> None:
    path = _write_xes(tmp_path, "empty.xes", "")

    store = load_event_log(path)
    overview = get_overview(store)
    results_11_7 = run_11_7(store)

    assert store.metadata["is_empty"] is True
    assert overview.status == "empty"
    assert overview.total_cases == 0
    assert overview.total_events == 0
    assert overview.mean_cycle_time_days is None
    assert all(res.status == "unavailable" for res in results_11_7)


def test_reimport_same_file_is_deterministic(tmp_path: Path) -> None:
    traces = _trace_xml(
        "C1",
        [
            {
                "concept:name": "A_Create",
                "time:timestamp": "2026-01-01T00:00:00+00:00",
            },
            {
                "concept:name": "O_Accepted",
                "time:timestamp": "2026-01-03T00:00:00+00:00",
            },
        ],
    )
    path = _write_xes(tmp_path, "reimport.xes", traces)

    first = load_event_log(path)
    second = load_event_log(path)

    assert first.metadata["sha256"] == second.metadata["sha256"]
    assert first.metadata["case_count"] == second.metadata["case_count"] == 1
    assert first.metadata["event_count"] == second.metadata["event_count"] == 2
    pd.testing.assert_frame_equal(first.events, second.events)
    pd.testing.assert_frame_equal(first.case_durations, second.case_durations)


def test_get_overview_computes_kpis_and_mean_cycle_time(tmp_path: Path) -> None:
    traces = _trace_xml(
        "C1",
        [
            {
                "concept:name": "A_Create",
                "time:timestamp": "2026-01-01T00:00:00+00:00",
            },
            {
                "concept:name": "O_Accepted",
                "time:timestamp": "2026-01-03T00:00:00+00:00",
            },
        ],
    ) + _trace_xml(
        "C2",
        [
            {
                "concept:name": "A_Create",
                "time:timestamp": "2026-01-02T00:00:00+00:00",
            }
        ],
    )
    path = _write_xes(tmp_path, "overview.xes", traces)
    store = load_event_log(path)

    summary = get_overview(store)

    assert summary.status == "ok"
    assert summary.total_cases == 2
    assert summary.total_events == 3
    assert summary.total_activities == 2
    assert summary.mean_cycle_time_days == pytest.approx(1.0)
    assert summary.activity_frequencies["activity"].tolist() == ["A_Create", "O_Accepted"]
    assert summary.activity_frequencies["count"].tolist() == [2, 1]


def test_overview_panel_flow_search_and_open_case(synthetic_store) -> None:
    panel = OverviewPanel()
    received: list[tuple[str, list[object]]] = []
    panel.open_case_requested.connect(
        lambda case_id, row_ids: received.append((case_id, row_ids))
    )

    panel.set_store(synthetic_store)
    assert panel.total_cases_label.text() == "2"
    assert panel.total_events_label.text() == "3"
    assert panel.mean_cycle_time_label.text() == "0.0000 hari"

    panel.search.setText("C002")
    assert panel.cases.model().rowCount() == 1
    assert (
        panel.cases.model().data(
            panel.cases.model().index(0, 0), Qt.ItemDataRole.DisplayRole
        )
        == "C002"
    )

    panel.cases.selectRow(0)
    assert panel.open_button.isEnabled()
    panel.open_button.click()
    assert received == [("C002", [])]

    panel.set_store(None)
    assert panel.total_cases_label.text() == "N/A"
    assert panel.cases.model().rowCount() == 0


def test_overview_panel_ignores_late_worker_result_after_switch(
    synthetic_store,
) -> None:
    pending_jobs = []

    def runner(job, on_done):
        pending_jobs.append((job, on_done))

    panel = OverviewPanel(runner=runner)
    panel.set_store(synthetic_store)
    job, on_done = pending_jobs[0]

    panel.set_store(None)
    on_done(job())

    assert panel.overview() is None
    assert panel.total_cases_label.text() == "N/A"
    assert panel.status.text() == "Belum ada dataset aktif."


def test_worker_manager_executes_job_and_delivers_result() -> None:
    manager = WorkerManager()
    results: list[int] = []
    errors: list[Exception] = []

    manager.run(
        lambda: 21 * 2,
        results.append,
        on_error=errors.append,
    )
    assert manager.wait_all(5000)
    _app.processEvents()

    assert results == [42]
    assert errors == []
    assert not manager.is_busy()


def test_worker_callbacks_are_dispatched_on_gui_thread() -> None:
    manager = WorkerManager()
    callback_threads = []

    manager.run(
        QThread.currentThread,
        lambda worker_thread: callback_threads.append(
            (worker_thread, QThread.currentThread())
        ),
    )
    assert manager.wait_all(5000)
    _app.processEvents()

    assert len(callback_threads) == 1
    worker_thread, callback_thread = callback_threads[0]
    assert worker_thread is not _app.thread()
    assert callback_thread is _app.thread()


def test_worker_error_callback_is_dispatched_on_gui_thread() -> None:
    manager = WorkerManager()
    callback_threads = []

    def failing_job():
        raise RuntimeError("synthetic worker failure")

    manager.run(
        failing_job,
        lambda _result: None,
        on_error=lambda error: callback_threads.append(
            (error, QThread.currentThread())
        ),
    )
    assert manager.wait_all(5000)
    _app.processEvents()

    assert len(callback_threads) == 1
    error, callback_thread = callback_threads[0]
    assert str(error) == "synthetic worker failure"
    assert callback_thread is _app.thread()


def test_dataset_panel_loads_and_clears_store(synthetic_store) -> None:
    panel = DatasetPanel(loader=lambda _path: synthetic_store)
    changes = []
    panel.store_changed.connect(changes.append)

    panel.load_path("synthetic.xes")

    assert changes == [None, synthetic_store]
    assert panel.store() is synthetic_store
    assert panel.status.text() == "Dataset berhasil dimuat."

    panel.clear()
    assert panel.store() is None
    assert changes[-1] is None


def test_dataset_panel_invalid_load_removes_previous_store(synthetic_store) -> None:
    def loader(path):
        if str(path) == "invalid.xes":
            raise ValueError("invalid dataset")
        return synthetic_store

    panel = DatasetPanel(loader=loader)
    changes = []
    panel.store_changed.connect(changes.append)
    panel.load_path("valid.xes")

    panel.load_path("invalid.xes")

    assert panel.store() is None
    assert changes[-1] is None
    assert "invalid dataset" in panel.status.text()


def test_dataset_panel_ignores_stale_loader_result(synthetic_store) -> None:
    pending = []

    def runner(job, on_done):
        pending.append((job, on_done))

    second_store = type(synthetic_store)(
        synthetic_store.events,
        synthetic_store.case_durations,
        {**synthetic_store.metadata, "dataset_name": "second"},
    )
    stores = {
        "first.xes": synthetic_store,
        "second.xes": second_store,
    }
    panel = DatasetPanel(runner=runner, loader=lambda path: stores[str(path)])

    panel.load_path("first.xes")
    panel.load_path("second.xes")
    first_job, first_done = pending[0]
    second_job, second_done = pending[1]
    first_done(first_job())
    second_done(second_job())

    assert panel.store() is second_store
    assert "second" in panel.metadata.text()


def test_overview_panel_recovers_from_worker_job_error(
    synthetic_store,
    monkeypatch,
) -> None:
    def fail_overview(_store):
        raise RuntimeError("overview failure")

    monkeypatch.setattr("src.gui.panels.overview_panel.get_overview", fail_overview)
    panel = OverviewPanel(runner=lambda job, on_done: on_done(job()))

    panel.set_store(synthetic_store)

    assert panel.overview() is None
    assert panel.status.text() == "Gagal memuat overview: overview failure"


# --------------------------------------------------------------------------- #
# F08 (Tahap 2): general-purpose import, pm4py_log, key attributes, panel      #
# --------------------------------------------------------------------------- #

import gzip

GENERIC_ACTIVITIES = ["ER Registration", "ER Triage", "IV Antibiotics", "Release A"]


def _generic_traces() -> str:
    """Log non-BPIC17 (mirip Sepsis): tanpa org:resource, timestamp identik dalam satu trace."""
    t = "2026-02-01T10:00:00+01:00"
    return _trace_xml(
        "S10",
        [
            {"concept:name": "ER Registration", "time:timestamp": t, "lifecycle:transition": "complete"},
            {"concept:name": "ER Triage", "time:timestamp": t, "lifecycle:transition": "complete"},
            {"concept:name": "IV Antibiotics", "time:timestamp": "2026-02-01T11:00:00+01:00"},
        ],
    ) + _trace_xml(
        "S02",
        [
            {"concept:name": "ER Registration", "time:timestamp": "2026-02-02T09:00:00+01:00"},
            {"concept:name": "Release A", "time:timestamp": "2026-02-02T12:00:00+01:00"},
        ],
    )


def test_f08_generic_log_without_bpic17_names_loads(tmp_path: Path) -> None:
    store = load_event_log(_write_xes(tmp_path, "generic.xes", _generic_traces()))

    assert store.metadata["case_count"] == 2
    assert store.metadata["event_count"] == 5
    assert store.metadata["activity_count"] == 4
    assert set(store.metadata["activities"]) == set(GENERIC_ACTIVITIES)
    assert store.metadata["has_resource"] is False


def test_f08_key_attributes_mapping_is_exposed(tmp_path: Path) -> None:
    store = load_event_log(_write_xes(tmp_path, "generic.xes", _generic_traces()))

    assert store.metadata["key_attributes"] == {
        "case_id": "case:concept:name",
        "activity": "concept:name",
        "timestamp": "time:timestamp",
    }
    assert "_trace_pos" in store.metadata["event_order"]


def test_f08_pm4py_log_keeps_xes_order_and_counts(tmp_path: Path) -> None:
    store = load_event_log(_write_xes(tmp_path, "generic.xes", _generic_traces()))

    log = store.pm4py_log

    # urutan case = urutan kemunculan di XES (S10 dulu, bukan S02)
    assert [trace.attributes["concept:name"] for trace in log] == ["S10", "S02"]
    # urutan event dipertahankan walau timestamp identik
    assert [e["concept:name"] for e in log[0]] == [
        "ER Registration",
        "ER Triage",
        "IV Antibiotics",
    ]
    assert len(log) == store.metadata["case_count"]
    assert sum(len(trace) for trace in log) == store.metadata["event_count"]
    # lifecycle ikut terbawa bila ada
    assert log[0][0]["lifecycle:transition"] == "complete"
    assert "lifecycle:transition" not in log[0][2]


def test_f08_pm4py_log_is_cached_and_identical_for_both_miners(tmp_path: Path) -> None:
    store = load_event_log(_write_xes(tmp_path, "generic.xes", _generic_traces()))

    assert store.pm4py_log is store.pm4py_log


def test_f08_gzipped_xes_is_supported(tmp_path: Path) -> None:
    plain = _write_xes(tmp_path, "generic.xes", _generic_traces())
    gz_path = tmp_path / "generic.xes.gz"
    with gzip.open(gz_path, "wb") as handle:
        handle.write(plain.read_bytes())

    store = load_event_log(gz_path)

    assert store.metadata["case_count"] == 2
    assert store.metadata["event_count"] == 5


def test_f08_empty_file_gives_informative_error(tmp_path: Path) -> None:
    path = tmp_path / "empty.xes"
    path.write_bytes(b"")

    with pytest.raises(EventLogLoadError, match="kosong"):
        load_event_log(path)


def test_f08_non_xes_content_gives_informative_error(tmp_path: Path) -> None:
    path = tmp_path / "bukan_xes.xes"
    path.write_text("ini bukan xml sama sekali", encoding="utf-8")

    with pytest.raises(EventLogLoadError, match="bukan_xes.xes"):
        load_event_log(path)


def test_f08_empty_trace_is_skipped_with_warning(tmp_path: Path) -> None:
    empty_trace = '  <trace>\n    <string key="concept:name" value="E1"/>\n  </trace>\n'
    path = _write_xes(tmp_path, "with_empty.xes", _generic_traces() + empty_trace)

    store = load_event_log(path)

    assert store.metadata["case_count"] == 2
    assert any("tanpa event" in str(w) for w in store.metadata["warnings"])


def test_f08_dataset_panel_shows_activities_and_key_attributes(tmp_path: Path) -> None:
    path = _write_xes(tmp_path, "generic.xes", _generic_traces())
    panel = DatasetPanel()

    panel.load_path(path)

    assert panel.store() is not None
    assert panel.case_metric.value.text() == "2"
    assert panel.event_metric.value.text() == "5"
    assert panel.activity_metric.value.text() == "4"
    assert panel.activity_table.rowCount() == 4
    shown = {panel.activity_table.item(r, 0).text() for r in range(4)}
    assert shown == set(GENERIC_ACTIVITIES)
    mapping_text = panel.key_attributes.text()
    for attribute in ("case:concept:name", "concept:name", "time:timestamp"):
        assert attribute in mapping_text


def test_f08_dataset_panel_clears_summary_on_failed_import(tmp_path: Path) -> None:
    good = _write_xes(tmp_path, "generic.xes", _generic_traces())
    bad = tmp_path / "rusak.xes"
    bad.write_text("bukan xes", encoding="utf-8")
    panel = DatasetPanel()
    panel.load_path(good)

    panel.load_path(bad)

    assert panel.store() is None
    assert panel.activity_table.rowCount() == 0
    assert panel.key_attributes.text() == ""
    assert panel.case_metric.value.text() == "0"
    assert "Gagal memuat dataset" in panel.status.text()


def test_f08_dataset_panel_works_with_store_lacking_f08_metadata(synthetic_store) -> None:
    """Store sintetis lama (tanpa key_attributes) tetap tampil memakai konstanta bawaan."""
    panel = DatasetPanel(loader=lambda _path: synthetic_store)

    panel.load_path("synthetic.xes")

    assert panel.activity_table.rowCount() == 3
    assert "case:concept:name" in panel.key_attributes.text()


def test_uas_a1_preserves_trace_attributes_and_raw_timestamp(tmp_path: Path) -> None:
    traces = (
        "  <trace>\n"
        '    <string key="concept:name" value="C_NOV"/>\n'
        '    <int key="AMOUNT_REQ" value="15000"/>\n'
        '    <date key="REG_DATE" value="2011-11-01T00:30:00+01:00"/>\n'
        "    <event>\n"
        '      <string key="concept:name" value="A_SUBMITTED"/>\n'
        '      <date key="time:timestamp" value="2011-11-01T00:30:00+01:00"/>\n'
        "    </event>\n"
        "  </trace>\n"
        "  <trace>\n"
        '    <string key="concept:name" value="C_OCT"/>\n'
        '    <int key="AMOUNT_REQ" value="25000"/>\n'
        '    <date key="REG_DATE" value="2011-10-15T10:00:00+02:00"/>\n'
        "    <event>\n"
        '      <string key="concept:name" value="A_SUBMITTED"/>\n'
        '      <date key="time:timestamp" value="2011-10-15T10:00:00+02:00"/>\n'
        "    </event>\n"
        "  </trace>\n"
    )
    path = _write_xes(tmp_path, "bpic_sample.xes", traces)
    store = load_event_log(path)

    assert "case:AMOUNT_REQ" in store.events.columns
    assert "case:REG_DATE" in store.events.columns
    assert "case:AMOUNT_REQ" in store.metadata["trace_attributes"]
    assert "case:REG_DATE" in store.metadata["trace_attributes"]

    nov_row = store.events[store.events["case:concept:name"] == "C_NOV"].iloc[0]
    assert float(nov_row["case:AMOUNT_REQ"]) == 15000.0
    # time:timestamp is UTC (2011-10-31 23:30:00+00:00), while _raw_timestamp keeps +01:00 (Nov 2011)
    assert nov_row["time:timestamp"].month == 10
    assert nov_row["_raw_timestamp"].year == 2011
    assert nov_row["_raw_timestamp"].month == 11


def test_uas_a1_variant_count_and_write_xes(tmp_path: Path) -> None:
    traces = (
        _trace_xml(
            "C1",
            [
                {"concept:name": "A_SUBMITTED", "time:timestamp": "2026-01-01T08:00:00+00:00"},
                {"concept:name": "A_DECLINED", "time:timestamp": "2026-01-01T09:00:00+00:00"},
            ],
        )
        + _trace_xml(
            "C2",
            [
                {"concept:name": "A_SUBMITTED", "time:timestamp": "2026-01-02T08:00:00+00:00"},
                {"concept:name": "A_DECLINED", "time:timestamp": "2026-01-02T09:00:00+00:00"},
            ],
        )
        + _trace_xml(
            "C3",
            [
                {"concept:name": "A_SUBMITTED", "time:timestamp": "2026-01-03T08:00:00+00:00"},
                {"concept:name": "A_APPROVED", "time:timestamp": "2026-01-03T09:00:00+00:00"},
            ],
        )
    )
    src_path = _write_xes(tmp_path, "variants.xes", traces)
    store = load_event_log(src_path)

    assert store.metadata["variant_count"] == 2
    summary = get_overview(store)
    assert summary.variant_count == 2
    assert summary.to_dict()["variant_count"] == 2

    from src.core.loader import write_xes

    out_path = tmp_path / "out" / "BPIC2012_A.xes"
    written = write_xes(store, out_path)
    assert written.exists()

    reloaded = load_event_log(written)
    assert reloaded.metadata["case_count"] == 3
    assert reloaded.metadata["event_count"] == 6
    assert reloaded.metadata["variant_count"] == 2
