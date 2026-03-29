from __future__ import annotations

import os
from typing import List, Dict, Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QBrush
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QTableWidget,
    QTableWidgetItem,
    QLineEdit,
    QLabel,
    QPushButton,
    QHeaderView,
)

from qt_app.components.common import SectionHeader
from qt_app.theme import status_color


class QueuePage(QWidget):
    add_tracks = Signal()
    start_monitoring = Signal()
    stop_monitoring = Signal()
    process_queue = Signal()
    pause_queue = Signal()
    stop_queue = Signal()
    clear_queue = Signal()
    retry_selected = Signal(str)
    recover_failed = Signal()
    open_source = Signal(str)
    open_output = Signal(str)
    row_selected = Signal(str)

    COLUMNS = ["Track", "Status", "Stage", "Progress", "Profile", "Duration", "Output", "Updated"]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows: List[Dict[str, Any]] = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)
        layout.addWidget(
            SectionHeader(
                "Processing Queue",
                "Queue management for Stage Status, retry/recover actions, and delivery output tracking.",
                self,
            )
        )

        control_row = QHBoxLayout()
        self.btn_add = QPushButton("Add Tracks", self)
        self.btn_start_mon = QPushButton("Start Monitoring", self)
        self.btn_stop_mon = QPushButton("Stop Monitoring", self)
        self.btn_process = QPushButton("Process Queue", self)
        self.btn_pause = QPushButton("Pause", self)
        self.btn_stop = QPushButton("Stop Queue", self)
        self.btn_clear = QPushButton("Clear Queue", self)
        for btn, signal in [
            (self.btn_add, self.add_tracks),
            (self.btn_start_mon, self.start_monitoring),
            (self.btn_stop_mon, self.stop_monitoring),
            (self.btn_process, self.process_queue),
            (self.btn_pause, self.pause_queue),
            (self.btn_stop, self.stop_queue),
            (self.btn_clear, self.clear_queue),
        ]:
            if btn in {self.btn_process, self.btn_start_mon}:
                btn.setProperty("variant", "primary")
            if btn in {self.btn_stop_mon, self.btn_stop}:
                btn.setProperty("variant", "danger")
            btn.clicked.connect(signal.emit)
            control_row.addWidget(btn)
        control_row.addStretch(1)
        layout.addLayout(control_row)

        tool_row = QHBoxLayout()
        self.search_input = QLineEdit(self)
        self.search_input.setPlaceholderText("Search Track / Status / Stage")
        self.search_input.textChanged.connect(self.apply_search_filter)
        tool_row.addWidget(self.search_input, 1)
        self.btn_retry = QPushButton("Retry Selected", self)
        self.btn_recover = QPushButton("Recover Failed Batch", self)
        self.btn_source = QPushButton("Open Source", self)
        self.btn_output = QPushButton("Open Output", self)
        self.btn_retry.clicked.connect(self._emit_retry_selected)
        self.btn_recover.clicked.connect(self.recover_failed.emit)
        self.btn_source.clicked.connect(self._emit_open_source)
        self.btn_output.clicked.connect(self._emit_open_output)
        for btn in [self.btn_retry, self.btn_recover, self.btn_source, self.btn_output]:
            tool_row.addWidget(btn)
        layout.addLayout(tool_row)

        self.table = QTableWidget(0, len(self.COLUMNS), self)
        self.table.setHorizontalHeaderLabels(self.COLUMNS)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.setSortingEnabled(True)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.itemSelectionChanged.connect(self._on_select)
        self.table.setAlternatingRowColors(True)
        layout.addWidget(self.table, 1)

        self.empty_label = QLabel(self)
        self.empty_label.setObjectName("QueueEmptyState")
        self.empty_label.setText(
            "Awaiting Jobs. Add tracks or start monitoring to populate the Processing Queue."
        )
        self.empty_label.setWordWrap(True)
        self.empty_label.setProperty("role", "subtle")
        self.empty_label.setAlignment(Qt.AlignCenter)
        self.empty_label.hide()
        layout.addWidget(self.empty_label)

    def set_pause_state(self, paused: bool) -> None:
        self.btn_pause.setText("Resume" if paused else "Pause")

    def update_rows(self, rows: List[Dict[str, Any]]) -> None:
        self.rows = list(rows)
        is_empty = len(rows) == 0
        self.table.setVisible(not is_empty)
        self.empty_label.setVisible(is_empty)
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            output_cell = "-"
            output_path = str(row.get("output_path", "") or "").strip()
            if output_path and output_path != "-":
                output_cell = os.path.basename(output_path)
            elif row.get("result"):
                output_cell = str(row.get("result"))
            values = [
                row.get("track", ""),
                row.get("status", "").title(),
                row.get("stage", ""),
                row.get("progress", ""),
                row.get("profile", ""),
                row.get("duration", ""),
                output_cell,
                row.get("updated", ""),
            ]
            for c, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if c == 0:
                    item.setData(Qt.UserRole, row.get("job_id", ""))
                if c == 1:
                    color = status_color(row.get("status", ""))
                    item.setForeground(QBrush(QColor("#f2f6ff")))
                    bg = QColor(color)
                    bg.setAlpha(80)
                    item.setBackground(QBrush(bg))
                if c in {5, 7}:
                    item.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(r, c, item)
        self.table.setSortingEnabled(True)
        self.apply_search_filter(self.search_input.text())

    def selected_job_id(self) -> str:
        selected = self.table.selectedItems()
        if not selected:
            return ""
        row = selected[0].row()
        track_item = self.table.item(row, 0)
        value = track_item.data(Qt.UserRole) if track_item else ""
        return str(value or "")

    def apply_search_filter(self, text: str) -> None:
        query = (text or "").strip().lower()
        for row_idx in range(self.table.rowCount()):
            if not query:
                self.table.setRowHidden(row_idx, False)
                continue
            match = False
            for col in range(min(4, self.table.columnCount())):
                item = self.table.item(row_idx, col)
                if item and query in item.text().lower():
                    match = True
                    break
            self.table.setRowHidden(row_idx, not match)

    def _on_select(self) -> None:
        job_id = self.selected_job_id()
        if job_id:
            self.row_selected.emit(job_id)

    def _emit_retry_selected(self) -> None:
        job_id = self.selected_job_id()
        if job_id:
            self.retry_selected.emit(job_id)

    def _emit_open_source(self) -> None:
        job_id = self.selected_job_id()
        if job_id:
            self.open_source.emit(job_id)

    def _emit_open_output(self) -> None:
        job_id = self.selected_job_id()
        if job_id:
            self.open_output.emit(job_id)
