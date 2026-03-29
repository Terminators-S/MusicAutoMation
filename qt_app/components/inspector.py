from __future__ import annotations

from typing import Dict, Any

from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel, QTextEdit, QPushButton, QHBoxLayout

from qt_app.components.common import StatusBadge


class InspectorPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Inspector")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        heading = QLabel("Track Inspector", self)
        heading.setProperty("role", "heading")
        layout.addWidget(heading)

        subtitle = QLabel("Stage Status, Delivery Assets, and Recovery Actions", self)
        subtitle.setProperty("role", "subtle")
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)

        self.track_label = QLabel("-", self)
        self.track_label.setWordWrap(True)
        layout.addWidget(self.track_label)

        self.status_badge = StatusBadge("Awaiting Jobs", self)
        layout.addWidget(self.status_badge)

        self.stage_label = QLabel("Stage: -", self)
        layout.addWidget(self.stage_label)
        self.profile_label = QLabel("Profile: -", self)
        layout.addWidget(self.profile_label)
        self.assets_label = QLabel("Delivery Assets: -", self)
        layout.addWidget(self.assets_label)
        self.path_label = QLabel("Source: -", self)
        self.path_label.setWordWrap(True)
        layout.addWidget(self.path_label)

        timeline_title = QLabel("Stage Timeline", self)
        timeline_title.setProperty("role", "subtle")
        layout.addWidget(timeline_title)

        self.timeline_text = QTextEdit(self)
        self.timeline_text.setReadOnly(True)
        layout.addWidget(self.timeline_text, 1)

        action_row = QHBoxLayout()
        self.retry_button = QPushButton("Retry Stage", self)
        self.recover_button = QPushButton("Recover Failed Batch", self)
        self.open_source_button = QPushButton("Open Source", self)
        self.open_output_button = QPushButton("Open Output Folder", self)
        for button in [self.retry_button, self.recover_button, self.open_source_button, self.open_output_button]:
            action_row.addWidget(button)
        layout.addLayout(action_row)

    def clear(self) -> None:
        self.update_job({})

    def update_job(self, job: Dict[str, Any]) -> None:
        if not job:
            self.track_label.setText("-")
            self.status_badge.set_contents("Awaiting Jobs")
            self.stage_label.setText("Stage: -")
            self.profile_label.setText("Profile: -")
            self.assets_label.setText("Delivery Assets: -")
            self.path_label.setText("Source: -")
            self.timeline_text.setPlainText("")
            return

        self.track_label.setText(job.get("track", "-"))
        self.status_badge.set_contents(job.get("status", "pending").title())
        self.stage_label.setText(f"Stage: {job.get('stage', '-')}")
        self.profile_label.setText(f"Profile: {job.get('profile', '-')}")
        transcript = job.get("transcript_state", "Pending")
        result = job.get("result", "Pending")
        self.assets_label.setText(f"Delivery Assets: Transcript {transcript} | Result {result}")
        self.path_label.setText(f"Source: {job.get('source_path', '-')}")
        self.timeline_text.setPlainText("\n".join(job.get("timeline", [])))

