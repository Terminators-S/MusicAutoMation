from __future__ import annotations

from typing import Dict, Any, List

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QPushButton,
    QFrame,
)

from qt_app.components.common import MetricCard, SectionHeader, StatusBadge


class DashboardPage(QWidget):
    quick_action = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(10)

        root.addWidget(
            SectionHeader(
                "Dashboard",
                "Session visibility for Monitoring Active state, Output Integrity, and Delivery Assets.",
                self,
            )
        )

        metric_grid = QGridLayout()
        metric_grid.setSpacing(8)
        self.card_monitor = MetricCard("Monitoring", "Stopped", self)
        self.card_device = MetricCard("Device", "Not initialized", self)
        self.card_processed = MetricCard("Files Processed", "0", self)
        self.card_avg = MetricCard("Avg Processing Time", "-", self)
        self.card_active = MetricCard("Active", "0", self)
        self.card_pending = MetricCard("Awaiting Jobs", "0", self)
        self.card_failed = MetricCard("Failed", "0", self)
        cards = [
            self.card_monitor,
            self.card_device,
            self.card_processed,
            self.card_avg,
            self.card_active,
            self.card_pending,
            self.card_failed,
        ]
        for idx, card in enumerate(cards):
            metric_grid.addWidget(card, idx // 3, idx % 3)
        root.addLayout(metric_grid)

        path_panel = QFrame(self)
        path_panel.setObjectName("Panel")
        path_layout = QVBoxLayout(path_panel)
        path_layout.addWidget(SectionHeader("Session Paths", "Monitored folders and export locations", path_panel))
        self.input_path = QLabel("-", path_panel)
        self.input_path.setWordWrap(True)
        self.output_path = QLabel("-", path_panel)
        self.output_path.setWordWrap(True)
        path_layout.addWidget(self.input_path)
        path_layout.addWidget(self.output_path)
        root.addWidget(path_panel)

        lower = QHBoxLayout()
        lower.setSpacing(8)
        root.addLayout(lower, 1)

        activity_panel = QFrame(self)
        activity_panel.setObjectName("Panel")
        activity_layout = QVBoxLayout(activity_panel)
        activity_layout.addWidget(SectionHeader("Session Activity", "Recent processing events", activity_panel))
        self.activity_list = QListWidget(activity_panel)
        activity_layout.addWidget(self.activity_list, 1)
        lower.addWidget(activity_panel, 3)

        qc_panel = QFrame(self)
        qc_panel.setObjectName("Panel")
        qc_layout = QVBoxLayout(qc_panel)
        qc_layout.addWidget(SectionHeader("Quality Control Snapshot", "Latest PASS/WARN/FAIL summary", qc_panel))
        self.latest_qc_badge = StatusBadge("Review Recommended", qc_panel)
        qc_layout.addWidget(self.latest_qc_badge)
        self.latest_qc_text = QLabel("No Quality Control batch has been run yet.", qc_panel)
        self.latest_qc_text.setWordWrap(True)
        qc_layout.addWidget(self.latest_qc_text)
        self.latest_transcript = QLabel("Delivery Assets: Transcript Pending", qc_panel)
        self.latest_transcript.setWordWrap(True)
        qc_layout.addWidget(self.latest_transcript)

        action_row = QHBoxLayout()
        self.btn_add = QPushButton("Add Tracks", qc_panel)
        self.btn_start = QPushButton("Start Monitoring", qc_panel)
        self.btn_process = QPushButton("Process Queue", qc_panel)
        for action, button in [
            ("add_tracks", self.btn_add),
            ("start_monitoring", self.btn_start),
            ("process_queue", self.btn_process),
        ]:
            button.setProperty("variant", "primary" if action != "add_tracks" else "")
            button.clicked.connect(lambda _=False, a=action: self.quick_action.emit(a))
            action_row.addWidget(button)
        qc_layout.addLayout(action_row)
        lower.addWidget(qc_panel, 2)

    def set_paths(self, input_path: str, output_path: str) -> None:
        self.input_path.setText(f"Monitored Input: {input_path}")
        self.output_path.setText(f"Output Folder: {output_path}")

    def update_metrics(self, metrics: Dict[str, Any]) -> None:
        self.card_monitor.set_value(metrics.get("monitor_state", "Stopped"))
        self.card_device.set_value(metrics.get("device_state", "Not initialized"))
        self.card_processed.set_value(str(metrics.get("processed", 0)))
        self.card_avg.set_value(metrics.get("avg_time", "-"))
        self.card_active.set_value(str(metrics.get("active", 0)))
        self.card_pending.set_value(str(metrics.get("pending", 0)))
        self.card_failed.set_value(str(metrics.get("failed", 0)))
        self.latest_transcript.setText(metrics.get("transcript_summary", "Delivery Assets: Transcript Pending"))

    def set_recent_activity(self, events: List[str]) -> None:
        self.activity_list.clear()
        for event in events[-40:]:
            self.activity_list.addItem(event)

    def set_qc_summary(self, title: str, detail: str) -> None:
        self.latest_qc_badge.set_contents(title)
        self.latest_qc_text.setText(detail)
