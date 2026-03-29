from __future__ import annotations

from typing import Dict, Any

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QFileDialog,
    QFrame,
    QGridLayout,
)

from qt_app.components.common import SectionHeader, MetricCard
from qt_app.components.waveform import WaveformCompareWidget, SpectrumWidget


class ComparePage(QWidget):
    run_compare = Signal(str, str)
    auto_pair = Signal()
    play_file = Signal(str)
    pause_playback = Signal()
    stop_playback = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.original_path = ""
        self.processed_path = ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)
        layout.addWidget(
            SectionHeader(
                "Compare & Analysis",
                "A/B Analysis View with waveform/spectrum overview and loudness deltas.",
                self,
            )
        )

        file_row = QGridLayout()
        self.original_edit = QLineEdit(self)
        self.original_edit.setPlaceholderText("Original track path")
        self.processed_edit = QLineEdit(self)
        self.processed_edit.setPlaceholderText("Processed track path")
        self.btn_browse_original = QPushButton("Browse Original", self)
        self.btn_browse_processed = QPushButton("Browse Processed", self)
        self.btn_auto_pair = QPushButton("Auto Pair", self)
        self.btn_analyze = QPushButton("Run Analysis", self)
        self.btn_analyze.setProperty("variant", "primary")

        self.btn_browse_original.clicked.connect(lambda: self._browse_file("original"))
        self.btn_browse_processed.clicked.connect(lambda: self._browse_file("processed"))
        self.btn_auto_pair.clicked.connect(self.auto_pair.emit)
        self.btn_analyze.clicked.connect(self._emit_compare)

        file_row.addWidget(QLabel("Original"), 0, 0)
        file_row.addWidget(self.original_edit, 0, 1)
        file_row.addWidget(self.btn_browse_original, 0, 2)
        file_row.addWidget(QLabel("Processed"), 1, 0)
        file_row.addWidget(self.processed_edit, 1, 1)
        file_row.addWidget(self.btn_browse_processed, 1, 2)
        file_row.addWidget(self.btn_auto_pair, 2, 1)
        file_row.addWidget(self.btn_analyze, 2, 2)
        layout.addLayout(file_row)

        transport = QHBoxLayout()
        self.btn_play_original = QPushButton("A: Play Original", self)
        self.btn_play_processed = QPushButton("B: Play Processed", self)
        self.btn_pause = QPushButton("Pause / Resume", self)
        self.btn_stop = QPushButton("Stop", self)
        self.btn_stop.setProperty("variant", "danger")
        self.btn_play_original.clicked.connect(lambda: self.play_file.emit(self.original_edit.text().strip()))
        self.btn_play_processed.clicked.connect(lambda: self.play_file.emit(self.processed_edit.text().strip()))
        self.btn_pause.clicked.connect(self.pause_playback.emit)
        self.btn_stop.clicked.connect(self.stop_playback.emit)
        for btn in [self.btn_play_original, self.btn_play_processed, self.btn_pause, self.btn_stop]:
            transport.addWidget(btn)
        transport.addStretch(1)
        layout.addLayout(transport)

        metric_grid = QGridLayout()
        metric_grid.setSpacing(8)
        self.card_lufs = MetricCard("Loudness Delta", "-", self)
        self.card_tp = MetricCard("True Peak Delta", "-", self)
        self.card_phase = MetricCard("Phase Delta", "-", self)
        self.card_clip = MetricCard("Clipping Delta", "-", self)
        metric_grid.addWidget(self.card_lufs, 0, 0)
        metric_grid.addWidget(self.card_tp, 0, 1)
        metric_grid.addWidget(self.card_phase, 1, 0)
        metric_grid.addWidget(self.card_clip, 1, 1)

        upper = QHBoxLayout()
        upper.addLayout(metric_grid, 1)
        status_panel = QFrame(self)
        status_panel.setObjectName("Panel")
        sp_layout = QVBoxLayout(status_panel)
        sp_layout.addWidget(SectionHeader("Analysis View", "Stereo width / phase / loudness overview", status_panel))
        self.analysis_text = QLabel("Select tracks and run analysis.", status_panel)
        self.analysis_text.setWordWrap(True)
        sp_layout.addWidget(self.analysis_text)
        upper.addWidget(status_panel, 1)
        layout.addLayout(upper)

        self.wave_widget = WaveformCompareWidget(self)
        layout.addWidget(self.wave_widget)
        self.spectrum_widget = SpectrumWidget(self)
        layout.addWidget(self.spectrum_widget)

    def _browse_file(self, role: str) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Audio File",
            "",
            "Audio Files (*.wav *.mp3 *.flac *.aiff);;All Files (*.*)",
        )
        if not path:
            return
        if role == "original":
            self.original_edit.setText(path)
        else:
            self.processed_edit.setText(path)

    def _emit_compare(self) -> None:
        original = self.original_edit.text().strip()
        processed = self.processed_edit.text().strip()
        if not original or not processed:
            self.analysis_text.setText("Input validation warning: select both Original and Processed tracks.")
            return
        self.analysis_text.setText("Analysis running...")
        self.run_compare.emit(original, processed)

    def set_auto_pair(self, original: str, processed: str) -> None:
        self.original_edit.setText(original)
        self.processed_edit.setText(processed)

    def apply_compare_result(self, payload: Dict[str, Any]) -> None:
        deltas = payload.get("deltas", {})
        self.card_lufs.set_value(deltas.get("lufs", "-"))
        self.card_tp.set_value(deltas.get("true_peak", "-"))
        self.card_phase.set_value(deltas.get("phase", "-"))
        self.card_clip.set_value(deltas.get("clipping", "-"))
        self.analysis_text.setText(payload.get("summary", "Analysis complete."))
        self.wave_widget.set_waves(payload.get("original_wave", []), payload.get("processed_wave", []))
        self.spectrum_widget.set_bars(payload.get("spectrum_delta", []))
