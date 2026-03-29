from __future__ import annotations

import json
import logging
import os
import shutil
import threading
import time
import uuid
from collections import deque
from datetime import datetime
from typing import Any, Dict, List, Optional, TYPE_CHECKING

import numpy as np
import soundfile as sf
from PySide6.QtCore import QObject, Signal
from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from qt_app.models import QueueJob

if TYPE_CHECKING:
    from audio_pipeline import AudioPipeline

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

try:
    import pygame  # type: ignore
    PYGAME_AVAILABLE = True
except Exception:
    pygame = None
    PYGAME_AVAILABLE = False

try:
    import winsound  # type: ignore
    WINSOUND_AVAILABLE = True
except Exception:
    winsound = None
    WINSOUND_AVAILABLE = False


def _infer_stage(message: str) -> str:
    msg = message.lower()
    if "demucs" in msg or "stem" in msg:
        return "Stem Separation"
    if "mix" in msg:
        return "Auto Mix"
    if "master" in msg:
        return "Mastering Target"
    if "transcript" in msg or "lyrics" in msg:
        return "Delivery Assets"
    if "quality" in msg or "qc" in msg:
        return "Quality Control"
    return "-"


def _infer_track(message: str) -> str:
    for marker in ["PROCESS ", "DONE ", "FAIL ", "track="]:
        if marker in message:
            return message.split(marker, 1)[1].split("|")[0].strip()
    return "-"


class _SignalLogHandler(logging.Handler):
    def __init__(self, callback):
        super().__init__()
        self.callback = callback

    def emit(self, record):
        payload = {
            "timestamp": datetime.now().strftime("%H:%M:%S"),
            "level": record.levelname,
            "message": self.format(record),
            "stage": _infer_stage(record.getMessage()),
            "track": _infer_track(record.getMessage()),
        }
        self.callback(payload)


class _MonitorEventHandler(FileSystemEventHandler):
    def __init__(self, adapter: "BackendAdapter"):
        self.adapter = adapter

    def on_created(self, event):
        if event.is_directory:
            return
        path = event.src_path
        if not path.lower().endswith((".wav", ".mp3", ".flac", ".aiff")):
            return
        if "__processed" in os.path.basename(path).lower():
            return
        threading.Thread(target=self.adapter.process_from_monitor, args=(path,), daemon=True).start()


