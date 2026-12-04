import pandas as pd

from src.core.activity_options import BLANK_ACTIVITY_NOTE, is_blank
from src.core.cycle_time import get_case_durations, mean_duration_days
from src.core.event_store import (
    ACTIVITY_COLUMN,
    CASE_ID_COLUMN,
    ROW_ID_COLUMN,
    TIMESTAMP_COLUMN,
    TRACE_POSITION_COLUMN,
    EventStore,
)
from src.core.result import AnalysisResult

ACCEPTED = "O_Accepted"
REFUSED = "O_Refused"
CANCELLED = "O_Cancelled"

EMPTY_LOG_NOTE = "Log kosong: tidak ada case pada dataset aktif, hasil tidak dapat dihitung."

OPTIONAL_EVIDENCE_COLUMNS = ("lifecycle:transition", "org:resource")


def _rule_c(accepted: str) -> str:
    return f"Successful: case mengandung >= 1 event {accepted} (case dihitung 1x)"


def _rule_d(refused: str) -> str:
    return f"Unsuccessful: case mengandung >= 1 event {refused} (boleh overlap dengan C)"


def _rule_e(cancelled: str) -> str:
    return f"Canceled: event TERAKHIR (_trace_pos terbesar) adalah {cancelled}"


def _evidence(events: pd.DataFrame, *, one_per_case: bool = False) -> pd.DataFrame:
    columns = [
        ROW_ID_COLUMN,
        CASE_ID_COLUMN,
        TRACE_POSITION_COLUMN,
        ACTIVITY_COLUMN,
        TIMESTAMP_COLUMN,
    ] + [c for c in OPTIONAL_EVIDENCE_COLUMNS if c in events.columns]
    ordered = events[columns].sort_values(
        [TRACE_POSITION_COLUMN, ROW_ID_COLUMN], kind="stable"
    )
    if one_per_case:
        ordered = ordered.groupby(CASE_ID_COLUMN, sort=False).head(1)
    return ordered.reset_index(drop=True)


def _selected(
    exercise_id: str,
    rule: str,
    case_ids: pd.Series,
    durations: pd.DataFrame,
    evidence: pd.DataFrame | None = None,
    extra_note: str = "",
) -> AnalysisResult:
    selected_ids = set(case_ids.tolist())
    ids = [
        case_id
        for case_id in durations[CASE_ID_COLUMN].tolist()
        if case_id in selected_ids
    ]
    return AnalysisResult(
        exercise_id=exercise_id,
        rule_description=rule,
        count=len(ids),
        denominator=len(durations),
        case_ids=ids,
        mean_days=mean_duration_days(durations, set(ids)),
        evidence=evidence,
        notes=(
            "" if ids else " ".join(
                ["Tidak ada case yang memenuhi aturan (mean = N/A).", extra_note]
            ).strip()
        ),
    )


def _contains(events: pd.DataFrame, activity: str) -> pd.DataFrame:
    return events[events[ACTIVITY_COLUMN] == activity]


def _last_events(events: pd.DataFrame) -> pd.DataFrame:
    ordered = events.sort_values(
        [TRACE_POSITION_COLUMN, ROW_ID_COLUMN], kind="stable"
    )
    return ordered.groupby(CASE_ID_COLUMN, sort=False).tail(1)


def _empty_results(
    accepted: str = ACCEPTED, refused: str = REFUSED, cancelled: str = CANCELLED
) -> list[AnalysisResult]:
    specifications = (
        ("11.7 A", "Jumlah case unik pada seluruh log aktif"),
        (
            "11.7 B",
            "Mean (timestamp maksimum - minimum) seluruh case, satuan hari",
        ),
        ("11.7 C", f"Case mengandung minimal satu event {accepted}"),
        ("11.7 D", f"Case mengandung minimal satu event {refused}"),
        ("11.7 E", f"Event terakhir menurut _trace_pos adalah {cancelled}"),
    )
    return [
        AnalysisResult(
            exercise_id=exercise_id,
            rule_description=rule,
            count=0,
            denominator=0,
            case_ids=[],
            status="unavailable",
            notes=EMPTY_LOG_NOTE,
        )
        for exercise_id, rule in specifications
    ]


def _blank_result(exercise_id: str, rule: str, denominator: int) -> AnalysisResult:
    # count=0 hanya placeholder; status != "ok" berarti angka ini BUKAN jawaban.
    return AnalysisResult(
        exercise_id=exercise_id,
        rule_description=rule,
        count=0,
        denominator=denominator,
        case_ids=[],
        status="unavailable",
        notes=BLANK_ACTIVITY_NOTE,
    )


def _missing_note(events: pd.DataFrame, activity: str) -> str:
    present = bool((events[ACTIVITY_COLUMN] == activity).any())
    return "" if present else f"Aktivitas '{activity}' tidak ditemukan pada log aktif."


def run_11_7(
    store: EventStore,
    accepted: str = ACCEPTED,
    refused: str = REFUSED,
    cancelled: str = CANCELLED,
) -> list[AnalysisResult]:
    """Hitung 11.7 A-E. Nama aktivitas bisa diatur (default = nama BPIC17).

    ``accepted`` / ``refused``: aturan "case mengandung event"; ``cancelled``: aturan
    "event terakhir". Aktivitas yang dikosongkan menghasilkan status ``unavailable``.
    """
    events = store.events
    durations = get_case_durations(store)
    all_ids = durations[CASE_ID_COLUMN].tolist()
    if not all_ids:
        return _empty_results(accepted, refused, cancelled)

    result_a = AnalysisResult(
        exercise_id="11.7 A",
        rule_description="Jumlah case unik pada seluruh log aktif",
        count=len(all_ids),
        denominator=len(all_ids),
        case_ids=all_ids,
    )
    result_b = _selected(
        "11.7 B",
        "Mean (timestamp maksimum - minimum) seluruh case, satuan hari",
        durations[CASE_ID_COLUMN],
        durations,
    )

    total = len(durations)
    last = _last_events(events)

    if is_blank(accepted):
        result_c = _blank_result("11.7 C", _rule_c("(belum dipilih)"), total)
    else:
        found = _contains(events, accepted)
        result_c = _selected(
            "11.7 C",
            _rule_c(accepted),
            found[CASE_ID_COLUMN],
            durations,
            _evidence(found, one_per_case=True),
            _missing_note(events, accepted),
        )

    if is_blank(refused):
        result_d = _blank_result("11.7 D", _rule_d("(belum dipilih)"), total)
    else:
        found = _contains(events, refused)
        result_d = _selected(
            "11.7 D",
            _rule_d(refused),
            found[CASE_ID_COLUMN],
            durations,
            _evidence(found, one_per_case=True),
            _missing_note(events, refused),
        )

    if is_blank(cancelled):
        result_e = _blank_result("11.7 E", _rule_e("(belum dipilih)"), total)
    else:
        canceled = last[last[ACTIVITY_COLUMN] == cancelled]
        result_e = _selected(
            "11.7 E",
            _rule_e(cancelled),
            canceled[CASE_ID_COLUMN],
            durations,
            _evidence(canceled),
            _missing_note(events, cancelled),
        )

    return [result_a, result_b, result_c, result_d, result_e]
