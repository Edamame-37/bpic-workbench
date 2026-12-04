"""Pilihan aktivitas dinamis dari log aktif (general-purpose, tanpa nama BPIC17).

Dipakai panel Exercise 11.7 / 11.22 / Rework untuk mengisi dropdown dari aktivitas
yang benar-benar ada pada log yang diimpor, bukan dari daftar tetap.
"""

from __future__ import annotations

from collections.abc import Sequence

from src.core.event_store import ACTIVITY_COLUMN, EventStore

BLANK_ACTIVITY_NOTE = "Aktivitas belum dipilih: pilih nama aktivitas pada parameter analisis."


def activity_choices(store: EventStore | None) -> list[str]:
    """Aktivitas unik log aktif, urut frekuensi menurun lalu abjad (label asli)."""
    if store is None or store.events.empty:
        return []
    counts = store.events[ACTIVITY_COLUMN].dropna().astype(str).value_counts()
    ordered = sorted(counts.items(), key=lambda item: (-int(item[1]), str(item[0])))
    return [str(name) for name, _count in ordered]


def pick_defaults(choices: Sequence[str], defaults: Sequence[str]) -> list[str]:
    """Nilai awal dropdown.

    Default (mis. nama BPIC17) dipertahankan bila log kosong atau memuat minimal satu
    nama default; bila log jelas berbeda (tidak ada satu pun nama default), semua
    dikosongkan agar pengguna memilih sendiri dan tidak ada nama asing yang menyesatkan.
    """
    if not choices or any(name in choices for name in defaults):
        return list(defaults)
    return ["" for _ in defaults]


def is_blank(name: str | None) -> bool:
    return name is None or str(name).strip() == ""
