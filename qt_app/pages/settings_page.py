from __future__ import annotations

from typing import Dict, Any

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QGridLayout,
    QGroupBox,
    QLabel,
    QComboBox,
    QDoubleSpinBox,
    QSpinBox,
    QCheckBox,
    QLineEdit,
    QPushButton,
    QHBoxLayout,
)

from qt_app.components.common import SectionHeader


class SettingsPage(QWidget):
    save_requested = Signal(dict)
    reload_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(10)
        root.addWidget(
            SectionHeader(
                "Settings & Presets",
                "Processing Profile, Mastering Target, QC thresholds, monitoring, and export rules.",
                self,
            )
        )

        grid = QGridLayout()
        grid.setSpacing(8)
        root.addLayout(grid, 1)

        self.group_profile = QGroupBox("Processing Profile", self)
        gp = QGridLayout(self.group_profile)
        self.profile_combo = QComboBox(self.group_profile)
        self.profile_combo.addItems(["Streaming Clean", "Punchy Pop", "Broadcast Tight", "Acoustic Natural"])
        self.demucs_combo = QComboBox(self.group_profile)
        self.demucs_combo.addItems(["htdemucs_ft", "htdemucs", "mdx_extra"])
        self.device_combo = QComboBox(self.group_profile)
        self.device_combo.addItems(["Auto", "CUDA", "CPU"])
        gp.addWidget(QLabel("Profile"), 0, 0)
        gp.addWidget(self.profile_combo, 0, 1)
        gp.addWidget(QLabel("Stem Model"), 1, 0)
        gp.addWidget(self.demucs_combo, 1, 1)
        gp.addWidget(QLabel("Device Preference"), 2, 0)
        gp.addWidget(self.device_combo, 2, 1)
        grid.addWidget(self.group_profile, 0, 0)

        self.group_master = QGroupBox("Mastering Target", self)
        gm = QGridLayout(self.group_master)
        self.lufs_spin = QDoubleSpinBox(self.group_master)
        self.lufs_spin.setRange(-30.0, -5.0)
        self.lufs_spin.setSingleStep(0.5)
        self.tp_spin = QDoubleSpinBox(self.group_master)
        self.tp_spin.setRange(-5.0, 0.0)
        self.tp_spin.setSingleStep(0.1)
        self.naming_edit = QLineEdit(self.group_master)
        self.naming_edit.setPlaceholderText("{track}_master.wav")
        gm.addWidget(QLabel("Target LUFS"), 0, 0)
        gm.addWidget(self.lufs_spin, 0, 1)
        gm.addWidget(QLabel("True Peak (dBTP)"), 1, 0)
        gm.addWidget(self.tp_spin, 1, 1)
        gm.addWidget(QLabel("Naming Rule"), 2, 0)
        gm.addWidget(self.naming_edit, 2, 1)
        grid.addWidget(self.group_master, 0, 1)

        self.group_transcribe = QGroupBox("Transcription & QC", self)
        gt = QGridLayout(self.group_transcribe)
        self.transcribe_enabled = QCheckBox("Enable Lyrics/Subtitles", self.group_transcribe)
        self.transcribe_model = QComboBox(self.group_transcribe)
        self.transcribe_model.addItems(["tiny", "base", "small", "medium", "large", "large-v3"])
        self.phase_spin = QDoubleSpinBox(self.group_transcribe)
        self.phase_spin.setRange(-1.0, 1.0)
        self.phase_spin.setSingleStep(0.05)
        self.qc_low_spin = QDoubleSpinBox(self.group_transcribe)
        self.qc_low_spin.setRange(-30.0, 0.0)
        self.qc_low_spin.setSingleStep(0.5)
        self.qc_high_spin = QDoubleSpinBox(self.group_transcribe)
        self.qc_high_spin.setRange(-30.0, 0.0)
        self.qc_high_spin.setSingleStep(0.5)
        gt.addWidget(self.transcribe_enabled, 0, 0, 1, 2)
        gt.addWidget(QLabel("Transcription Model"), 1, 0)
        gt.addWidget(self.transcribe_model, 1, 1)
        gt.addWidget(QLabel("Phase Floor"), 2, 0)
        gt.addWidget(self.phase_spin, 2, 1)
        gt.addWidget(QLabel("LUFS Low"), 3, 0)
        gt.addWidget(self.qc_low_spin, 3, 1)
        gt.addWidget(QLabel("LUFS High"), 4, 0)
        gt.addWidget(self.qc_high_spin, 4, 1)
        grid.addWidget(self.group_transcribe, 1, 0, 1, 2)

        self.group_macros = QGroupBox("Signal Chain Macros", self)
        gx = QGridLayout(self.group_macros)
        self.tone_spin = QSpinBox(self.group_macros)
        self.tone_spin.setRange(-10, 10)
        self.balance_spin = QSpinBox(self.group_macros)
        self.balance_spin.setRange(-10, 10)
        self.width_spin = QSpinBox(self.group_macros)
        self.width_spin.setRange(-10, 10)
        gx.addWidget(QLabel("Tonal Shaping"), 0, 0)
        gx.addWidget(self.tone_spin, 0, 1)
        gx.addWidget(QLabel("Balance"), 1, 0)
        gx.addWidget(self.balance_spin, 1, 1)
        gx.addWidget(QLabel("Stereo Width"), 2, 0)
        gx.addWidget(self.width_spin, 2, 1)
        grid.addWidget(self.group_macros, 2, 0)

        self.group_ops = QGroupBox("Monitoring & Logging", self)
        go = QGridLayout(self.group_ops)
        self.monitor_autostart = QCheckBox("Auto-start Monitoring on launch", self.group_ops)
        self.log_level_combo = QComboBox(self.group_ops)
        self.log_level_combo.addItems(["INFO", "DEBUG", "WARNING", "ERROR"])
        go.addWidget(self.monitor_autostart, 0, 0, 1, 2)
        go.addWidget(QLabel("Session Log Level"), 1, 0)
        go.addWidget(self.log_level_combo, 1, 1)
        grid.addWidget(self.group_ops, 2, 1)

        action_row = QHBoxLayout()
        self.btn_save = QPushButton("Save Preset", self)
        self.btn_save.setProperty("variant", "primary")
        self.btn_reload = QPushButton("Reload Saved", self)
        action_row.addWidget(self.btn_save)
        action_row.addWidget(self.btn_reload)
        action_row.addStretch(1)
        root.addLayout(action_row)

        self.btn_save.clicked.connect(self._emit_save)
        self.btn_reload.clicked.connect(self.reload_requested.emit)

    def _emit_save(self) -> None:
        self.save_requested.emit(self.read_settings())

    def read_settings(self) -> Dict[str, Any]:
        return {
            "processing_profile": self.profile_combo.currentText(),
            "demucs_model": self.demucs_combo.currentText(),
            "device_pref": self.device_combo.currentText(),
            "master_lufs": self.lufs_spin.value(),
            "master_true_peak": self.tp_spin.value(),
            "naming_rule": self.naming_edit.text().strip() or "{track}_master.wav",
            "tone_macro": self.tone_spin.value(),
            "balance_macro": self.balance_spin.value(),
            "width_macro": self.width_spin.value(),
            "transcription_enabled": self.transcribe_enabled.isChecked(),
            "transcription_model": self.transcribe_model.currentText(),
            "monitor_autostart": self.monitor_autostart.isChecked(),
            "log_level": self.log_level_combo.currentText(),
            "qc_phase_floor": self.phase_spin.value(),
            "qc_lufs_low": self.qc_low_spin.value(),
            "qc_lufs_high": self.qc_high_spin.value(),
        }

    def apply_settings(self, data: Dict[str, Any]) -> None:
        self.profile_combo.setCurrentText(data.get("processing_profile", "Streaming Clean"))
        self.demucs_combo.setCurrentText(data.get("demucs_model", "htdemucs_ft"))
        self.device_combo.setCurrentText(data.get("device_pref", "Auto"))
        self.lufs_spin.setValue(float(data.get("master_lufs", -14.0)))
        self.tp_spin.setValue(float(data.get("master_true_peak", -1.0)))
        self.naming_edit.setText(data.get("naming_rule", "{track}_master.wav"))
        self.tone_spin.setValue(int(data.get("tone_macro", 0)))
        self.balance_spin.setValue(int(data.get("balance_macro", 0)))
        self.width_spin.setValue(int(data.get("width_macro", 0)))
        self.transcribe_enabled.setChecked(bool(data.get("transcription_enabled", True)))
        self.transcribe_model.setCurrentText(data.get("transcription_model", "large-v3"))
        self.monitor_autostart.setChecked(bool(data.get("monitor_autostart", False)))
        self.log_level_combo.setCurrentText(str(data.get("log_level", "INFO")).upper())
        self.phase_spin.setValue(float(data.get("qc_phase_floor", 0.0)))
        self.qc_low_spin.setValue(float(data.get("qc_lufs_low", -16.0)))
        self.qc_high_spin.setValue(float(data.get("qc_lufs_high", -8.0)))
