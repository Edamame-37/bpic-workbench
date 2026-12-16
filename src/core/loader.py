"""XES event-log loader and validator backed by PM4Py (Anggota 1)."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import datetime, timezone
import gzip
import hashlib
from pathlib import Path
import platform
import sys
import xml.etree.ElementTree as ET

import pandas as pd
import pm4py

from src.core.cycle_time import DURATION_COLUMNS, compute_case_durations
from src.core.event_store import (
    ACTIVITY_COLUMN,
    CASE_ID_COLUMN,
    ROW_ID_COLUMN,
    TIMESTAMP_COLUMN,
    TRACE_POSITION_COLUMN,
    EventStore,
)
from src.core.overview import compute_variant_count

LIFECYCLE_COLUMN = "lifecycle:transition"
RESOURCE_COLUMN = "org:resource"
RAW_TIMESTAMP_COLUMN = "_raw_timestamp"
REQUIRED_XES_ATTRIBUTES = (CASE_ID_COLUMN, ACTIVITY_COLUMN, TIMESTAMP_COLUMN)

# Pemetaan atribut kunci F08 -> nama atribut XES yang dipakai algoritma discovery.
KEY_ATTRIBUTES: dict[str, str] = {
    "case_id": CASE_ID_COLUMN,
    "activity": ACTIVITY_COLUMN,
    "timestamp": TIMESTAMP_COLUMN,
}
EVENT_ORDER_DESCRIPTION = "urutan asli XES per trace (_trace_pos), bukan sorting timestamp"


class EventLogLoadError(Exception):
    """Raised when an XES file cannot be read or fails required validation."""


def _compute_sha256(file_path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with file_path.open("rb") as handle:
        while chunk := handle.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def _is_blank_text(value: object) -> bool:
    if value is None or pd.isna(value):
        return True
    return str(value).strip() == ""


def _preserve_case_id(value: object) -> str:
    if isinstance(value, str):
        return value
    return str(value)


def _parse_iso_timestamp(value: str) -> datetime:
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    return datetime.fromisoformat(text)


def _extract_raw_event_timestamps(file_path: Path) -> list[datetime] | None:
    """Read original timezone-aware event timestamps directly from XES/XES.GZ.

    PM4Py normalizes timestamps to UTC during XES import, so we scan <event>
    time:timestamp attributes in document order to preserve original offsets.
    """
    opener = gzip.open if file_path.suffix.lower() == ".gz" else open
    timestamps: list[datetime] = []
    in_event = False
    try:
        with opener(file_path, "rb") as handle:
            for ev, elem in ET.iterparse(handle, events=("start", "end")):
                tag = elem.tag.rsplit("}", 1)[-1]
                if ev == "start":
                    if tag == "event":
                        in_event = True
                else:
                    if in_event and tag == "date" and elem.attrib.get("key") == TIMESTAMP_COLUMN:
                        raw_val = elem.attrib.get("value")
                        if raw_val is not None:
                            timestamps.append(_parse_iso_timestamp(raw_val))
                    elif tag == "event":
                        in_event = False
                        elem.clear()
                    elif tag == "trace":
                        elem.clear()
    except Exception:
        return None
    return timestamps


def _normalize_timestamps(raw_timestamps: list[object]) -> tuple[pd.Series, str, list[str]]:
    """Convert raw timestamps without mixing naive and timezone-aware values."""
    if not raw_timestamps:
        return pd.Series(dtype="datetime64[ns, UTC]"), "empty", []

    aware_flags: list[bool] = []
    parsed_values: list[pd.Timestamp] = []
    for raw in raw_timestamps:
        if raw is None or pd.isna(raw):
            raise EventLogLoadError("Terdapat event dengan time:timestamp kosong atau null.")
        try:
            ts = pd.Timestamp(raw)
        except Exception as exc:
            raise EventLogLoadError(f"Format time:timestamp tidak valid: {raw!r}") from exc
        if pd.isna(ts):
            raise EventLogLoadError(f"Format time:timestamp tidak valid: {raw!r}")
        aware_flags.append(ts.tzinfo is not None)
        parsed_values.append(ts)

    has_aware = any(aware_flags)
    has_naive = not all(aware_flags)
    if has_aware and has_naive:
        raise EventLogLoadError(
            "Timestamp mencampur nilai timezone-aware dan naive dalam satu log."
        )

    warnings: list[str] = []
    if has_aware:
        tz_names = {str(ts.tzinfo) for ts in parsed_values}
        series = pd.to_datetime(parsed_values, utc=True)
        tz_status = f"aware (uniform {next(iter(tz_names))} -> UTC)" if len(tz_names) == 1 else "aware (mixed -> UTC)"
        return series, tz_status, warnings

    series = pd.to_datetime(parsed_values)
    warnings.append(
        "Timestamp tidak memiliki informasi zona waktu (naive); durasi dihitung langsung dari selisih waktu lokal."
    )
    return series, "naive", warnings


def _extract_rows_from_legacy_log(log: Iterable[object]) -> tuple[list[dict[str, object]], list[object]]:
    """Iterate PM4Py EventLog trace-by-trace to preserve exact XES event order."""
    rows: list[dict[str, object]] = []
    raw_timestamps: list[object] = []
    row_id = 0

    for trace_index, trace in enumerate(log):
        trace_attrs: Mapping[str, object] = getattr(trace, "attributes", {}) or {}
        trace_case_id = trace_attrs.get(CASE_ID_COLUMN)
        if trace_case_id is None:
            trace_case_id = trace_attrs.get(ACTIVITY_COLUMN)

        trace_extra_attrs: dict[str, object] = {}
        for attr_key, attr_val in trace_attrs.items():
            key_str = str(attr_key)
            if key_str in (CASE_ID_COLUMN, ACTIVITY_COLUMN) or attr_val is None:
                continue
            col_name = key_str if key_str.startswith("case:") else f"case:{key_str}"
            trace_extra_attrs[col_name] = attr_val

        events_in_trace = list(trace)  # type: ignore[arg-type]
        if not events_in_trace:
            continue

        for trace_pos, event in enumerate(events_in_trace):
            if not isinstance(event, Mapping):
                raise EventLogLoadError(
                    f"Struktur event pada trace ke-{trace_index} tidak valid."
                )

            raw_case_id = trace_case_id if not _is_blank_text(trace_case_id) else event.get(CASE_ID_COLUMN)
            if _is_blank_text(raw_case_id):
                raise EventLogLoadError(
                    f"Atribut wajib '{CASE_ID_COLUMN}' hilang atau kosong pada trace ke-{trace_index}."
                )

            raw_activity = event.get(ACTIVITY_COLUMN)
            if _is_blank_text(raw_activity):
                raise EventLogLoadError(
                    f"Atribut wajib '{ACTIVITY_COLUMN}' hilang atau kosong pada case '{raw_case_id}' posisi {trace_pos}."
                )

            if TIMESTAMP_COLUMN not in event or event.get(TIMESTAMP_COLUMN) is None:
                raise EventLogLoadError(
                    f"Atribut wajib '{TIMESTAMP_COLUMN}' hilang atau kosong pada case '{raw_case_id}' posisi {trace_pos}."
                )

            raw_ts = event.get(TIMESTAMP_COLUMN)
            row: dict[str, object] = dict(event)
            for col_name, attr_val in trace_extra_attrs.items():
                row.setdefault(col_name, attr_val)
            row[CASE_ID_COLUMN] = _preserve_case_id(raw_case_id)
            row[ACTIVITY_COLUMN] = str(raw_activity)
            row[RAW_TIMESTAMP_COLUMN] = raw_ts
            row[TRACE_POSITION_COLUMN] = trace_pos
            row[ROW_ID_COLUMN] = row_id
            raw_timestamps.append(raw_ts)
            rows.append(row)
            row_id += 1

    return rows, raw_timestamps


def _empty_events_dataframe() -> pd.DataFrame:
    return pd.DataFrame(
        {
            CASE_ID_COLUMN: pd.Series(dtype="object"),
            ACTIVITY_COLUMN: pd.Series(dtype="object"),
            TIMESTAMP_COLUMN: pd.Series(dtype="datetime64[ns, UTC]"),
            RAW_TIMESTAMP_COLUMN: pd.Series(dtype="object"),
            TRACE_POSITION_COLUMN: pd.Series(dtype="int64"),
            ROW_ID_COLUMN: pd.Series(dtype="int64"),
        }
    )


def _empty_durations_dataframe() -> pd.DataFrame:
    return pd.DataFrame(
        {
            CASE_ID_COLUMN: pd.Series(dtype="object"),
            "timestamp_min": pd.Series(dtype="datetime64[ns, UTC]"),
            "timestamp_max": pd.Series(dtype="datetime64[ns, UTC]"),
            "duration_days": pd.Series(dtype="float64"),
        }
    )[DURATION_COLUMNS]


def _inspect_optional_attributes(
    events: pd.DataFrame,
) -> tuple[bool, dict[str, int], bool, bool, list[str]]:
    warnings: list[str] = []

    has_lifecycle = LIFECYCLE_COLUMN in events.columns
    lifecycle_values: dict[str, int] = {}
    if has_lifecycle:
        counts = (
            events[LIFECYCLE_COLUMN]
            .astype("string")
            .fillna("<kosong>")
            .value_counts()
        )
        lifecycle_values = {str(k): int(v) for k, v in counts.items()}
    else:
        warnings.append(
            "Kolom opsional 'lifecycle:transition' tidak tersedia; analisis yang membutuhkannya (Tahap 1: 11.15/11.18) akan berstatus unavailable; process discovery tidak terpengaruh."
        )

    has_resource = RESOURCE_COLUMN in events.columns
    has_nonblank_resource = False
    if has_resource:
        res = events[RESOURCE_COLUMN].astype("string").str.strip()
        has_nonblank_resource = bool(res.mask(res.fillna("x").eq("")).notna().any())
        if not has_nonblank_resource and not events.empty:
            warnings.append(
                "Kolom 'org:resource' ada tetapi seluruh nilainya kosong/null; analisis 11.18 tidak dapat membuktikan same-resource."
            )
    else:
        warnings.append(
            "Kolom opsional 'org:resource' tidak tersedia; analisis 11.18 akan berstatus unavailable."
        )

    return has_lifecycle, lifecycle_values, has_resource, has_nonblank_resource, warnings


def load_event_log(path: str | Path) -> EventStore:
    """Read and validate an XES file via PM4Py into a single EventStore."""
    if path is None or str(path).strip() == "":
        raise EventLogLoadError("Path file XES tidak boleh kosong.")

    file_path = Path(path)
    if not file_path.exists():
        raise EventLogLoadError(f"File XES tidak ditemukan: {file_path}")
    if not file_path.is_file():
        raise EventLogLoadError(f"Path bukan file yang valid: {file_path}")

    resolved_path = file_path.resolve()
    file_size = resolved_path.stat().st_size
    if file_size == 0:
        raise EventLogLoadError(f"File XES kosong (0 byte): {resolved_path.name}")
    sha256 = _compute_sha256(resolved_path)

    try:
        log = pm4py.read_xes(str(resolved_path), return_legacy_log_object=True)
    except EventLogLoadError:
        raise
    except Exception as exc:
        raise EventLogLoadError(
            f"Gagal membaca file XES '{resolved_path.name}': {exc}. "
            "Pastikan berkas berformat XES yang valid (.xes atau .xes.gz) dan tidak korup."
        ) from exc

    rows, raw_timestamps = _extract_rows_from_legacy_log(log)
    empty_trace_count = sum(1 for trace in log if len(trace) == 0)
    if not rows:
        events = _empty_events_dataframe()
        case_durations = _empty_durations_dataframe()
        tz_status = "empty"
        tz_warnings = ["Event log kosong (0 event); statistik tidak dapat dihitung."]
        ts_min: pd.Timestamp | None = None
        ts_max: pd.Timestamp | None = None
    else:
        raw_xes_timestamps = _extract_raw_event_timestamps(resolved_path)
        if raw_xes_timestamps is not None and len(raw_xes_timestamps) == len(rows):
            for idx, raw_dt in enumerate(raw_xes_timestamps):
                rows[idx][RAW_TIMESTAMP_COLUMN] = raw_dt
        events = pd.DataFrame(rows)
        timestamps, tz_status, tz_warnings = _normalize_timestamps(raw_timestamps)
        events[TIMESTAMP_COLUMN] = timestamps
        events[TRACE_POSITION_COLUMN] = events[TRACE_POSITION_COLUMN].astype("int64")
        events[ROW_ID_COLUMN] = events[ROW_ID_COLUMN].astype("int64")
        case_durations = compute_case_durations(events)
        ts_min = events[TIMESTAMP_COLUMN].min()
        ts_max = events[TIMESTAMP_COLUMN].max()

    has_lifecycle, lifecycle_values, has_resource, has_nonblank_resource, attr_warnings = (
        _inspect_optional_attributes(events)
    )

    activity_counts = (
        {
            str(k): int(v)
            for k, v in events[ACTIVITY_COLUMN].value_counts().items()
        }
        if not events.empty
        else {}
    )

    variant_count = compute_variant_count(events)
    trace_attr_columns = [
        str(col)
        for col in events.columns
        if str(col).startswith("case:") and str(col) != CASE_ID_COLUMN
    ]

    warnings = [*tz_warnings, *attr_warnings]
    if empty_trace_count:
        warnings.append(
            f"{empty_trace_count} trace tanpa event dilewati dan tidak dihitung sebagai case."
        )
    metadata: dict[str, object] = {
        "dataset_name": resolved_path.stem,
        "file_name": resolved_path.name,
        "file_path": str(resolved_path),
        "file_size_bytes": int(file_size),
        "sha256": sha256,
        "case_count": int(case_durations[CASE_ID_COLUMN].nunique()),
        "event_count": int(len(events)),
        "activity_count": len(activity_counts),
        "variant_count": variant_count,
        "activities": activity_counts,
        "trace_attributes": trace_attr_columns,
        "columns": list(events.columns),
        "key_attributes": dict(KEY_ATTRIBUTES),
        "event_order": EVENT_ORDER_DESCRIPTION,
        "timestamp_min": ts_min,
        "timestamp_max": ts_max,
        "timezone_status": tz_status,
        "has_lifecycle": has_lifecycle,
        "lifecycle_values": lifecycle_values,
        "has_resource": has_resource,
        "has_nonblank_resource": has_nonblank_resource,
        "is_empty": bool(events.empty),
        "warnings": warnings,
        "loaded_at_utc": datetime.now(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z"),
        "versions": {
            "python": sys.version.split()[0],
            "pm4py": getattr(pm4py, "__version__", "unknown"),
            "pandas": pd.__version__,
            "os": platform.platform(),
        },
    }

    return EventStore(
        events=events,
        case_durations=case_durations,
        metadata=metadata,
    )


def write_xes(source: EventStore | object, path: str | Path) -> Path:
    """Export an EventStore or PM4Py EventLog to an XES file via pm4py.write_xes."""
    if path is None or str(path).strip() == "":
        raise ValueError("Path tujuan ekspor XES tidak boleh kosong.")

    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    log = source.pm4py_log if isinstance(source, EventStore) else source
    pm4py.write_xes(log, str(out_path))
    return out_path.resolve()
