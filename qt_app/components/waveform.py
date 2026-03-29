from __future__ import annotations

from typing import List

from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QPainter, QColor, QPen
from PySide6.QtWidgets import QWidget

from qt_app.theme import COLORS


class WaveformCompareWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(180)
        self.original_wave: List[float] = []
        self.processed_wave: List[float] = []

    def set_waves(self, original: List[float], processed: List[float]) -> None:
        self.original_wave = original or []
        self.processed_wave = processed or []
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = self.rect().adjusted(6, 6, -6, -6)
        painter.fillRect(rect, QColor(COLORS["bg_2"]))

        if not self.original_wave and not self.processed_wave:
            painter.setPen(QColor(COLORS["text_2"]))
            painter.drawText(rect, Qt.AlignCenter, "Waveform compare will appear after analysis")
            return

        mid_y = rect.center().y()
        painter.setPen(QPen(QColor(COLORS["line"]), 1))
        painter.drawLine(rect.left(), int(mid_y), rect.right(), int(mid_y))

        self._draw_wave(painter, rect, self.original_wave, QColor(COLORS["accent"]))
        self._draw_wave(painter, rect, self.processed_wave, QColor(COLORS["ok"]))

    def _draw_wave(self, painter: QPainter, rect: QRectF, values: List[float], color: QColor) -> None:
        if not values:
            return
        painter.setPen(QPen(color, 1.2))
        count = len(values)
        if count < 2:
            return
        width = rect.width()
        height = rect.height()
        for i in range(count - 1):
            x0 = rect.left() + (i / (count - 1)) * width
            x1 = rect.left() + ((i + 1) / (count - 1)) * width
            y0 = rect.center().y() - (values[i] * (height * 0.42))
            y1 = rect.center().y() - (values[i + 1] * (height * 0.42))
            painter.drawLine(int(x0), int(y0), int(x1), int(y1))


class SpectrumWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(160)
        self.bars: List[float] = []

    def set_bars(self, bars: List[float]) -> None:
        self.bars = bars or []
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = self.rect().adjusted(6, 6, -6, -6)
        painter.fillRect(rect, QColor(COLORS["bg_2"]))
        if not self.bars:
            painter.setPen(QColor(COLORS["text_2"]))
            painter.drawText(rect, Qt.AlignCenter, "Spectrum delta preview")
            return

        bar_count = len(self.bars)
        bar_width = max(2.0, rect.width() / max(bar_count, 1))
        for idx, value in enumerate(self.bars):
            norm = max(0.0, min(1.0, float(value)))
            h = rect.height() * norm
            x = rect.left() + idx * bar_width
            y = rect.bottom() - h
            color = QColor(COLORS["accent_2"] if norm < 0.8 else COLORS["warn"])
            painter.fillRect(QRectF(x + 0.8, y, bar_width - 1.6, h), color)

