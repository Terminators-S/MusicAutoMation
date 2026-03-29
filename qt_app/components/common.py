from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QLabel,
    QHBoxLayout,
    QPushButton,
    QFrame,
)

from qt_app.theme import status_color


class MetricCard(QFrame):
    def __init__(self, title: str, value: str = "-", parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("Card")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(6)

        self.title_label = QLabel(title.upper(), self)
        self.title_label.setProperty("role", "metric_label")
        layout.addWidget(self.title_label)

        self.value_label = QLabel(value, self)
        self.value_label.setProperty("role", "metric_value")
        layout.addWidget(self.value_label)
        layout.addStretch(1)

    def set_value(self, value: str) -> None:
        self.value_label.setText(value)


class SectionHeader(QWidget):
    def __init__(self, title: str, subtitle: str = "", parent: Optional[QWidget] = None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        title_label = QLabel(title, self)
        title_label.setProperty("role", "heading")
        layout.addWidget(title_label)
        if subtitle:
            subtitle_label = QLabel(subtitle, self)
            subtitle_label.setProperty("role", "subtle")
            subtitle_label.setWordWrap(True)
            layout.addWidget(subtitle_label)


class StatusBadge(QLabel):
    def __init__(self, text: str = "", parent: Optional[QWidget] = None):
        super().__init__(text, parent)
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumHeight(22)
        self.set_contents(text)

    def set_contents(self, text: str) -> None:
        self.setText(text)
        color = status_color(text)
        self.setStyleSheet(
            f"QLabel {{ background: {color}20; color: {color}; border: 1px solid {color}; "
            "border-radius: 11px; padding: 2px 8px; font-weight: 700; font-size: 11px; }}"
        )


class ActionBar(QWidget):
    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.layout = QHBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(8)
        self.layout.addStretch(1)

    def add_button(self, label: str, variant: str = "", stretch: bool = False) -> QPushButton:
        button = QPushButton(label, self)
        if variant:
            button.setProperty("variant", variant)
        if stretch:
            self.layout.insertWidget(self.layout.count() - 1, button, 1)
        else:
            self.layout.insertWidget(self.layout.count() - 1, button)
        return button

