"""a2 - core engine event log filtering untuk soal uas a.1 - a.7 (bpi challenge 2012).

prinsip:
- setiap filter membaca langsung dari ``EventStore`` aktif dan tidak pernah mengubahnya,
  jadi filter no. 1-4, 6, 7 selalu independen terhadap log asli (jebakan #4).
- urutan event mengikuti urutan asli xes (``_row_id`` / ``_trace_pos``), sama dengan
  kontrak loader dan discovery.
- atribut level trace (mis. ``AMOUNT_REQ``) dibandingkan sebagai angka, bukan teks
  (jebakan #1).
- filter waktu memakai timestamp event pertama pada zona waktu asli xes, bukan utc,
  dan seluruh event case dipertahankan (jebakan #2 dan #3).

sumber atribut trace dan timestamp zona asli:
1. kolom dari loader a1 bila sudah ada: ``case:<atribut>`` dan ``_raw_timestamp``;
2. bila belum ada, file xes asli (``metadata["file_path"]``) di-parse ulang sekali
   (``read_xes_source``, tanpa pm4py karena pm4py selalu mengubah timestamp ke utc)
   lalu di-cache di ``store._cache`` agar filter berikutnya cepat.

kontrak publik dipakai oleh ``src/gui/panels/filtering_panel.py`` (a3).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Final

import numpy as np
import pandas as pd
from pm4py.objects.log.obj import Event, EventLog, Trace

from src.core.event_store import (
    ACTIVITY_COLUMN,
    CASE_ID_COLUMN,
    ROW_ID_COLUMN,
    TIMESTAMP_COLUMN,
    TRACE_POSITION_COLUMN,
    EventStore,
)

# id mode filter (nilai string ini dipakai panel sebagai data combo box)
FILTER_ACTIVITY_PREFIX: Final = "activity_prefix"  # a.1
FILTER_LIFECYCLE: Final = "lifecycle"  # a.2
FILTER_CASE_ATTRIBUTE_RANGE: Final = "case_attribute_range"  # a.3
FILTER_CASE_ACTIVITY: Final = "case_activity"  # a.4
FILTER_START_END: Final = "start_end"  # a.5
FILTER_TIME_START_MONTH: Final = "time_start_month"  # a.6
FILTER_TOP_VARIANTS: Final = "top_variants"  # a.7

FILTER_LABELS: Final[Mapping[str, str]] = {
    FILTER_ACTIVITY_PREFIX: "A.1 Activity Filtering",
    FILTER_LIFECYCLE: "A.2 Lifecycle Filtering",
    FILTER_CASE_ATTRIBUTE_RANGE: "A.3 Case Attribute Filtering",
    FILTER_CASE_ACTIVITY: "A.4 Case Activity Filtering",
    FILTER_START_END: "A.5 Start & End Activity Filtering",
    FILTER_TIME_START_MONTH: "A.6 Time Filtering",
    FILTER_TOP_VARIANTS: "A.7 Variant Filtering",
}

LIFECYCLE_COLUMN: Final = "lifecycle:transition"
RESOURCE_COLUMN: Final = "org:resource"
RAW_TIMESTAMP_COLUMN: Final = "_raw_timestamp"
HIGHLIGHT_COLUMN: Final = "_highlight"
CASE_ATTRIBUTE_PREFIX: Final = "case:"
SOURCE_CACHE_KEY: Final = "filtering_source"
SUBLOG_A_NAME: Final = "bpic2012_a.xes"

_internal_columns = frozenset(
    {ROW_ID_COLUMN, TRACE_POSITION_COLUMN, RAW_TIMESTAMP_COLUMN, HIGHLIGHT_COLUMN}
)


class FilterError(ValueError):
    """kegagalan filtering yang pesannya aman ditampilkan langsung di gui."""


@dataclass(frozen=True, slots=True)
class FilterRequest:
    """parameter satu kali eksekusi filter (default = nilai soal uas)."""

    mode: str
    activity_prefix: str = "A_"
    a1_target_activity: str = "A_CANCELLED"
    lifecycle_value: str = "COMPLETE"
    case_attribute: str = "AMOUNT_REQ"
    min_value: float = 10_000.0
    max_value: float = 20_000.0
    a3_target_activity: str = "A_APPROVED"
    required_activity: str = "A_APPROVED"
    excluded_check_activity: str = "O_ACCEPTED"
    start_activity: str = "A_SUBMITTED"
    end_activity: str = "A_DECLINED"
    a5_check_activity: str = "A_PREACCEPTED"
    start_year: int = 2011
    start_month: int = 11
    top_k: int = 5
    a7_target_activity: str = "A_DECLINED"


@dataclass(frozen=True, slots=True)
class FilterResult:
    """hasil satu filter: 4 metrik wajib, tabel event log, bukti, dan sublog pm4py."""

    mode: str
    label: str
    source_name: str
    case_count: int
    event_count: int
    activity_count: int
    variant_count: int
    activities: tuple[str, ...]
    events_df: pd.DataFrame = field(repr=False)
    evidence_df: pd.DataFrame = field(repr=False)
    analysis_summary: str
    answer: Mapping[str, Any]
    warnings: tuple[str, ...] = ()
    filtered_log: EventLog = field(repr=False, compare=False, default_factory=EventLog)


@dataclass(frozen=True, slots=True)
class _SourceInfo:
    """atribut trace + timestamp zona asli per event, diambil dari file xes asli."""

    case_attributes: Mapping[str, Mapping[str, Any]]
    raw_timestamps: pd.DataFrame  # kolom: case id, _trace_pos, _raw_timestamp


# ---------------------------------------------------------------------------
# api publik
# ---------------------------------------------------------------------------
def apply_filter(store: EventStore, request: FilterRequest) -> FilterResult:
    """jalankan satu filter a.1-a.7 terhadap dataset aktif tanpa mengubahnya."""
    if store is None:
        raise FilterError("Impor berkas event log XES terlebih dahulu.")
    events = _ordered_events(store)
    if events.empty:
        raise FilterError("Event log aktif kosong (0 event); tidak ada yang bisa difilter.")

    handlers = {
        FILTER_ACTIVITY_PREFIX: _filter_activity_prefix,
        FILTER_LIFECYCLE: _filter_lifecycle,
        FILTER_CASE_ATTRIBUTE_RANGE: _filter_case_attribute_range,
        FILTER_CASE_ACTIVITY: _filter_case_activity,
        FILTER_START_END: _filter_start_end,
        FILTER_TIME_START_MONTH: _filter_time_start_month,
        FILTER_TOP_VARIANTS: _filter_top_variants,
    }
    handler = handlers.get(request.mode)
    if handler is None:
        raise FilterError(f"Jenis filter tidak dikenal: {request.mode!r}")
    return handler(store, events, request)


def export_filtered_xes(filtered_log: EventLog, destination: str | Path) -> Path:
    """tulis sublog hasil filter ke xes memakai ``pm4py.write_xes``."""
    import pm4py  # lazy: impor berat

    if filtered_log is None or len(filtered_log) == 0:
        raise FilterError("Sublog hasil filter kosong; tidak ada yang bisa disimpan.")
    path = Path(destination)
    if path.suffix.lower() != ".xes":
        path = path.with_suffix(".xes")
    path.parent.mkdir(parents=True, exist_ok=True)
    pm4py.write_xes(filtered_log, str(path))
    return path.resolve()


def compute_variant_count(events: pd.DataFrame) -> int:
    """jumlah process variant unik (urutan concept:name per trace)."""
    if events.empty:
        return 0
    return int(_case_variants(_sort_events(events)).nunique())


# ---------------------------------------------------------------------------
# a.1 activity filtering (level event)
# ---------------------------------------------------------------------------
def _filter_activity_prefix(
    store: EventStore, events: pd.DataFrame, request: FilterRequest
) -> FilterResult:
    prefix = request.activity_prefix
    if not prefix:
        raise FilterError("Awalan aktivitas tidak boleh kosong (mis. A_).")
    target = request.a1_target_activity

    filtered = events[events[ACTIVITY_COLUMN].astype(str).str.startswith(prefix)]
    if filtered.empty:
        raise FilterError(f"Tidak ada event dengan concept:name berawalan '{prefix}'.")

    freq = _activity_frequency(filtered)
    freq[HIGHLIGHT_COLUMN] = freq["activity"] == target
    target_cases = _cases_containing(filtered, target)

    n_cases = filtered[CASE_ID_COLUMN].nunique()
    summary = "\n".join(
        [
            f"Sumber: log aktif ({_source_name(store)}), filter level event "
            f"concept:name berawalan '{prefix}'. Trace tanpa sisa event dibuang.",
            f"Case tersisa {n_cases:,} dari {events[CASE_ID_COLUMN].nunique():,} case log aktif.",
            f"Jawaban: {len(target_cases):,} case mengandung {target} "
            f"(frekuensi event {target} = {_event_count(filtered, target):,}).",
            "Simpan sublog ini sebagai BPIC2012_A.xes untuk Soal A.5, B, dan C.",
        ]
    )
    answer = {"target_activity": target, "case_count_with_target": len(target_cases)}
    return _finalize(store, request, filtered, freq, summary, answer)


# ---------------------------------------------------------------------------
# a.2 lifecycle filtering (level event)
# ---------------------------------------------------------------------------
def _filter_lifecycle(
    store: EventStore, events: pd.DataFrame, request: FilterRequest
) -> FilterResult:
    if LIFECYCLE_COLUMN not in events.columns:
        raise FilterError("Kolom 'lifecycle:transition' tidak tersedia pada log aktif.")
    value = request.lifecycle_value.strip()
    if not value:
        raise FilterError("Nilai lifecycle tidak boleh kosong (mis. COMPLETE).")

    lifecycle = events[LIFECYCLE_COLUMN].astype("string").str.strip().str.casefold()
    filtered = events[lifecycle.eq(value.casefold()).fillna(False)]
    if filtered.empty:
        raise FilterError(f"Tidak ada event dengan lifecycle:transition = '{value}'.")

    before = set(events[ACTIVITY_COLUMN].astype(str))
    after = set(filtered[ACTIVITY_COLUMN].astype(str))
    disappeared = sorted(before - after)

    # bukti: distribusi lifecycle tiap aktivitas di log aktif + status hilang/tetap
    pivot = (
        events.assign(_lc=events[LIFECYCLE_COLUMN].astype("string").fillna("<kosong>"))
        .pivot_table(index=ACTIVITY_COLUMN, columns="_lc", values=ROW_ID_COLUMN,
                     aggfunc="count", fill_value=0)
    )
    pivot.columns = [f"jumlah_{c}" for c in pivot.columns]
    evidence = pivot.reset_index().rename(columns={ACTIVITY_COLUMN: "activity"})
    evidence.insert(1, "status", np.where(evidence["activity"].isin(disappeared),
                                          "HILANG", "tetap"))
    evidence[HIGHLIGHT_COLUMN] = evidence["status"].eq("HILANG")
    evidence = evidence.sort_values(["status", "activity"], ascending=[True, True],
                                    kind="stable", ignore_index=True)

    summary = "\n".join(
        [
            f"Sumber: log aktif ({_source_name(store)}), filter level event "
            f"lifecycle:transition = '{value}' (case-insensitive).",
            f"Aktivitas unik: {len(before)} sebelum -> {len(after)} sesudah filter.",
            "Jawaban: aktivitas yang tidak lagi muncul "
            f"({len(disappeared)}): {', '.join(disappeared) if disappeared else 'tidak ada'}.",
            "Alasan: aktivitas tersebut tidak pernah punya event dengan lifecycle "
            f"{value} (lihat kolom jumlah_* pada tabel bukti).",
        ]
    )
    answer = {"disappeared_activities": tuple(disappeared)}
    return _finalize(store, request, filtered, evidence, summary, answer)


# ---------------------------------------------------------------------------
# a.3 case attribute filtering (rentang numerik inklusif, level case)
# ---------------------------------------------------------------------------
def _filter_case_attribute_range(
    store: EventStore, events: pd.DataFrame, request: FilterRequest
) -> FilterResult:
    attr = _strip_case_prefix(request.case_attribute)
    if not attr:
        raise FilterError("Nama atribut case tidak boleh kosong (mis. AMOUNT_REQ).")
    low, high = float(request.min_value), float(request.max_value)
    if low > high:
        raise FilterError("Batas bawah rentang tidak boleh lebih besar dari batas atas.")
    target = request.a3_target_activity

    raw_values = _case_attribute_values(store, events, attr)
    numeric = pd.to_numeric(raw_values, errors="coerce")
    invalid = int(numeric.isna().sum())
    in_range = numeric[(numeric >= low) & (numeric <= high)]
    if in_range.empty:
        raise FilterError(
            f"Tidak ada case dengan {attr} di rentang {low:,.2f} s.d. {high:,.2f} (inklusif)."
        )

    filtered = events[events[CASE_ID_COLUMN].isin(in_range.index)]
    target_cases = _cases_containing(filtered, target)
    n_group = int(len(in_range))
    n_target = len(target_cases)
    pct = 100.0 * n_target / n_group

    evidence = pd.DataFrame(
        {
            "case_id": in_range.index.astype(str),
            attr: in_range.to_numpy(),
            f"mengandung_{target}": np.where(in_range.index.isin(target_cases), "ya", "tidak"),
        }
    )
    evidence[HIGHLIGHT_COLUMN] = evidence[f"mengandung_{target}"].eq("ya")

    lines = [
        f"Sumber: log aktif ({_source_name(store)}), atribut trace {attr} dikonversi ke angka, "
        f"syarat {low:,.0f} <= {attr} <= {high:,.0f} (inklusif); semua event case dipertahankan.",
        f"Jawaban: {n_target:,} dari {n_group:,} case mengandung {target} "
        f"-> {n_target:,} / {n_group:,} x 100% = {pct:.2f}%.",
    ]
    if invalid:
        lines.append(f"Catatan: {invalid:,} case tidak punya nilai {attr} numerik dan tidak ikut.")
    answer = {
        "group_case_count": n_group,
        "target_case_count": n_target,
        "percentage": round(pct, 4),
    }
    return _finalize(store, request, filtered, evidence, "\n".join(lines), answer)


# ---------------------------------------------------------------------------
# a.4 case activity filtering (case mengandung aktivitas, semua event dipertahankan)
# ---------------------------------------------------------------------------
def _filter_case_activity(
    store: EventStore, events: pd.DataFrame, request: FilterRequest
) -> FilterResult:
    required = request.required_activity
    check = request.excluded_check_activity
    if not required:
        raise FilterError("Aktivitas yang wajib ada tidak boleh kosong (mis. A_APPROVED).")

    keep_cases = _cases_containing(events, required)
    if not keep_cases:
        raise FilterError(f"Tidak ada case yang mengandung aktivitas {required}.")
    filtered = events[events[CASE_ID_COLUMN].isin(keep_cases)]

    with_check = _cases_containing(filtered, check) if check else set()
    missing_cases = [c for c in _case_order(filtered) if c not in with_check]
    evidence = _case_span_table(store, filtered, missing_cases)

    if not check:
        answer_line = "Aktivitas pengecekan kosong; hanya filter case yang dijalankan."
    elif missing_cases:
        shown = ", ".join(missing_cases[:50])
        more = " ..." if len(missing_cases) > 50 else ""
        answer_line = (
            f"Jawaban: {len(missing_cases):,} case tidak mengandung {check}. "
            f"Case ID: {shown}{more}"
        )
    else:
        answer_line = (
            f"Jawaban: 0 case. Semua {len(keep_cases):,} case yang mengandung {required} "
            f"juga mengandung {check}."
        )
    summary = "\n".join(
        [
            f"Sumber: log aktif ({_source_name(store)}), case yang mengandung minimal satu "
            f"{required}; seluruh event (A_, O_, W_) case tersebut dipertahankan.",
            answer_line,
        ]
    )
    answer = {"missing_case_count": len(missing_cases), "missing_case_ids": tuple(missing_cases)}
    return _finalize(store, request, filtered, evidence, summary, answer)


# ---------------------------------------------------------------------------
# a.5 start & end activity filtering (dijalankan pada bpic2012_a.xes)
# ---------------------------------------------------------------------------
def _filter_start_end(
    store: EventStore, events: pd.DataFrame, request: FilterRequest
) -> FilterResult:
    start, end = request.start_activity, request.end_activity
    check = request.a5_check_activity
    if not start or not end:
        raise FilterError("Start activity dan end activity wajib diisi.")

    warnings: list[str] = []
    file_name = str(store.metadata.get("file_name", "")).lower()
    if file_name != SUBLOG_A_NAME:
        warnings.append(
            f"Dataset aktif '{store.metadata.get('file_name', '?')}' bukan BPIC2012_A.xes; "
            "Soal A.5 wajib memakai sublog hasil A.1."
        )

    grouped = events.groupby(CASE_ID_COLUMN, sort=False)[ACTIVITY_COLUMN]
    first = grouped.first().astype(str)
    last = grouped.last().astype(str)
    keep = first.index[(first == start) & (last == end)]
    if len(keep) == 0:
        raise FilterError(f"Tidak ada case yang dimulai {start} dan diakhiri {end}.")
    filtered = events[events[CASE_ID_COLUMN].isin(keep)]

    check_cases = _cases_containing(filtered, check) if check else set()
    variants = _case_variants(filtered)
    evidence_ids = [c for c in _case_order(filtered) if c in check_cases]
    evidence = pd.DataFrame(
        {
            "case_id": evidence_ids,
            "variant": [" -> ".join(variants[c]) for c in evidence_ids],
        }
    )

    lines = [
        f"Sumber: {_source_name(store)}, case dengan event pertama {start} "
        f"dan event terakhir {end}.",
        f"Jawaban: {len(check_cases):,} dari {len(keep):,} case mengandung {check} "
        f"(frekuensi event {check} = {_event_count(filtered, check):,}).",
    ]
    lines.extend(f"Peringatan: {w}" for w in warnings)
    answer = {"case_count_with_check": len(check_cases), "group_case_count": int(len(keep))}
    return _finalize(store, request, filtered, evidence, "\n".join(lines), answer, warnings)


# ---------------------------------------------------------------------------
# a.6 time filtering (bulan mulai case, zona waktu asli, semua event dipertahankan)
# ---------------------------------------------------------------------------
def _filter_time_start_month(
    store: EventStore, events: pd.DataFrame, request: FilterRequest
) -> FilterResult:
    year, month = int(request.start_year), int(request.start_month)
    if not 1 <= month <= 12:
        raise FilterError("Bulan harus di antara 1 dan 12.")

    raw = _raw_timestamps(store, events)
    if raw is None:
        raise FilterError(
            "Timestamp zona waktu asli tidak tersedia (kolom _raw_timestamp tidak ada dan file "
            "XES asli tidak dapat dibaca ulang). Filter A.6 tidak boleh memakai timestamp UTC."
        )
    work = events.assign(**{RAW_TIMESTAMP_COLUMN: raw.to_numpy()})
    years = work[RAW_TIMESTAMP_COLUMN].map(lambda ts: ts.year)
    months = work[RAW_TIMESTAMP_COLUMN].map(lambda ts: ts.month)
    work = work.assign(_y=years.to_numpy(), _m=months.to_numpy())

    # event pertama per case = _trace_pos terkecil (urutan asli xes, sama dengan trace[0])
    first_rows = work.loc[work.groupby(CASE_ID_COLUMN, sort=False)[TRACE_POSITION_COLUMN].idxmin()]
    keep = first_rows.loc[(first_rows["_y"] == year) & (first_rows["_m"] == month),
                          CASE_ID_COLUMN]
    if keep.empty:
        raise FilterError(f"Tidak ada case yang event pertamanya di {month:02d}/{year}.")
    filtered_work = work[work[CASE_ID_COLUMN].isin(set(keep))]

    after_mask = (filtered_work["_y"] > year) | (
        (filtered_work["_y"] == year) & (filtered_work["_m"] > month)
    )
    after_counts = after_mask.groupby(filtered_work[CASE_ID_COLUMN], sort=False).sum()
    after_cases = [c for c in _case_order(filtered_work) if after_counts.get(c, 0) > 0]

    spans = filtered_work.groupby(CASE_ID_COLUMN, sort=False)[RAW_TIMESTAMP_COLUMN].agg(
        ["first", "last"]
    )
    evidence = pd.DataFrame(
        {
            "case_id": after_cases,
            "event_pertama": [str(spans.at[c, "first"]) for c in after_cases],
            "event_terakhir": [str(spans.at[c, "last"]) for c in after_cases],
            "jumlah_event_setelah_bulan": [int(after_counts[c]) for c in after_cases],
        }
    )

    filtered = events.loc[filtered_work.index]
    max_ts = max(filtered_work[RAW_TIMESTAMP_COLUMN])
    summary = "\n".join(
        [
            f"Sumber: log aktif ({_source_name(store)}), case yang timestamp event pertamanya "
            f"(zona waktu asli, tanpa konversi UTC) jatuh di {month:02d}/{year}; "
            "semua event case dipertahankan.",
            f"Timestamp maksimum hasil filter: {max_ts}.",
            f"Jawaban: {len(after_cases):,} dari {len(keep):,} case punya event setelah "
            f"bulan {month:02d}/{year}.",
        ]
    )
    answer = {"group_case_count": int(len(keep)), "after_month_case_count": len(after_cases)}
    return _finalize(store, request, filtered, evidence, summary, answer)


# ---------------------------------------------------------------------------
# a.7 variant filtering (top-k process variant)
# ---------------------------------------------------------------------------
def _filter_top_variants(
    store: EventStore, events: pd.DataFrame, request: FilterRequest
) -> FilterResult:
    k = int(request.top_k)
    if k < 1:
        raise FilterError("Nilai K minimal 1.")
    target = request.a7_target_activity

    variants = _case_variants(events)
    counts = variants.value_counts()
    # sama dengan pm4py.filter_variants_top_k: urut (jumlah case, variant) menurun
    ranked = sorted(counts.items(), key=lambda item: (item[1], item[0]), reverse=True)[:k]
    top = {variant for variant, _ in ranked}
    keep = variants.index[variants.isin(top)]
    filtered = events[events[CASE_ID_COLUMN].isin(set(keep))]

    target_cases = _cases_containing(filtered, target)
    n_total = int(len(keep))
    n_target = len(target_cases)
    pct = 100.0 * n_target / n_total if n_total else 0.0

    example = {}
    for case_id, variant in variants[variants.isin(top)].items():
        example.setdefault(variant, case_id)
    evidence = pd.DataFrame(
        {
            "rank": range(1, len(ranked) + 1),
            "variant": [" -> ".join(v) for v, _ in ranked],
            "jumlah_case": [int(n) for _, n in ranked],
            f"mengandung_{target}": ["ya" if target in v else "tidak" for v, _ in ranked],
            "case_id": [example[v] for v, _ in ranked],
        }
    )
    evidence[HIGHLIGHT_COLUMN] = evidence[f"mengandung_{target}"].eq("ya")

    summary = "\n".join(
        [
            f"Sumber: log aktif ({_source_name(store)}), {len(ranked)} variant dengan jumlah "
            f"case terbanyak dari {len(counts):,} variant (case_id di tabel = contoh case).",
            f"Jawaban: {n_target:,} dari {n_total:,} case mengandung {target} "
            f"-> {n_target:,} / {n_total:,} x 100% = {pct:.2f}%.",
        ]
    )
    answer = {"top_case_count": n_total, "target_case_count": n_target, "percentage": round(pct, 4)}
    return _finalize(store, request, filtered, evidence, summary, answer)


# ---------------------------------------------------------------------------
# perakitan hasil
# ---------------------------------------------------------------------------
def _finalize(
    store: EventStore,
    request: FilterRequest,
    filtered: pd.DataFrame,
    evidence: pd.DataFrame,
    summary: str,
    answer: Mapping[str, Any],
    warnings: list[str] | None = None,
) -> FilterResult:
    filtered = _sort_events(filtered)
    activities = tuple(sorted(filtered[ACTIVITY_COLUMN].astype(str).unique()))
    raw = _raw_timestamps(store, filtered)
    all_warnings = list(warnings or [])
    if raw is None:
        all_warnings.append(
            "Timestamp zona waktu asli tidak tersedia; tabel & XES memakai timestamp UTC."
        )
    filtered_log = _build_event_log(store, filtered, raw)
    return FilterResult(
        mode=request.mode,
        label=FILTER_LABELS.get(request.mode, request.mode),
        source_name=_source_name(store),
        case_count=int(filtered[CASE_ID_COLUMN].nunique()),
        event_count=int(len(filtered)),
        activity_count=len(activities),
        variant_count=compute_variant_count(filtered),
        activities=activities,
        events_df=_display_events(filtered, raw),
        evidence_df=evidence.reset_index(drop=True),
        analysis_summary=summary,
        answer=dict(answer),
        warnings=tuple(all_warnings),
        filtered_log=filtered_log,
    )


def _display_events(filtered: pd.DataFrame, raw: pd.Series | None) -> pd.DataFrame:
    """tabel event log hasil filter untuk gui (kolom internal disembunyikan)."""
    lead = [c for c in (CASE_ID_COLUMN, ACTIVITY_COLUMN, LIFECYCLE_COLUMN, TIMESTAMP_COLUMN,
                        RESOURCE_COLUMN) if c in filtered.columns]
    rest = [c for c in filtered.columns if c not in lead and c not in _internal_columns]
    view = filtered[lead + rest].copy()
    if raw is not None:
        view[TIMESTAMP_COLUMN] = raw.astype(str).to_numpy()
    return view.reset_index(drop=True)


def _build_event_log(
    store: EventStore, filtered: pd.DataFrame, raw: pd.Series | None
) -> EventLog:
    """bangun EventLog pm4py dari hasil filter, lengkap dengan atribut trace asli."""
    source = _source_info(store) if not _has_case_attribute_columns(filtered) else None
    case_cols = [c for c in filtered.columns
                 if c.startswith(CASE_ATTRIBUTE_PREFIX) and c != CASE_ID_COLUMN]
    event_cols = [c for c in filtered.columns
                  if c not in _internal_columns and not c.startswith(CASE_ATTRIBUTE_PREFIX)]

    work = filtered[event_cols].copy()
    if raw is not None:
        work[TIMESTAMP_COLUMN] = raw.to_numpy()

    log = EventLog()
    case_ids = filtered[CASE_ID_COLUMN].astype(str).to_numpy()
    records = work.to_dict("records")
    trace: Trace | None = None
    current: str | None = None
    for idx, record in enumerate(records):
        case_id = case_ids[idx]
        if case_id != current:
            current = case_id
            attrs: dict[str, Any] = {}
            if source is not None and case_id in source.case_attributes:
                attrs.update(source.case_attributes[case_id])
            elif case_cols:
                row = filtered.iloc[idx]
                for col in case_cols:
                    value = _clean_value(row[col])
                    if value is not None:
                        attrs[col[len(CASE_ATTRIBUTE_PREFIX):]] = value
            attrs["concept:name"] = case_id
            trace = Trace(attributes=attrs)
            log.append(trace)
        event_attrs = {}
        for key, value in record.items():
            cleaned = _clean_value(value)
            if cleaned is not None:
                event_attrs[key] = cleaned
        trace.append(Event(event_attrs))  # type: ignore[union-attr]
    return log


def _clean_value(value: Any) -> Any:
    """ubah nilai pandas/numpy menjadi tipe python yang bisa ditulis pm4py.write_xes."""
    if value is None:
        return None
    if isinstance(value, pd.Timestamp):
        return None if pd.isna(value) else value.to_pydatetime()
    if isinstance(value, datetime):
        return value
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(value, np.generic):
        return value.item()
    return value


# ---------------------------------------------------------------------------
# helper data
# ---------------------------------------------------------------------------
def _ordered_events(store: EventStore) -> pd.DataFrame:
    return _sort_events(store.events)


def _sort_events(events: pd.DataFrame) -> pd.DataFrame:
    if ROW_ID_COLUMN in events.columns:
        return events.sort_values(ROW_ID_COLUMN, kind="stable")
    return events.sort_values([CASE_ID_COLUMN, TRACE_POSITION_COLUMN], kind="stable")


def _case_order(events: pd.DataFrame) -> list[str]:
    return [str(c) for c in pd.unique(events[CASE_ID_COLUMN])]


def _case_variants(events: pd.DataFrame) -> pd.Series:
    """series case id -> tuple concept:name berurutan sesuai _trace_pos."""
    ordered = events.sort_values([ROW_ID_COLUMN], kind="stable") if ROW_ID_COLUMN in events \
        else events
    ordered = ordered.sort_values(TRACE_POSITION_COLUMN, kind="stable")
    seqs = ordered.groupby(CASE_ID_COLUMN, sort=False)[ACTIVITY_COLUMN].agg(
        lambda s: tuple(str(a) for a in s)
    )
    seqs.index = seqs.index.astype(str)
    return seqs.reindex(_case_order(events))


def _cases_containing(events: pd.DataFrame, activity: str) -> set[str]:
    if not activity:
        return set()
    mask = events[ACTIVITY_COLUMN].astype(str) == activity
    return set(events.loc[mask, CASE_ID_COLUMN].astype(str))


def _event_count(events: pd.DataFrame, activity: str) -> int:
    return int((events[ACTIVITY_COLUMN].astype(str) == activity).sum())


def _activity_frequency(events: pd.DataFrame) -> pd.DataFrame:
    grouped = events.groupby(ACTIVITY_COLUMN)
    freq = pd.DataFrame(
        {
            "jumlah_event": grouped.size(),
            "jumlah_case": grouped[CASE_ID_COLUMN].nunique(),
        }
    ).reset_index().rename(columns={ACTIVITY_COLUMN: "activity"})
    return freq.sort_values(["jumlah_event", "activity"], ascending=[False, True],
                            ignore_index=True)


def _case_span_table(store: EventStore, events: pd.DataFrame, case_ids: list[str]) -> pd.DataFrame:
    columns = ["case_id", "jumlah_event", "event_pertama", "event_terakhir", "variant"]
    if not case_ids:
        return pd.DataFrame(columns=columns)
    subset = events[events[CASE_ID_COLUMN].astype(str).isin(case_ids)]
    raw = _raw_timestamps(store, subset)
    ts = raw if raw is not None else subset[TIMESTAMP_COLUMN]
    work = subset.assign(_ts=ts.to_numpy())
    grouped = work.groupby(CASE_ID_COLUMN, sort=False)
    spans = grouped["_ts"].agg(["first", "last", "size"])
    variants = _case_variants(subset)
    return pd.DataFrame(
        {
            "case_id": case_ids,
            "jumlah_event": [int(spans.at[c, "size"]) for c in case_ids],
            "event_pertama": [str(spans.at[c, "first"]) for c in case_ids],
            "event_terakhir": [str(spans.at[c, "last"]) for c in case_ids],
            "variant": [" -> ".join(variants[c]) for c in case_ids],
        },
        columns=columns,
    )


def _source_name(store: EventStore) -> str:
    return str(store.metadata.get("file_name", "dataset aktif"))


def _strip_case_prefix(name: str) -> str:
    name = name.strip()
    return name[len(CASE_ATTRIBUTE_PREFIX):] if name.startswith(CASE_ATTRIBUTE_PREFIX) else name


def _has_case_attribute_columns(events: pd.DataFrame) -> bool:
    return any(c.startswith(CASE_ATTRIBUTE_PREFIX) and c != CASE_ID_COLUMN
               for c in events.columns)


def _case_attribute_values(store: EventStore, events: pd.DataFrame, attr: str) -> pd.Series:
    """nilai mentah atribut trace per case (index = case id, urutan xes)."""
    order = _case_order(events)
    for column in (f"{CASE_ATTRIBUTE_PREFIX}{attr}", attr):
        if column in events.columns:
            series = events.groupby(CASE_ID_COLUMN, sort=False)[column].first()
            series.index = series.index.astype(str)
            return series.reindex(order)

    source = _source_info(store)
    if source is None:
        raise FilterError(
            f"Atribut case '{attr}' tidak ditemukan di log aktif dan file XES asli tidak "
            "dapat dibaca ulang untuk mengambil atribut trace."
        )
    values = [source.case_attributes.get(c, {}).get(attr) for c in order]
    if all(v is None for v in values):
        raise FilterError(f"Atribut trace '{attr}' tidak ada pada satu pun case.")
    return pd.Series(values, index=pd.Index(order, dtype=object), dtype=object)


def _raw_timestamps(store: EventStore, events: pd.DataFrame) -> pd.Series | None:
    """timestamp zona waktu asli xes, sejajar dengan baris ``events``.

    prioritas: kolom ``_raw_timestamp`` bila memang membawa offset non-utc;
    lalu parse langsung file xes asli; terakhir kolom ``_raw_timestamp`` apa adanya.
    (kolom yang diisi dari pm4py biasanya sudah utc, jadi tidak dipercaya begitu saja.)
    """
    column = events[RAW_TIMESTAMP_COLUMN] if RAW_TIMESTAMP_COLUMN in events.columns else None
    if column is not None and _has_non_utc_offset(column):
        return column
    source = _source_info(store)
    if source is None:
        return column
    keys = events[[CASE_ID_COLUMN, TRACE_POSITION_COLUMN]].copy()
    keys[CASE_ID_COLUMN] = keys[CASE_ID_COLUMN].astype(str)
    merged = keys.merge(source.raw_timestamps, how="left",
                        on=[CASE_ID_COLUMN, TRACE_POSITION_COLUMN], validate="one_to_one")
    if merged[RAW_TIMESTAMP_COLUMN].isna().any():
        raise FilterError(
            "File XES asli tidak lagi cocok dengan dataset aktif (event tidak ditemukan). "
            "Impor ulang dataset lalu jalankan filter lagi."
        )
    return pd.Series(merged[RAW_TIMESTAMP_COLUMN].to_numpy(), index=events.index, dtype=object)


def _has_non_utc_offset(values: pd.Series) -> bool:
    for value in values.head(1000):
        offset = getattr(value, "utcoffset", lambda: None)()
        if offset is not None and offset.total_seconds() != 0:
            return True
    return False


def _source_info(store: EventStore) -> _SourceInfo | None:
    """baca atribut trace + timestamp asli dari file xes aktif (sekali, lalu di-cache)."""
    cached = store._cache.get(SOURCE_CACHE_KEY)
    if cached is not None:
        return cached or None  # False = sudah dicoba dan gagal

    path = store.metadata.get("file_path")
    if not path or not Path(str(path)).is_file():
        store._cache[SOURCE_CACHE_KEY] = False
        return None
    try:
        info = read_xes_source(path)
    except Exception:
        store._cache[SOURCE_CACHE_KEY] = False
        return None
    store._cache[SOURCE_CACHE_KEY] = info
    return info


def read_xes_source(path: str | Path) -> _SourceInfo:
    """parse xes langsung (tanpa pm4py) agar offset zona waktu asli tidak hilang.

    pm4py 2.7.23.13 (``pm4py.util.dt_parsing``) selalu mengonversi ``time:timestamp``
    ke utc saat membaca xes, sehingga ``trace[0]["time:timestamp"]`` dari pm4py
    sudah bukan zona waktu asli. fungsi ini membaca nilai string xes apa adanya
    (mis. ``2011-11-01T00:30:35.000+01:00``) dengan ``datetime.fromisoformat``.

    urutan trace/event dan aturan case id sama dengan ``loader._extract_rows_from_legacy_log``
    (trace tanpa event dilewati, case id dari atribut trace ``concept:name``).
    a1 boleh memakai fungsi ini untuk mengisi kolom ``_raw_timestamp`` dan ``case:*``.
    """
    import gzip
    import xml.etree.ElementTree as et

    path = Path(path)
    with path.open("rb") as probe:
        is_gzip = probe.read(2) == b"\x1f\x8b"
    handle = gzip.open(path, "rb") if is_gzip else path.open("rb")

    case_attributes: dict[str, dict[str, Any]] = {}
    case_col: list[str] = []
    pos_col: list[int] = []
    ts_col: list[Any] = []

    stack: list[str] = []
    trace_attrs: dict[str, Any] = {}
    trace_ts: list[Any] = []
    event_ts: Any = None
    event_case_id: Any = None
    first_event_case_id: Any = None

    with handle:
        for kind, elem in et.iterparse(handle, events=("start", "end")):
            tag = elem.tag.rsplit("}", 1)[-1]
            if kind == "start":
                if tag == "trace":
                    trace_attrs, trace_ts, first_event_case_id = {}, [], None
                elif tag == "event":
                    event_ts, event_case_id = None, None
                stack.append(tag)
                continue

            stack.pop()
            parent = stack[-1] if stack else None
            key = elem.get("key")
            if parent == "trace" and key is not None and tag in _xes_value_types:
                trace_attrs[key] = _parse_xes_value(tag, elem.get("value"))
            elif parent == "event" and key == TIMESTAMP_COLUMN and tag == "date":
                event_ts = _parse_xes_value(tag, elem.get("value"))
            elif parent == "event" and key == CASE_ID_COLUMN:
                event_case_id = elem.get("value")
            elif tag == "event" and parent == "trace":
                trace_ts.append(event_ts)
                if first_event_case_id is None:
                    first_event_case_id = event_case_id
                elem.clear()
            elif tag == "trace":
                if trace_ts:  # sama dengan loader: trace kosong tidak dihitung
                    case_id = trace_attrs.get(CASE_ID_COLUMN) or trace_attrs.get(ACTIVITY_COLUMN)
                    if case_id is None or str(case_id).strip() == "":
                        case_id = first_event_case_id
                    case_id = str(case_id)
                    case_attributes[case_id] = trace_attrs
                    case_col.extend([case_id] * len(trace_ts))
                    pos_col.extend(range(len(trace_ts)))
                    ts_col.extend(trace_ts)
                elem.clear()

    raw = pd.DataFrame(
        {
            CASE_ID_COLUMN: case_col,
            TRACE_POSITION_COLUMN: pd.Series(pos_col, dtype="int64"),
            RAW_TIMESTAMP_COLUMN: pd.Series(ts_col, dtype=object),
        }
    )
    return _SourceInfo(case_attributes=case_attributes, raw_timestamps=raw)


_xes_value_types = frozenset({"string", "date", "int", "float", "boolean", "id"})


def _parse_xes_value(tag: str, value: str | None) -> Any:
    if value is None:
        return None
    try:
        if tag == "date":
            text = value[:-1] + "+00:00" if value.endswith("Z") else value
            return datetime.fromisoformat(text)
        if tag == "int":
            return int(value)
        if tag == "float":
            return float(value)
        if tag == "boolean":
            return value.strip().lower() == "true"
    except ValueError:
        return value
    return value
