from __future__ import annotations

from typing import Dict, Any, List

from PySide6.QtCore import Qt, QPropertyAnimation, QEasingCurve, QParallelAnimationGroup
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QHBoxLayout,
    QVBoxLayout,
    QSplitter,
    QPushButton,
    QLabel,
    QStackedWidget,
)

from qt_app.components.inspector import InspectorPanel
from qt_app.pages.activity_page import SessionActivityPage
from qt_app.pages.compare_page import ComparePage
from qt_app.pages.dashboard_page import DashboardPage
from qt_app.pages.quality_page import QualityControlPage
from qt_app.pages.queue_page import QueuePage
from qt_app.pages.release_page import ReleaseReadinessPage
from qt_app.pages.settings_page import SettingsPage
from qt_app.services.backend_adapter import BackendAdapter
from qt_app.theme import build_palette, build_stylesheet


class MainWindow(QMainWindow):
    SECTIONS = [
        ("dashboard", "Dashboard"),
        ("queue", "Processing Queue"),
        ("compare", "Compare & Analysis"),
        ("quality", "Quality Control"),
        ("release", "Release Readiness"),
        ("activity", "Session Activity"),
        ("settings", "Settings & Presets"),
    ]

    def __init__(self, base_dir: str):
        super().__init__()
        self.base_dir = base_dir
        self.adapter = BackendAdapter(base_dir)
        self.section_buttons: Dict[str, QPushButton] = {}

        self.setWindowTitle("AutoMaster Pro - Professional Audio Finishing Suite")
        self.resize(1680, 980)
        self.setMinimumSize(1340, 760)

        root = QWidget(self)
        self.setCentralWidget(root)
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        split = QSplitter(Qt.Horizontal, root)
        root_layout.addWidget(split)

        self.sidebar = self._build_sidebar(split)
        center = self._build_center(split)
        self.inspector = InspectorPanel(split)
        split.addWidget(self.sidebar)
        split.addWidget(center)
        split.addWidget(self.inspector)
        split.setSizes([230, 1120, 330])
        split.setStretchFactor(1, 1)

        self._wire_signals()
        self._seed_initial_data()
        self._set_section("dashboard")

    def _build_sidebar(self, parent) -> QWidget:
        widget = QWidget(parent)
        widget.setObjectName("Sidebar")
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(6)

        title = QLabel("AUTOMASTER PRO", widget)
        title.setProperty("role", "heading")
        layout.addWidget(title)
        subtitle = QLabel("Professional Audio Finishing Suite", widget)
        subtitle.setProperty("role", "subtle")
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)

        for key, label in self.SECTIONS:
            btn = QPushButton(label, widget)
            btn.setProperty("variant", "nav")
            btn.clicked.connect(lambda _=False, k=key: self._set_section(k))
            layout.addWidget(btn)
            self.section_buttons[key] = btn

        layout.addStretch(1)
        self.monitor_badge = QLabel("Monitoring Stopped", widget)
        self.monitor_badge.setProperty("role", "subtle")
        layout.addWidget(self.monitor_badge)
        return widget

    def _build_center(self, parent) -> QWidget:
        widget = QWidget(parent)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.topbar = QWidget(widget)
        self.topbar.setObjectName("TopBar")
        bar = QHBoxLayout(self.topbar)
        bar.setContentsMargins(12, 10, 12, 10)
        self.section_label = QLabel("Dashboard", self.topbar)
        self.section_label.setProperty("role", "heading")
        self.session_label = QLabel("0 complete | 0 pending", self.topbar)
        self.session_label.setProperty("role", "subtle")
        bar.addWidget(self.section_label)
        bar.addWidget(self.session_label)
        bar.addStretch(1)
        self.btn_global_start = QPushButton("Start Monitoring", self.topbar)
        self.btn_global_start.setProperty("variant", "primary")
        self.btn_global_stop = QPushButton("Stop Monitoring", self.topbar)
        self.btn_global_stop.setProperty("variant", "danger")
        self.btn_global_add = QPushButton("Add Tracks", self.topbar)
        self.btn_global_process = QPushButton("Process Queue", self.topbar)
        for btn in [self.btn_global_start, self.btn_global_stop, self.btn_global_add, self.btn_global_process]:
            bar.addWidget(btn)
        layout.addWidget(self.topbar)

        self.stack = QStackedWidget(widget)
        layout.addWidget(self.stack, 1)

        self.dashboard_page = DashboardPage(self.stack)
        self.queue_page = QueuePage(self.stack)
        self.compare_page = ComparePage(self.stack)
        self.quality_page = QualityControlPage(self.stack)
        self.release_page = ReleaseReadinessPage(self.stack)
        self.activity_page = SessionActivityPage(self.stack)
        self.settings_page = SettingsPage(self.stack)
        self.pages = {
            "dashboard": self.dashboard_page,
            "queue": self.queue_page,
            "compare": self.compare_page,
            "quality": self.quality_page,
            "release": self.release_page,
            "activity": self.activity_page,
            "settings": self.settings_page,
        }
        for key, _label in self.SECTIONS:
            self.stack.addWidget(self.pages[key])
        return widget

    def _wire_signals(self) -> None:
        # Global actions
        self.btn_global_start.clicked.connect(self.adapter.start_monitoring)
        self.btn_global_stop.clicked.connect(self.adapter.stop_monitoring)
        self.btn_global_add.clicked.connect(self.queue_page.add_tracks.emit)
        self.btn_global_process.clicked.connect(self.adapter.process_queue)

        # Dashboard actions
        self.dashboard_page.quick_action.connect(self._handle_dashboard_action)

        # Queue actions
        self.queue_page.add_tracks.connect(self._pick_tracks)
        self.queue_page.start_monitoring.connect(self.adapter.start_monitoring)
        self.queue_page.stop_monitoring.connect(self.adapter.stop_monitoring)
        self.queue_page.process_queue.connect(self.adapter.process_queue)
        self.queue_page.pause_queue.connect(self._toggle_queue_pause)
        self.queue_page.stop_queue.connect(self.adapter.stop_queue)
        self.queue_page.clear_queue.connect(self.adapter.clear_queue)
        self.queue_page.retry_selected.connect(self.adapter.retry_job)
        self.queue_page.recover_failed.connect(self.adapter.recover_failed_batch)
        self.queue_page.open_source.connect(self.adapter.open_job_source)
        self.queue_page.open_output.connect(self.adapter.open_job_output)
        self.queue_page.row_selected.connect(self.adapter.select_job)

        # Compare
        self.compare_page.run_compare.connect(self.adapter.run_compare)
        self.compare_page.auto_pair.connect(self.adapter.auto_pair)
        self.compare_page.play_file.connect(self.adapter.start_playback)
        self.compare_page.pause_playback.connect(self.adapter.pause_resume_playback)
        self.compare_page.stop_playback.connect(self.adapter.stop_playback)

        # QC
        self.quality_page.run_batch.connect(self.adapter.run_qc_batch)
        self.quality_page.load_all_masters.connect(self._load_all_master_files)

        # Release
        self.release_page.btn_refresh.clicked.connect(self.adapter.refresh_release_summary)
        self.release_page.btn_open_output.clicked.connect(self.adapter.open_output_folder)
        self.release_page.btn_open_lyrics.clicked.connect(self.adapter.open_assets_folder)

        # Activity
        self.activity_page.clear_requested.connect(self._clear_activity)
        self.activity_page.open_log_file.connect(self.adapter.open_log_file)

        # Settings
        self.settings_page.save_requested.connect(self.adapter.save_settings)
        self.settings_page.reload_requested.connect(self.adapter.reload_settings)

        # Adapter -> UI
        self.adapter.queue_changed.connect(self._on_queue_changed)
        self.adapter.inspector_job.connect(self.inspector.update_job)
        self.adapter.monitor_changed.connect(self._on_monitor_changed)
        self.adapter.metrics_changed.connect(self._on_metrics_changed)
        self.adapter.log_event.connect(self._on_log_event)
        self.adapter.qc_result.connect(self._on_qc_result)
        self.adapter.qc_status.connect(self._on_qc_status)
        self.adapter.compare_result.connect(self.compare_page.apply_compare_result)
        self.adapter.compare_pair.connect(self.compare_page.set_auto_pair)
        self.adapter.release_rows.connect(self.release_page.set_rows)
        self.adapter.settings_loaded.connect(self.settings_page.apply_settings)

        # Inspector actions
        self.inspector.retry_button.clicked.connect(self._retry_selected_inspector_job)
        self.inspector.recover_button.clicked.connect(self.adapter.recover_failed_batch)
        self.inspector.open_source_button.clicked.connect(self._open_selected_source)
        self.inspector.open_output_button.clicked.connect(self._open_selected_output)

    def _seed_initial_data(self) -> None:
        paths = self.adapter.get_paths()
        self.dashboard_page.set_paths(paths["input"], paths["output"])
        self.activity_page.set_events(self.adapter.get_session_logs())
        self.dashboard_page.set_recent_activity(self.adapter.get_recent_activity())
        self.adapter.emit_initial_state()
        if self.adapter.settings.get("monitor_autostart"):
            self.adapter.start_monitoring()

    def _set_section(self, key: str) -> None:
        if key not in self.pages:
            return
        index = list(self.pages.keys()).index(key)
        self._animate_page_transition(index)
        self.section_label.setText(dict(self.SECTIONS).get(key, "Workspace"))
        for page_key, btn in self.section_buttons.items():
            btn.setProperty("active", "true" if page_key == key else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _animate_page_transition(self, index: int) -> None:
        current = self.stack.currentWidget()
        target = self.stack.widget(index)
        if current is target:
            return
        fade_out = QPropertyAnimation(current, b"windowOpacity")
        fade_out.setDuration(120)
        fade_out.setStartValue(1.0)
        fade_out.setEndValue(0.92)
        fade_out.setEasingCurve(QEasingCurve.OutCubic)
        fade_in = QPropertyAnimation(target, b"windowOpacity")
        fade_in.setDuration(160)
        fade_in.setStartValue(0.92)
        fade_in.setEndValue(1.0)
        fade_in.setEasingCurve(QEasingCurve.OutCubic)
        group = QParallelAnimationGroup(self)
        group.addAnimation(fade_out)
        group.addAnimation(fade_in)
        self.stack.setCurrentIndex(index)
        group.start()

    def _on_queue_changed(self, rows: List[Dict[str, Any]]) -> None:
        self.queue_page.update_rows(rows)

    def _on_monitor_changed(self, running: bool, text: str) -> None:
        self.monitor_badge.setText(text)
        self.session_label.setText("Monitoring Active" if running else "Monitoring Stopped")

    def _on_metrics_changed(self, metrics: Dict[str, Any]) -> None:
        self.dashboard_page.update_metrics(metrics)
        self.dashboard_page.set_recent_activity(self.adapter.get_recent_activity())
        self.session_label.setText(
            f"{metrics.get('processed', 0)} complete | "
            f"{metrics.get('pending', 0)} pending | "
            f"{metrics.get('failed', 0)} failed"
        )

    def _on_log_event(self, event: Dict[str, Any]) -> None:
        self.activity_page.append_event(event)

    def _on_qc_result(self, reports: List[Dict[str, Any]]) -> None:
        self.quality_page.update_reports(reports)
        pass_count = sum(1 for r in reports if r.get("status") == "PASS")
        warn_count = sum(1 for r in reports if r.get("status") == "WARN")
        fail_count = sum(1 for r in reports if r.get("status") == "FAIL")
        top = "PASS" if fail_count == 0 and warn_count == 0 else ("WARN" if fail_count == 0 else "FAIL")
        self.dashboard_page.set_qc_summary(top, f"{pass_count} PASS | {warn_count} WARN | {fail_count} FAIL")

    def _on_qc_status(self, status: str) -> None:
        self.statusBar().showMessage(status, 2500)

    def _pick_tracks(self) -> None:
        from PySide6.QtWidgets import QFileDialog

        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Select Tracks",
            "",
            "Audio Files (*.wav *.mp3 *.flac *.aiff);;All Files (*.*)",
        )
        if paths:
            self.adapter.add_tracks(paths, self.settings_page.profile_combo.currentText())

    def _load_all_master_files(self) -> None:
        paths = self.adapter.get_all_master_files()
        self.quality_page.set_pending_files(paths)
        self.statusBar().showMessage(f"Loaded {len(paths)} master files for Quality Control.", 3000)

    def _toggle_queue_pause(self) -> None:
        self.adapter.pause_queue()
        self.queue_page.set_pause_state(self.adapter.pause_requested)

    def _retry_selected_inspector_job(self) -> None:
        job_id = self.adapter.selected_job_id
        if job_id:
            self.adapter.retry_job(job_id)

    def _open_selected_source(self) -> None:
        job_id = self.adapter.selected_job_id
        if job_id:
            self.adapter.open_job_source(job_id)

    def _open_selected_output(self) -> None:
        job_id = self.adapter.selected_job_id
        if job_id:
            self.adapter.open_job_output(job_id)
        else:
            self.adapter.open_output_folder()

    def _handle_dashboard_action(self, action: str) -> None:
        mapping = {
            "add_tracks": self._pick_tracks,
            "start_monitoring": self.adapter.start_monitoring,
            "process_queue": self.adapter.process_queue,
        }
        fn = mapping.get(action)
        if fn:
            fn()

    def _clear_activity(self) -> None:
        self.adapter.clear_session_logs()
        self.activity_page.clear_events()

    def closeEvent(self, event):
        self.adapter.shutdown()
        super().closeEvent(event)


def run_app(base_dir: str) -> int:
    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    app.setPalette(build_palette())
    app.setStyleSheet(build_stylesheet())
    window = MainWindow(base_dir)
    window.show()
    return app.exec()
