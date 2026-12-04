"""Analisis O_Cancelled yang kemudian diikuti O_Accepted.

count       = case unik dengan O_Cancelled di posisi i dan O_Accepted di j > i
denominator = seluruh case log aktif (sebelum filter)
percentage  = 100 * count / denominator
Analisis level CASE, bukan per offer. Tidak ada angka hard-code.
"""

import pandas as pd

from src.core.activity_options import BLANK_ACTIVITY_NOTE, is_blank
from src.core.event_store import CASE_ID_COLUMN, EventStore
from src.core.ordering import (
    eventually_follows_pairs,
    find_activity_label,
    missing_columns,
)
from src.core.result import AnalysisResult

EXERCISE_ID = "11.22"
CANCELLED = "O_Cancelled"
ACCEPTED = "O_Accepted"



def build_rule(first_activity: str = CANCELLED, then_activity: str = ACCEPTED) -> str:
    return (
        f"Case dipilih bila ada event {first_activity} pada posisi trace i dan event "
        f"{then_activity} pada posisi j dengan i < j (eventually follows: tidak harus "
        "bersebelahan, tidak harus offer yang sama, urutan menurut _trace_pos asli XES). "
        "Case dihitung sekali. "
        "Persentase = case terpilih / seluruh case log aktif x 100%."
    )


RULE = build_rule()


def _events(store: EventStore | pd.DataFrame) -> pd.DataFrame:
    return store if isinstance(store, pd.DataFrame) else store.events


def _not_ok(
    denominator: int, status: str, notes: str, rule: str = RULE
) -> AnalysisResult:
    # count=0 hanya placeholder; status != "ok" berarti angka ini BUKAN jawaban.
    return AnalysisResult(
        exercise_id=EXERCISE_ID,
        rule_description=rule,
        count=0,
        denominator=denominator,
        case_ids=[],
        status=status,
        notes=notes,
    )


def run_11_22(
    store: EventStore | pd.DataFrame,
    first_activity: str = CANCELLED,
    then_activity: str = ACCEPTED,
) -> AnalysisResult:
    """Eventually-follows ``first_activity`` -> ``then_activity`` (default = nama BPIC17).

    Kolom bukti tetap bernama ``cancel_*`` / ``accept_*`` demi kompatibilitas ekspor;
    ``cancel_*`` = event pertama, ``accept_*`` = event berikutnya.
    """
    events = _events(store)
    rule = build_rule(first_activity, then_activity)

    missing = missing_columns(events)
    if missing:
        return _not_ok(0, "error", f"Kolom wajib tidak ada: {missing}", rule)

    denominator = int(events[CASE_ID_COLUMN].nunique())
    if denominator == 0:
        return _not_ok(
            0, "unavailable",
            "Log kosong: tidak ada case pada dataset aktif, persentase tidak dapat dihitung.",
            rule,
        )

    if is_blank(first_activity) or is_blank(then_activity):
        return _not_ok(denominator, "unavailable", BLANK_ACTIVITY_NOTE, rule)

    cancel_label = find_activity_label(events, first_activity)
    accept_label = find_activity_label(events, then_activity)
    not_found = [
        name
        for name, label in (
            (first_activity, cancel_label),
            (then_activity, accept_label),
        )
        if label is None
    ]
    if not_found:
        return _not_ok(
            denominator, "unavailable",
            f"Aktivitas target tidak ditemukan pada log aktif: {', '.join(not_found)}.",
            rule,
        )

    evidence = eventually_follows_pairs(events, cancel_label, accept_label)
    case_ids = evidence["case_id"].tolist()
    count = len(case_ids)
    notes = f"Label dipakai: '{cancel_label}' -> '{accept_label}'."
    if count == 0:
        notes += " Tidak ada case yang memenuhi aturan (hasil 0 yang sah)."

    return AnalysisResult(
        exercise_id=EXERCISE_ID,
        rule_description=rule,
        count=count,
        denominator=denominator,
        case_ids=case_ids,
        percentage=100.0 * count / denominator,
        evidence=evidence,
        notes=notes,
    )
