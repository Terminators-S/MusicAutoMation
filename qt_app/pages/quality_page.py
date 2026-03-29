from __future__ import annotations

from typing import List, Dict, Any

from PySide6.QtCore import Signal
from PySide6.QtGui import QColor, QBrush
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QTableWidget,
    QTableWidgetItem,
    QPushButton,
    QLabel,
    QFileDialog,
    QComboBox,
    QTextEdit,
)

from qt_app.components.common import MetricCard, SectionHeader
from qt_app.theme import status_color


class QualityControlPage(QWidget):
    run_batch = Signal(list)
    load_all_masters = Signal()

    COLUMNS = ["Track", "Status", "LUFS", "True Peak", "Clipping", "Phase", "Mono", "Notes"]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows: List[Dict[str, Any]] = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)
        layout.addWidget(
            SectionHeader(
                "Quality Control",
                "Output Integrity validation with PASS/WARN/FAIL severities and issue explanations.",
                self,
            )
        )

        card_row = QHBoxLayout()
        self.card_total = MetricCard("Analyzed", "0", self)
        self.card_pass = MetricCard("PASS", "0", self)
        self.card_warn = MetricCard("WARN", "0", self)
        self.card_fail = MetricCard("FAIL", "0", self)
        for card in [self.card_total, self.card_pass, self.card_warn, self.card_fail]:
            card_row.addWidget(card)
        layout.addLayout(card_row)

        controls = QHBoxLayout()
        self.btn_select = QPushButton("Select Files", self)
        self.btn_all = QPushButton("Load All Masters", self)
        self.btn_run = QPushButton("Run Batch QC", self)
        self.btn_run.setProperty("variant", "primary")
        self.filter_combo = QComboBox(self)
        self.filter_combo.addItems(["All", "PASS", "WARN", "FAIL"])
        self.filter_combo.currentTextChanged.connect(self.apply_filter)
        self.btn_select.clicked.connect(self._select_files)
        self.btn_all.clicked.connect(self.load_all_masters.emit)
        self.btn_run.clicked.connect(self._run_batch)
        controls.addWidget(self.btn_select)
        controls.addWidget(self.btn_all)
        controls.addWidget(self.btn_run)
        controls.addStretch(1)
        controls.addWidget(QLabel("Filter Status"))
        controls.addWidget(self.filter_combo)
        layout.addLayout(controls)

        self.table = QTableWidget(0, len(self.COLUMNS), self)
        self.table.setHorizontalHeaderLabels(self.COLUMNS)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.verticalHeader().setVisible(False)
        self.table.itemSelectionChanged.connect(self._on_select)
        layout.addWidget(self.table, 2)

        self.detail_text = QTextEdit(self)
        self.detail_text.setReadOnly(True)
        self.detail_text.setPlaceholderText("Issue explanation panel for selected track.")
        layout.addWidget(self.detail_text, 1)

        self.pending_paths: List[str] = []

    def _select_files(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Select Audio Files",
            "",
            "Audio Files (*.wav *.mp3 *.flac *.aiff);;All Files (*.*)",
        )
        if paths:
            self.pending_paths = paths

    def _run_batch(self) -> None:
        if self.pending_paths:
            self.run_batch.emit(list(self.pending_paths))

    def set_pending_files(self, paths: List[str]) -> None:
        self.pending_paths = list(paths)

    def update_reports(self, reports: List[Dict[str, Any]]) -> None:
        self.rows = list(reports)
        total = len(reports)
        pass_count = sum(1 for r in reports if r.get("status") == "PASS")
        warn_count = sum(1 for r in reports if r.get("status") == "WARN")
        fail_count = sum(1 for r in reports if r.get("status") == "FAIL")
        self.card_total.set_value(str(total))
        self.card_pass.set_value(str(pass_count))
        self.card_warn.set_value(str(warn_count))
        self.card_fail.set_value(str(fail_count))
        self._render_rows()

    def _render_rows(self) -> None:
        filter_status = self.filter_combo.currentText()
        visible = [r for r in self.rows if filter_status == "All" or r.get("status") == filter_status]
        self.table.setRowCount(len(visible))
        for row_idx, report in enumerate(visible):
            loud = report.get("loudness", {})
            mono = report.get("mono_fold_loss_db")
            notes = "; ".join(msg for _, msg in report.get("issues", [])[:2]) if report.get("issues") else "-"
            values = [
                report.get("track", report.get("file_name", report.get("file_path", ""))),
                report.get("status", "-"),
                f"{loud.get('input_i', '-') if loud.get('analysis_available') else '-'}",
                f"{loud.get('input_tp', '-') if loud.get('analysis_available') else '-'}",
                f"{report.get('clipped_percent', 0.0):.4f}%",
                f"{report.get('phase_correlation', '-')}",
                f"{mono:.2f} dB" if mono is not None else "-",
                notes,
            ]
            for col_idx, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if col_idx == 1:
                    color = status_color(report.get("status", ""))
                    item.setForeground(QBrush(QColor(color)))
                self.table.setItem(row_idx, col_idx, item)
            self.table.setVerticalHeaderItem(row_idx, QTableWidgetItem(report.get("file_path", "")))
        self.table.resizeColumnsToContents()

    def apply_filter(self, _value: str) -> None:
        self._render_rows()

    def _on_select(self) -> None:
        selected = self.table.selectedItems()
        if not selected:
            return
        row = selected[0].row()
        vh = self.table.verticalHeaderItem(row)
        if not vh:
            return
        path = vh.text()
        report = next((r for r in self.rows if r.get("file_path") == path), None)
        if not report:
            return
        lines = [
            f"Track: {report.get('file_name', report.get('file_path', '-'))}",
            f"Status: {report.get('status')}",
            f"Sample Rate: {report.get('sample_rate')}",
            f"Channels: {report.get('channels')}",
            "",
            "Issue Details:",
        ]
        for level, msg in report.get("issues", []):
            lines.append(f"[{level}] {msg}")
        self.detail_text.setPlainText("\n".join(lines))
