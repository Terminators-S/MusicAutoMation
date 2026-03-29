from __future__ import annotations

from typing import List, Dict, Any

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QComboBox,
    QLineEdit,
    QPushButton,
    QPlainTextEdit,
)

from qt_app.components.common import SectionHeader


class SessionActivityPage(QWidget):
    clear_requested = Signal()
    open_log_file = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.events: List[Dict[str, Any]] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(10)
        root.addWidget(
            SectionHeader(
                "Session Activity",
                "Structured operational logs with severity/stage/track filtering and timing visibility.",
                self,
            )
        )

        controls = QHBoxLayout()
        self.severity_filter = QComboBox(self)
        self.severity_filter.addItems(["ALL", "DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"])
        self.stage_filter = QLineEdit(self)
        self.stage_filter.setPlaceholderText("Filter by stage")
        self.track_filter = QLineEdit(self)
        self.track_filter.setPlaceholderText("Filter by track")
        self.btn_apply = QPushButton("Apply Filter", self)
        self.btn_clear = QPushButton("Clear View", self)
        self.btn_open = QPushButton("Open Log File", self)
        self.btn_apply.clicked.connect(self.render)
        self.btn_clear.clicked.connect(self.clear_requested.emit)
        self.btn_open.clicked.connect(self.open_log_file.emit)
        controls.addWidget(self.severity_filter)
        controls.addWidget(self.stage_filter, 1)
        controls.addWidget(self.track_filter, 1)
        controls.addWidget(self.btn_apply)
        controls.addWidget(self.btn_clear)
        controls.addWidget(self.btn_open)
        root.addLayout(controls)

        self.log_text = QPlainTextEdit(self)
        self.log_text.setReadOnly(True)
        root.addWidget(self.log_text, 1)

    def append_event(self, event: Dict[str, Any]) -> None:
        self.events.append(event)
        self.render()

    def set_events(self, events: List[Dict[str, Any]]) -> None:
        self.events = list(events)
        self.render()

    def clear_events(self) -> None:
        self.events.clear()
        self.log_text.clear()

    def render(self) -> None:
        sev = self.severity_filter.currentText()
        stage_q = self.stage_filter.text().strip().lower()
        track_q = self.track_filter.text().strip().lower()
        lines = []
        for ev in self.events:
            if sev != "ALL" and ev.get("level", "INFO").upper() != sev:
                continue
            stage = ev.get("stage", "-")
            track = ev.get("track", "-")
            if stage_q and stage_q not in stage.lower():
                continue
            if track_q and track_q not in track.lower():
                continue
            lines.append(
                f"{ev.get('timestamp', '')} [{ev.get('level', 'INFO')}] "
                f"[{stage}] [{track}] {ev.get('message', '')}"
            )
        self.log_text.setPlainText("\n".join(lines[-400:]))
        self.log_text.verticalScrollBar().setValue(self.log_text.verticalScrollBar().maximum())

