from __future__ import annotations

from typing import List, Dict, Any

from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
)
from PySide6.QtGui import QColor, QBrush

from qt_app.components.common import MetricCard, SectionHeader
from qt_app.theme import status_color


class ReleaseReadinessPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(10)
        root.addWidget(
            SectionHeader(
                "Release Readiness",
                "Delivery Assets, Output Integrity, and packaging status before final export.",
                self,
            )
        )

        card_row = QHBoxLayout()
        self.card_total = MetricCard("Files", "0", self)
        self.card_ready = MetricCard("Ready", "0", self)
        self.card_review = MetricCard("Review Recommended", "0", self)
        self.card_missing = MetricCard("Missing Asset", "0", self)
        for card in [self.card_total, self.card_ready, self.card_review, self.card_missing]:
            card_row.addWidget(card)
        root.addLayout(card_row)

        action_row = QHBoxLayout()
        self.btn_refresh = QPushButton("Refresh Summary", self)
        self.btn_open_output = QPushButton("Open Output Folder", self)
        self.btn_open_lyrics = QPushButton("Open Delivery Assets", self)
        action_row.addWidget(self.btn_refresh)
        action_row.addWidget(self.btn_open_output)
        action_row.addWidget(self.btn_open_lyrics)
        action_row.addStretch(1)
        root.addLayout(action_row)

        self.table = QTableWidget(0, 7, self)
        self.table.setHorizontalHeaderLabels(
            ["Track", "Master", "Lyrics", "Subtitles", "Readiness", "Exported", "Updated"]
        )
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        root.addWidget(self.table, 1)

    def set_rows(self, rows: List[Dict[str, Any]]) -> None:
        total = len(rows)
        ready = sum(1 for r in rows if r.get("readiness") == "Ready")
        review = sum(1 for r in rows if r.get("readiness") == "Review Recommended")
        missing = sum(1 for r in rows if r.get("readiness") == "Missing Asset")
        self.card_total.set_value(str(total))
        self.card_ready.set_value(str(ready))
        self.card_review.set_value(str(review))
        self.card_missing.set_value(str(missing))

        self.table.setRowCount(total)
        for row_idx, row in enumerate(rows):
            values = [
                row.get("track", ""),
                row.get("master", "No"),
                row.get("lyrics", "No"),
                row.get("subtitles", "No"),
                row.get("readiness", "Review Recommended"),
                row.get("exported", "No"),
                row.get("updated", "-"),
            ]
            for col_idx, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if col_idx == 4:
                    color = status_color(str(value))
                    item.setForeground(QBrush(QColor(color)))
                self.table.setItem(row_idx, col_idx, item)
        self.table.resizeColumnsToContents()
