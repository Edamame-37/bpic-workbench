"""Font-aware label wrapping and transition sizing."""

from __future__ import annotations

from dataclasses import dataclass
import unicodedata

from PySide6.QtGui import QFont, QFontMetricsF, QGuiApplication

from src.core.petri_layout.config import LayoutConfig


@dataclass(frozen=True, slots=True)
class MeasuredLabel:
    original: str
    wrapped: str
    width: float
    height: float


class _FallbackMetrics:
    def __init__(self, font_px: float) -> None:
        self.font_px = font_px

    def horizontalAdvance(self, text: str) -> float:
        units = sum(
            1.0 if unicodedata.east_asian_width(character) in {"W", "F"} else 0.56
            for character in text
        )
        return units * self.font_px

    def lineSpacing(self) -> float:
        return self.font_px * 1.25


def _font_metrics(config: LayoutConfig) -> QFontMetricsF | _FallbackMetrics:
    if QGuiApplication.instance() is None:
        return _FallbackMetrics(config.label_font_px)
    font = QFont(config.font_family)
    font.setPixelSize(round(config.label_font_px))
    return QFontMetricsF(font)


def _split_long_word(
    word: str,
    metrics: QFontMetricsF | _FallbackMetrics,
    max_width: float,
) -> list[str]:
    chunks: list[str] = []
    current = ""
    for character in word:
        candidate = current + character
        if current and metrics.horizontalAdvance(candidate) > max_width:
            chunks.append(current)
            current = character
        else:
            current = candidate
    if current:
        chunks.append(current)
    return chunks or [word]


def measure_label(text: str, config: LayoutConfig) -> MeasuredLabel:
    metrics = _font_metrics(config)
    words: list[str] = []
    for word in text.split() or [text]:
        if metrics.horizontalAdvance(word) > config.label_max_width:
            words.extend(_split_long_word(word, metrics, config.label_max_width))
        else:
            words.append(word)

    lines: list[str] = []
    current = ""
    for word in words:
        candidate = word if not current else f"{current} {word}"
        if current and metrics.horizontalAdvance(candidate) > config.label_max_width:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    if not lines:
        lines = [""]

    width = max(metrics.horizontalAdvance(line) for line in lines)
    height = metrics.lineSpacing() * len(lines)
    return MeasuredLabel(text, "\n".join(lines), width, height)


def transition_size(label: MeasuredLabel, config: LayoutConfig) -> tuple[float, float]:
    return (
        max(config.transition_min_width, label.width + 2 * config.padding_x),
        max(config.transition_min_height, label.height + 2 * config.padding_y),
    )
