"""Dropdown aktivitas yang dapat diedit, diisi dari log aktif (general-purpose)."""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtWidgets import QComboBox, QWidget


class ActivityCombo(QComboBox):
    """Combo editable berisi aktivitas log; pengguna juga boleh mengetik nama exact."""

    def __init__(self, placeholder: str = "Pilih aktivitas...", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setEditable(True)
        self.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.setMinimumWidth(240)
        line_edit = self.lineEdit()
        if line_edit is not None:
            line_edit.setPlaceholderText(placeholder)

    def set_choices(self, choices: Sequence[str], current: str = "") -> None:
        """Ganti daftar pilihan tanpa memicu sinyal perubahan."""
        self.blockSignals(True)
        self.clear()
        self.addItems(list(choices))
        self.setCurrentText(current)
        self.blockSignals(False)

    def value(self) -> str:
        return self.currentText().strip()