class BackendAdapter(QObject):
    queue_changed = Signal(list)
    inspector_job = Signal(dict)
    monitor_changed = Signal(bool, str)
    metrics_changed = Signal(dict)
    log_event = Signal(dict)
    qc_result = Signal(list)
    qc_status = Signal(str)
    compare_result = Signal(dict)
    compare_pair = Signal(str, str)
    release_rows = Signal(list)
    settings_loaded = Signal(dict)

    def __init__(self, base_dir: str):
        super().__init__()
        self.base_dir = base_dir
        self.dirs = self._setup_dirs()
        self.settings_path = os.path.join(self.dirs["logs"], "ui_settings.json")
        self.settings = self._load_settings()
        self.jobs: List[QueueJob] = []
        self.jobs_lock = threading.Lock()
        self.processing_lock = threading.Lock()
        self.monitor_observer: Optional[Observer] = None
        self.pipeline: Optional[AudioPipeline] = None
        self.is_monitoring = False
        self.is_processing_queue = False
        self.pause_requested = False
        self.stop_requested = False
        self.recent_activity = deque(maxlen=120)
        self.session_logs = deque(maxlen=1200)
        self.files_processed = 0
        self.processing_durations: List[float] = []
        self.failed_count = 0
        self.selected_job_id: Optional[str] = None
        self.current_play_path: Optional[str] = None
        self.is_paused_playback = False
        self._setup_logging()
        self._init_playback_backend()
        self.refresh_release_summary()
        self._emit_metrics()

    def _setup_dirs(self) -> Dict[str, str]:
        dirs = {
            "input": os.path.join(self.base_dir, "1_Raw_Input"),
            "stems": os.path.join(self.base_dir, "2_Processing_Stems"),
            "mixed": os.path.join(self.base_dir, "3_Mixed_Unmastered"),
            "output": os.path.join(self.base_dir, "4_DistroKid_Ready"),
            "lyrics": os.path.join(self.base_dir, "5_Lyrics_Subtitles"),
            "stems_archive": os.path.join(self.base_dir, "6_Stem_Archive"),
            "logs": os.path.join(self.base_dir, "Logs"),
            "errors": os.path.join(self.base_dir, "1_Raw_Input", "_ERROR"),
            "queue_work": os.path.join(self.base_dir, "Queue_Work"),
        }
        for p in dirs.values():
            os.makedirs(p, exist_ok=True)
        return dirs

    def _load_settings(self) -> Dict[str, Any]:
        defaults = {
            "processing_profile": "Streaming Clean",
            "demucs_model": "htdemucs_ft",
            "device_pref": "Auto",
            "master_lufs": -14.0,
            "master_true_peak": -1.0,
            "tone_macro": 0,
            "balance_macro": 0,
            "width_macro": 0,
            "transcription_enabled": True,
            "transcription_model": "large-v3",
            "naming_rule": "{track}_master.wav",
            "monitor_autostart": False,
            "log_level": "INFO",
            "qc_phase_floor": 0.0,
            "qc_lufs_low": -16.0,
            "qc_lufs_high": -8.0,
        }
        if not os.path.exists(self.settings_path):
            return defaults
        try:
            with open(self.settings_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                defaults.update(data)
        except Exception:
            pass
        return defaults

    def save_settings(self, payload: Dict[str, Any]) -> None:
        self.settings.update(payload)
        with open(self.settings_path, "w", encoding="utf-8") as f:
            json.dump(self.settings, f, indent=2, ensure_ascii=True)
        self._apply_runtime_settings()
        self.settings_loaded.emit(dict(self.settings))
        self.log(logging.INFO, "Settings & Presets saved.")

    def reload_settings(self) -> None:
        self.settings = self._load_settings()
        self._apply_runtime_settings()
        self.settings_loaded.emit(dict(self.settings))
        self.log(logging.INFO, "Settings & Presets reloaded.")

    def _setup_logging(self) -> None:
        root = logging.getLogger()
        root.setLevel(logging.INFO)
        fmt = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s", "%H:%M:%S")
        log_file = os.path.join(self.dirs["logs"], "automaster.log")
        if not any(isinstance(h, logging.FileHandler) for h in root.handlers):
            fh = logging.FileHandler(log_file, encoding="utf-8")
            fh.setFormatter(fmt)
            root.addHandler(fh)
        self.qt_log_handler = _SignalLogHandler(self._handle_log_payload)
        self.qt_log_handler.setFormatter(fmt)
        root.addHandler(self.qt_log_handler)
        self._apply_runtime_settings()

    def _apply_runtime_settings(self) -> None:
        level_name = str(self.settings.get("log_level", "INFO")).upper()
        level = getattr(logging, level_name, logging.INFO)
        logging.getLogger().setLevel(level)

    def _init_playback_backend(self) -> None:
        if PYGAME_AVAILABLE:
            try:
                if not pygame.mixer.get_init():
                    pygame.mixer.init(frequency=48000, size=-16, channels=2, buffer=512)
            except Exception:
                pass

    def _handle_log_payload(self, payload: Dict[str, Any]) -> None:
        self.session_logs.append(payload)
        self.recent_activity.append(f"{payload['timestamp']} [{payload['level']}] {payload['message']}")
        self.log_event.emit(payload)
        self._emit_metrics()

    def log(self, level: int, message: str) -> None:
        logging.log(level, message)

    def get_paths(self) -> Dict[str, str]:
        return {"input": self.dirs["input"], "output": self.dirs["output"], "lyrics": self.dirs["lyrics"]}

    def get_recent_activity(self) -> List[str]:
        return list(self.recent_activity)

    def get_session_logs(self) -> List[Dict[str, Any]]:
        return list(self.session_logs)

    def _emit_metrics(self) -> None:
        with self.jobs_lock:
            pending = sum(1 for j in self.jobs if j.status == "pending")
            active = sum(1 for j in self.jobs if j.status == "processing")
            failed = sum(1 for j in self.jobs if j.status == "failed")
            transcript_ready = sum(1 for j in self.jobs if j.transcript_state == "Ready")
        avg = "-"
        if self.processing_durations:
            avg = self._fmt_duration(sum(self.processing_durations) / max(len(self.processing_durations), 1))
        device = self.pipeline.device.upper() if self.pipeline and hasattr(self.pipeline, "device") else "Not initialized"
        self.metrics_changed.emit(
            {
                "monitor_state": "Monitoring Active" if self.is_monitoring else "Monitoring Stopped",
                "device_state": device,
                "processed": self.files_processed,
                "avg_time": avg,
                "pending": pending,
                "active": active,
                "failed": failed,
                "transcript_summary": f"Delivery Assets: {transcript_ready} transcript-ready jobs",
            }
        )

    def _snapshot(self) -> List[Dict[str, Any]]:
        with self.jobs_lock:
            return [j.to_row() for j in self.jobs]

    def _emit_queue(self) -> None:
        self.queue_changed.emit(self._snapshot())
        self._emit_metrics()

    def _new_pipeline(self) -> "AudioPipeline":
        from audio_pipeline import AudioPipeline

        return AudioPipeline(self.dirs, self.settings)

    def _analyze_audio_quality(self, file_path: str) -> Dict[str, Any]:
        from quality_check import analyze_audio_quality

        return analyze_audio_quality(file_path)

    def emit_initial_state(self) -> None:
        self.queue_changed.emit(self._snapshot())
        self.monitor_changed.emit(self.is_monitoring, "Monitoring Active" if self.is_monitoring else "Monitoring Stopped")
        self.settings_loaded.emit(dict(self.settings))
        self._emit_metrics()

    def add_tracks(self, paths: List[str], profile: Optional[str] = None) -> None:
        if not paths:
            return
        p = profile or self.settings.get("processing_profile", "Streaming Clean")
        added = 0
        with self.jobs_lock:
            existing = {os.path.abspath(j.source_path) for j in self.jobs}
            for raw in paths:
                path = os.path.abspath(raw)
                if path in existing:
                    continue
                track = self._normalize_track_name(os.path.basename(path))
                if self._is_already_processed(track):
                    continue
                self.jobs.append(
                    QueueJob(
                        job_id=f"job_{uuid.uuid4().hex[:8]}",
                        track=track,
                        source_path=path,
                        profile=p,
                        timeline=[f"{datetime.now().strftime('%H:%M:%S')}  Awaiting Jobs"],
                    )
                )
                existing.add(path)
                added += 1
        if added:
            self.log(logging.INFO, f"Processing Queue updated: {added} track(s) added.")
        self._emit_queue()

    def clear_queue(self) -> None:
        with self.jobs_lock:
            self.jobs = [j for j in self.jobs if self.is_processing_queue and j.status == "processing"]
        self.log(logging.INFO, "Processing Queue cleared.")
        self._emit_queue()

    def select_job(self, job_id: str) -> None:
        self.selected_job_id = job_id
        with self.jobs_lock:
            row = next((j.to_row() for j in self.jobs if j.job_id == job_id), {})
        self.inspector_job.emit(row)

    def retry_job(self, job_id: str) -> None:
        with self.jobs_lock:
            for j in self.jobs:
                if j.job_id == job_id:
                    j.status = "pending"
                    j.stage = "Retry Stage"
                    j.progress = "Retry requested"
                    j.result = "Retry Stage"
                    j.error = None
                    j.updated = datetime.now()
                    j.timeline.append(f"{j.updated.strftime('%H:%M:%S')}  Retry Stage")
                    break
        self.log(logging.INFO, "Retry Stage requested.")
        self._emit_queue()

    def recover_failed_batch(self) -> None:
        count = 0
        with self.jobs_lock:
            for j in self.jobs:
                if j.status == "failed":
                    j.status = "pending"
                    j.stage = "Recovered"
                    j.progress = "Recovered for re-run"
                    j.result = "Review Recommended"
                    j.error = None
                    j.updated = datetime.now()
                    j.timeline.append(f"{j.updated.strftime('%H:%M:%S')}  Recovered")
                    count += 1
        self.log(logging.INFO, f"Recover Failed Batch: {count} job(s).")
        self._emit_queue()

    def open_job_source(self, job_id: str) -> None:
        with self.jobs_lock:
            j = next((x for x in self.jobs if x.job_id == job_id), None)
        if j and os.path.exists(j.source_path):
            os.startfile(os.path.dirname(j.source_path))

    def open_job_output(self, job_id: str) -> None:
        with self.jobs_lock:
            j = next((x for x in self.jobs if x.job_id == job_id), None)
        if j and j.output_path and os.path.exists(j.output_path):
            os.startfile(os.path.dirname(j.output_path))
        else:
            os.startfile(self.dirs["output"])

    def start_monitoring(self) -> None:
        if self.is_monitoring:
            return
        try:
            self.pipeline = self._new_pipeline()
            self.monitor_observer = Observer()
            self.monitor_observer.schedule(_MonitorEventHandler(self), self.dirs["input"], recursive=False)
            self.monitor_observer.start()
            self.is_monitoring = True
            self.log(logging.INFO, f"Monitoring Active: {self.dirs['input']}")
            self.monitor_changed.emit(True, "Monitoring Active")
            self._emit_metrics()
        except Exception as exc:
            self.is_monitoring = False
            self.monitor_observer = None
            self.log(logging.ERROR, f"Monitoring failed to start: {exc}")
            self.monitor_changed.emit(False, "Monitoring Stopped")

    def stop_monitoring(self) -> None:
        if not self.is_monitoring:
            return
        self.is_monitoring = False
        if self.monitor_observer:
            try:
                self.monitor_observer.stop()
                self.monitor_observer.join(timeout=3)
            except Exception:
                pass
            self.monitor_observer = None
        self.log(logging.INFO, "Monitoring Stopped.")
        self.monitor_changed.emit(False, "Monitoring Stopped")
        self._emit_metrics()

    def process_from_monitor(self, source_path: str) -> None:
        if not os.path.exists(source_path):
            return
        if not self._wait_for_file_stability(source_path):
            self.log(logging.ERROR, f"Monitor ingest failed stability: {os.path.basename(source_path)}")
            return
        if not self.pipeline:
            self.pipeline = self._new_pipeline()
        started = time.perf_counter()
        try:
            with self.processing_lock:
                self.pipeline.process_track(source_path)
            elapsed = time.perf_counter() - started
            self.files_processed += 1
            self.processing_durations.append(elapsed)
        except Exception as exc:
            self.failed_count += 1
            self.log(logging.ERROR, f"Monitor processing failed: {os.path.basename(source_path)} - {exc}")
        finally:
            self.refresh_release_summary()
            self._emit_metrics()

    def process_queue(self) -> None:
        if self.is_processing_queue:
            self.log(logging.WARNING, "Processing Queue already active.")
            return
        self.pause_requested = False
        self.stop_requested = False
        self.is_processing_queue = True
        threading.Thread(target=self._process_queue_worker, daemon=True).start()

    def pause_queue(self) -> None:
        if not self.is_processing_queue:
            return
        self.pause_requested = not self.pause_requested
        self.log(logging.INFO, "Queue paused." if self.pause_requested else "Queue resumed.")

    def stop_queue(self) -> None:
        if not self.is_processing_queue:
            return
        self.stop_requested = True
        self.log(logging.WARNING, "Queue stop requested.")

    def _next_pending(self) -> Optional[QueueJob]:
        with self.jobs_lock:
            for j in self.jobs:
                if j.status == "pending":
                    return j
        return None

    def _process_queue_worker(self) -> None:
        try:
            self.pipeline = self._new_pipeline()
            self.log(logging.INFO, "Processing Queue started.")
            while True:
                if self.stop_requested:
                    break
                while self.pause_requested and not self.stop_requested:
                    time.sleep(0.2)
                job = self._next_pending()
                if not job:
                    break
                self._process_job(job)
        finally:
            self.is_processing_queue = False
            self.pause_requested = False
            self.stop_requested = False
            self.log(logging.INFO, "Processing Queue completed.")
            self._emit_queue()

    def _process_job(self, job: QueueJob) -> None:
        if not self.pipeline:
            self.pipeline = self._new_pipeline()
        source = job.source_path
        track = job.track
        ext = os.path.splitext(source)[1]
        work = os.path.join(self.dirs["queue_work"], f"{track}{ext}")
        temp = False
        started = time.perf_counter()
        self._update(job, status="processing", stage="Stage Status", progress="Validating source file")
        try:
            if self.pipeline.is_already_processed(track):
                self._update(job, status="skipped", stage="Validation", progress="Already processed", result="Skipped")
                return
            if not self._wait_for_file_stability(source):
                raise RuntimeError("Source file is still in use.")
            if os.path.abspath(source) != os.path.abspath(work):
                shutil.copy2(source, work)
                temp = True
            with self.processing_lock:
                if self.pipeline.is_already_processed(track):
                    self._update(job, status="skipped", stage="Validation", progress="Already processed", result="Skipped")
                    return
                self._update(job, stage="Stem Separation", progress="Demucs separating stems")
                stems = self.pipeline.run_demucs(work, track)
                if not stems:
                    raise RuntimeError("Stem separation failed.")
                self._update(job, stage="Auto Mix", progress="Signal Chain mix rendering")
                mix = os.path.join(self.dirs["mixed"], f"{track}_mix.wav")
                if not self.pipeline.run_automix(stems, mix):
                    raise RuntimeError("Auto Mix failed.")
                self._update(job, stage="Mastering Target", progress="Applying loudness profile")
                out = os.path.join(self.dirs["output"], f"{track}_master.wav")
                if not self.pipeline.run_automaster(mix, out):
                    raise RuntimeError("Mastering failed.")
                self._update(job, stage="Delivery Assets", progress="Finalizing transcript assets")
                assets = self.pipeline.finalize_track_assets(track, stems, out) or {}
                t = (assets.get("transcription") or {}).get("success")
                self.pipeline.record_processed(track)
                if self._is_path_within(self.dirs["input"], source):
                    self.pipeline.mark_file_processed(source)
                elapsed = time.perf_counter() - started
                self.files_processed += 1
                self.processing_durations.append(elapsed)
                self._update(
                    job,
                    status="completed",
                    stage="Completed",
                    progress="Output Integrity verified",
                    duration=self._fmt_duration(elapsed),
                    output_path=out,
                    result="Ready" if t else "Review Recommended",
                    transcript_state="Ready" if t else "Pending",
                )
        except Exception as exc:
            self.failed_count += 1
            self._update(
                job,
                status="failed",
                stage="Failed",
                progress=f"Review Recommended: {str(exc)[:120]}",
                result="Review Recommended",
                error=str(exc),
            )
            self.log(logging.ERROR, f"FAIL {track} - {exc}")
        finally:
            if temp and os.path.exists(work):
                try:
                    os.remove(work)
                except OSError:
                    pass
            self.refresh_release_summary()
            self._emit_metrics()

    def _update(self, job: QueueJob, **fields) -> None:
        with self.jobs_lock:
            for key, value in fields.items():
                setattr(job, key, value)
            job.updated = datetime.now()
            mark = f"{job.updated.strftime('%H:%M:%S')}  {job.stage} | {job.progress}"
            if not job.timeline or job.timeline[-1] != mark:
                job.timeline.append(mark)
            snap = job.to_row()
        if self.selected_job_id == job.job_id:
            self.inspector_job.emit(snap)
        self._emit_queue()

    def run_qc_batch(self, file_paths: List[str]) -> None:
        threading.Thread(target=self._qc_worker, args=(list(file_paths),), daemon=True).start()

    def _qc_worker(self, file_paths: List[str]) -> None:
        reports = []
        total = len(file_paths)
        for i, file_path in enumerate(file_paths, start=1):
            self.qc_status.emit(f"Quality Control {i}/{total}: {os.path.basename(file_path)}")
            try:
                rep = self._analyze_audio_quality(file_path)
                rep["track"] = os.path.splitext(os.path.basename(file_path))[0]
                rep["file_name"] = os.path.basename(file_path)
                reports.append(rep)
            except Exception as exc:
                reports.append(
                    {
                        "file_path": file_path,
                        "file_name": os.path.basename(file_path),
                        "track": os.path.splitext(os.path.basename(file_path))[0],
                        "status": "FAIL",
                        "loudness": {"analysis_available": False},
                        "clipped_percent": 0.0,
                        "phase_correlation": None,
                        "mono_fold_loss_db": None,
                        "issues": [("FAIL", f"QC runtime error: {exc}")],
                    }
                )
        self.qc_result.emit(reports)
        self.log(logging.INFO, f"Quality Control complete: {len(reports)} file(s).")

    def run_compare(self, original: str, processed: str) -> None:
        threading.Thread(target=self._compare_worker, args=(original, processed), daemon=True).start()

    def _compare_worker(self, original: str, processed: str) -> None:
        if not os.path.exists(original) or not os.path.exists(processed):
            self.log(logging.ERROR, "Compare failed: file path missing.")
            return
        try:
            rep_a = self._analyze_audio_quality(original)
            rep_b = self._analyze_audio_quality(processed)
            oa = self._read_wave(original)
            pa = self._read_wave(processed)
            spec = self._spectrum_delta(original, processed)
            la = rep_a.get("loudness", {})
            lb = rep_b.get("loudness", {})
            lufs_a = la.get("input_i") if la.get("analysis_available") else None
            lufs_b = lb.get("input_i") if lb.get("analysis_available") else None
            tp_a = la.get("input_tp") if la.get("analysis_available") else None
            tp_b = lb.get("input_tp") if lb.get("analysis_available") else None

            def fd(a, b, u=""):
                if a is None or b is None:
                    return "-"
                return f"{b - a:+.2f} {u}".strip()

            self.compare_result.emit(
                {
                    "summary": f"Analysis View: LUFS {fd(lufs_a, lufs_b, 'LUFS')} | TP {fd(tp_a, tp_b, 'dBTP')}",
                    "deltas": {
                        "lufs": fd(lufs_a, lufs_b, "LUFS"),
                        "true_peak": fd(tp_a, tp_b, "dBTP"),
                        "phase": fd(rep_a.get('phase_correlation'), rep_b.get('phase_correlation')),
                        "clipping": fd(rep_a.get('clipped_percent'), rep_b.get('clipped_percent'), "%"),
                    },
                    "original_wave": oa,
                    "processed_wave": pa,
                    "spectrum_delta": spec,
                }
            )
        except Exception as exc:
            self.log(logging.ERROR, f"Compare failed: {exc}")

    def auto_pair(self) -> None:
        ins = [
            os.path.join(self.dirs["input"], f)
            for f in os.listdir(self.dirs["input"])
            if f.lower().endswith((".wav", ".mp3", ".flac", ".aiff"))
        ]
        outs = [
            os.path.join(self.dirs["output"], f)
            for f in os.listdir(self.dirs["output"])
            if f.lower().endswith(".wav")
        ]
        if not ins or not outs:
            return
        out_map = {}
        for p in outs:
            key = self._normalize_track_name(os.path.basename(p))
            prev = out_map.get(key)
            if not prev or os.path.getmtime(p) > os.path.getmtime(prev):
                out_map[key] = p
        chosen_in = sorted(ins, key=os.path.getmtime, reverse=True)[0]
        chosen_out = max(outs, key=os.path.getmtime)
        for inp in sorted(ins, key=os.path.getmtime, reverse=True):
            key = self._normalize_track_name(os.path.basename(inp))
            if key in out_map:
                chosen_in = inp
                chosen_out = out_map[key]
                break
        self.compare_pair.emit(chosen_in, chosen_out)

    def start_playback(self, path: str) -> None:
        if not path or not os.path.exists(path):
            return
        self.stop_playback()
        if PYGAME_AVAILABLE:
            try:
                pygame.mixer.music.load(path)
                pygame.mixer.music.play()
                self.current_play_path = path
                self.is_paused_playback = False
                return
            except Exception:
                pass
        if WINSOUND_AVAILABLE and path.lower().endswith(".wav"):
            winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
            self.current_play_path = path
            self.is_paused_playback = False

    def pause_resume_playback(self) -> None:
        if not self.current_play_path or not PYGAME_AVAILABLE:
            return
        try:
            if self.is_paused_playback:
                pygame.mixer.music.unpause()
            else:
                pygame.mixer.music.pause()
            self.is_paused_playback = not self.is_paused_playback
        except Exception:
            pass

    def stop_playback(self) -> None:
        if PYGAME_AVAILABLE:
            try:
                pygame.mixer.music.stop()
            except Exception:
                pass
        if WINSOUND_AVAILABLE:
            try:
                winsound.PlaySound(None, 0)
            except Exception:
                pass
        self.current_play_path = None
        self.is_paused_playback = False

    def refresh_release_summary(self) -> None:
        rows = []
        for name in sorted(os.listdir(self.dirs["output"])):
            if not name.lower().endswith(".wav"):
                continue
            path = os.path.join(self.dirs["output"], name)
            base = os.path.splitext(name)[0]
            track = base[:-7] if base.lower().endswith("_master") else base
            txt = os.path.join(self.dirs["lyrics"], f"{track}_lyrics.txt")
            srt = os.path.join(self.dirs["lyrics"], f"{track}_subtitles.srt")
            has_txt = os.path.exists(txt)
            has_srt = os.path.exists(srt)
            readiness = "Ready"
            if not has_txt and not has_srt:
                readiness = "Missing Asset"
            elif not (has_txt and has_srt):
                readiness = "Review Recommended"
            rows.append(
                {
                    "track": track,
                    "master": "Yes",
                    "lyrics": "Yes" if has_txt else "No",
                    "subtitles": "Yes" if has_srt else "No",
                    "readiness": readiness,
                    "exported": "Yes",
                    "updated": datetime.fromtimestamp(os.path.getmtime(path)).strftime("%Y-%m-%d %H:%M:%S"),
                }
            )
        self.release_rows.emit(rows)

    def clear_session_logs(self) -> None:
        self.session_logs.clear()
        self.recent_activity.clear()
        self._emit_metrics()

    def open_log_file(self) -> None:
        path = os.path.join(self.dirs["logs"], "automaster.log")
        if os.path.exists(path):
            os.startfile(path)

    def open_output_folder(self) -> None:
        os.startfile(self.dirs["output"])

    def open_assets_folder(self) -> None:
        os.startfile(self.dirs["lyrics"])

    def open_input_folder(self) -> None:
        os.startfile(self.dirs["input"])

    def get_all_master_files(self) -> List[str]:
        return [
            os.path.join(self.dirs["output"], f)
            for f in os.listdir(self.dirs["output"])
            if f.lower().endswith(".wav")
        ]

    def shutdown(self) -> None:
        self.stop_queue()
        self.stop_monitoring()
        self.stop_playback()
        try:
            logging.getLogger().removeHandler(self.qt_log_handler)
        except Exception:
            pass

    def _normalize_track_name(self, name: str) -> str:
        base = os.path.splitext(name)[0]
        for suffix in ["__PROCESSED", "__SKIPPED"]:
            if suffix.lower() in base.lower():
                idx = base.lower().find(suffix.lower())
                base = base[:idx]
        for suffix in ["_master", "_mix"]:
            if base.lower().endswith(suffix):
                base = base[: -len(suffix)]
        return base.strip()

    def _is_already_processed(self, track_name: str) -> bool:
        master = os.path.join(self.dirs["output"], f"{track_name}_master.wav")
        if os.path.exists(master):
            return True
        idx = os.path.join(self.dirs["logs"], "processed_tracks.json")
        if not os.path.exists(idx):
            return False
        try:
            with open(idx, "r", encoding="utf-8") as f:
                return track_name in set(json.load(f))
        except Exception:
            return False

    def _wait_for_file_stability(self, path: str, retries: int = 50, interval: float = 0.4) -> bool:
        size = -1
        stable = 0
        for _ in range(retries):
            try:
                cur = os.path.getsize(path)
            except FileNotFoundError:
                return False
            if cur == size and cur > 0:
                stable += 1
            else:
                stable = 0
            if stable >= 2:
                return True
            size = cur
            time.sleep(interval)
        return False

    def _is_path_within(self, root: str, path: str) -> bool:
        try:
            return os.path.commonpath([os.path.abspath(root), os.path.abspath(path)]) == os.path.abspath(root)
        except ValueError:
            return False

    def _fmt_duration(self, sec: float) -> str:
        if sec < 60:
            return f"{sec:.1f}s"
        m = int(sec // 60)
        s = sec - (m * 60)
        return f"{m}m {s:.0f}s"

    def _read_wave(self, path: str, points: int = 512) -> List[float]:
        audio, _sr = sf.read(path, dtype="float32", always_2d=True)
        mono = np.mean(audio, axis=1)
        if len(mono) == 0:
            return []
        if len(mono) < points:
            x = np.linspace(0, len(mono) - 1, points)
            out = np.interp(x, np.arange(len(mono)), mono)
        else:
            chunk = max(1, len(mono) // points)
            out = mono[: chunk * points].reshape(points, chunk).mean(axis=1)
        mx = float(np.max(np.abs(out))) if np.any(out) else 1.0
        out = out / mx if mx > 0 else out
        return out.astype(float).tolist()

    def _spectrum_delta(self, original: str, processed: str, bands: int = 48) -> List[float]:
        oa, sr = sf.read(original, dtype="float32", always_2d=True)
        pa, _ = sf.read(processed, dtype="float32", always_2d=True)
        o = np.mean(oa, axis=1)
        p = np.mean(pa, axis=1)
        n = min(len(o), len(p))
        if n < 2048:
            return [0.0] * bands
        o = o[:n]
        p = p[:n]
        win = np.hanning(n)
        of = np.abs(np.fft.rfft(o * win))
        pf = np.abs(np.fft.rfft(p * win))
        delta = np.log1p(pf) - np.log1p(of)
        freq = np.fft.rfftfreq(n, d=1.0 / sr)
        edges = np.logspace(np.log10(30), np.log10(min(18000, sr / 2 - 10)), bands + 1)
        vals = []
        for i in range(bands):
            mask = (freq >= edges[i]) & (freq < edges[i + 1])
            vals.append(float(np.clip(np.mean(np.abs(delta[mask])) * 0.8, 0.0, 1.0)) if np.any(mask) else 0.0)
        return vals
