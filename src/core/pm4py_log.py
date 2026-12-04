"""Konversi EventStore -> PM4Py EventLog untuk process discovery (Anggota 1, F08).

Urutan event SELALU mengikuti urutan asli XES (``_row_id`` / ``_trace_pos``),
bukan sorting timestamp, sehingga Alpha Miner dan Inductive Miner menerima log
yang identik dan deterministik.
"""

from __future__ import annotations

import pandas as pd
from pm4py.objects.log.obj import Event, EventLog, Trace

from src.core.event_store import (
    ACTIVITY_COLUMN,
    CASE_ID_COLUMN,
    ROW_ID_COLUMN,
    TIMESTAMP_COLUMN,
    TRACE_POSITION_COLUMN,
)

# Atribut opsional yang ikut dibawa ke EventLog bila ada dan tidak kosong.
OPTIONAL_EVENT_ATTRIBUTES: tuple[str, ...] = ("lifecycle:transition", "org:resource")


def build_pm4py_log(events: pd.DataFrame) -> EventLog:
    """Bangun ``EventLog`` PM4Py dari DataFrame ``EventStore.events``.

    - Satu ``Trace`` per case, urutan case = kemunculan pertama di XES.
    - Urutan event dalam trace = ``_trace_pos`` (urutan asli XES).
    - Atribut yang dibawa: ``concept:name``, ``time:timestamp`` serta
      ``lifecycle:transition`` / ``org:resource`` bila tersedia.
    """
    required = {CASE_ID_COLUMN, ACTIVITY_COLUMN, TIMESTAMP_COLUMN}
    missing = sorted(required.difference(events.columns))
    if missing:
        raise ValueError(f"Kolom wajib event log tidak ditemukan: {', '.join(missing)}")

    log = EventLog()
    if events.empty:
        return log

    ordered = events
    if ROW_ID_COLUMN in ordered.columns:
        ordered = ordered.sort_values(ROW_ID_COLUMN, kind="stable")
    elif TRACE_POSITION_COLUMN in ordered.columns:
        ordered = ordered.sort_values([CASE_ID_COLUMN, TRACE_POSITION_COLUMN], kind="stable")

    optional = [c for c in OPTIONAL_EVENT_ATTRIBUTES if c in ordered.columns]

    for case_id, group in ordered.groupby(CASE_ID_COLUMN, sort=False):
        if TRACE_POSITION_COLUMN in group.columns:
            group = group.sort_values(TRACE_POSITION_COLUMN, kind="stable")

        trace = Trace(attributes={"concept:name": str(case_id)})
        columns = [ACTIVITY_COLUMN, TIMESTAMP_COLUMN, *optional]
        for values in group[columns].itertuples(index=False, name=None):
            attrs: dict[str, object] = {
                ACTIVITY_COLUMN: str(values[0]),
                TIMESTAMP_COLUMN: values[1],
            }
            for name, value in zip(optional, values[2:], strict=True):
                if value is not None and not pd.isna(value) and str(value).strip() != "":
                    attrs[name] = str(value)
            trace.append(Event(attrs))
        log.append(trace)

    return log
