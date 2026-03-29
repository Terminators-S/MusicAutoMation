import tkinter as tk
from tkinter import ttk, filedialog, scrolledtext
import tkinter.font as tkfont
import os
import threading
import time
import logging
import sys
import json
import math
import numpy as np
import soundfile as sf
from watchdog.observers import Observer
from watcher import AudioFileHandler
from audio_pipeline import AudioPipeline
from quality_check import analyze_audio_quality
from datetime import datetime
from queue import Queue
import shutil
from collections import deque

try:
    import winsound
    WINSOUND_AVAILABLE = True
except Exception:
    winsound = None
    WINSOUND_AVAILABLE = False

try:
    import pygame
    PYGAME_AVAILABLE = True
except Exception:
    pygame = None
    PYGAME_AVAILABLE = False

class AutoMasterProGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("AutoMaster Pro - Audio Finishing Suite")
        self.root.geometry("1560x920")
        self.root.minsize(1320, 760)
        self.root.configure(bg="#090f1d")

        self.configure_display_quality()

        self.root.grid_rowconfigure(0, weight=1)
        self.root.grid_columnconfigure(0, weight=1)

        # State variables
        self.is_running = False
        self.observer = None
        self.pipeline = None
        self.dirs = self.setup_directories()
        self.settings_path = os.path.join(self.dirs["logs"], "ui_settings.json")

        # Session and state
        self.file_queue = []
        self.queue_selected_item_id = None
        self.processing_lock = threading.Lock()
        self.is_processing = False
        self.queue_paused = False
        self.stop_queue_requested = False
        self.files_processed = 0
        self.processing_durations = []
        self.recent_activity = deque(maxlen=80)
        self.session_logs = deque(maxlen=500)
        self.last_qc_summary_text = "No quality-control batches have been run yet."

        # Configurable profiles/settings
        self.settings = self.load_ui_settings()
        self.processing_profile_var = tk.StringVar(value=self.settings.get("processing_profile", "Streaming Clean"))
        self.master_lufs_var = tk.StringVar(value=str(self.settings.get("master_lufs", -14)))
        self.master_true_peak_var = tk.StringVar(value=str(self.settings.get("master_true_peak", -1)))
        self.demucs_model_var = tk.StringVar(value=self.settings.get("demucs_model", "htdemucs_ft"))
        self.device_pref_var = tk.StringVar(value=self.settings.get("device_pref", "Auto"))
        self.transcribe_enabled_var = tk.BooleanVar(value=bool(self.settings.get("transcription_enabled", True)))
        self.transcribe_model_var = tk.StringVar(value=self.settings.get("transcription_model", "large-v3"))
        self.naming_rule_var = tk.StringVar(value=self.settings.get("naming_rule", "{track}_master.wav"))
        self.qc_phase_floor_var = tk.StringVar(value=str(self.settings.get("qc_phase_floor", 0.0)))
        self.qc_lufs_low_var = tk.StringVar(value=str(self.settings.get("qc_lufs_low", -16.0)))
        self.qc_lufs_high_var = tk.StringVar(value=str(self.settings.get("qc_lufs_high", -8.0)))
        self.tone_macro_var = tk.IntVar(value=int(self.settings.get("tone_macro", 0)))
        self.balance_macro_var = tk.IntVar(value=int(self.settings.get("balance_macro", 0)))
        self.width_macro_var = tk.IntVar(value=int(self.settings.get("width_macro", 0)))
        self.current_section_var = tk.StringVar(value="Dashboard")
        self.monitor_status_var = tk.StringVar(value="Stopped")
        self.device_status_var = tk.StringVar(value="Device: Not initialized")
        self.avg_time_var = tk.StringVar(value="-")
        self.session_summary_var = tk.StringVar(value="0 complete | 0 pending")
        self.latest_qc_var = tk.StringVar(value=self.last_qc_summary_text)

        # Quality check state
        self.qc_selected_files = []
        self.qc_reports_by_file = {}

        # Compare tab state
        self.compare_files = {"original": "", "processed": ""}
        self.compare_reports = {"original": None, "processed": None}
        self.compare_audio_cache = {}
        self.eq_bar_count = 48
        self.is_compare_playing = False
        self.current_playback_path = None
        self.current_playback_role = None
        self.visualizer_job = None
        self.playback_backend_ready = False
        self.playback_backend = "none"
        self.playback_start_time = 0.0

        # Transcription panel state
        self.last_lyrics_txt_path = None
        self.last_lyrics_srt_path = None

        self.setup_styles()

        # Build modern shell UI
        self.build_modern_shell()

        self.setup_gui_logging()
        self.refresh_dashboard_cards()
        self.refresh_exports_view()

        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)

    def configure_display_quality(self):
        """Improve text clarity and scaling across displays."""
        try:
            self.root.tk.call("tk", "scaling", 1.35)
        except Exception:
            pass

        preferred_fonts = ["Segoe UI Variable Display", "Segoe UI", "Arial"]
        selected_font = preferred_fonts[0]
        for candidate in preferred_fonts:
            selected_font = candidate
            break

        for font_name in [
            "TkDefaultFont",
            "TkTextFont",
            "TkMenuFont",
            "TkHeadingFont",
            "TkCaptionFont",
            "TkIconFont",
            "TkTooltipFont",
        ]:
            try:
                named_font = tkfont.nametofont(font_name)
                size = abs(int(named_font.cget("size")))
                named_font.configure(family=selected_font, size=max(size, 11))
            except Exception:
                continue
        
    def setup_directories(self):
        """Ensures all required directories exist."""
        base_dir = os.path.dirname(os.path.abspath(__file__))
        dirs = {
            "input": os.path.join(base_dir, "1_Raw_Input"),
            "stems": os.path.join(base_dir, "2_Processing_Stems"),
            "mixed": os.path.join(base_dir, "3_Mixed_Unmastered"),
            "output": os.path.join(base_dir, "4_DistroKid_Ready"),
            "lyrics": os.path.join(base_dir, "5_Lyrics_Subtitles"),
            "stems_archive": os.path.join(base_dir, "6_Stem_Archive"),
            "logs": os.path.join(base_dir, "Logs"),
            "errors": os.path.join(base_dir, "1_Raw_Input", "_ERROR"),
            "queue_work": os.path.join(base_dir, "Queue_Work")
        }
        
        for key, path in dirs.items():
            if not os.path.exists(path):
                os.makedirs(path)
        
        return dirs
    
    def setup_styles(self):
        """Configure custom ttk styles for modern look."""
        style = ttk.Style()
        style.theme_use('clam')
        
        # Configure colors
        bg_dark = "#0b1020"
        bg_medium = "#111831"
        bg_light = "#1c2541"
        fg_color = "#e6efff"
        accent_color = "#4f8cff"
        success_color = "#3be7c4"
        error_color = "#ff6b8a"
        
        # Frame styles
        style.configure("Dark.TFrame", background=bg_dark)
        style.configure("Medium.TFrame", background=bg_medium)
        style.configure("Light.TFrame", background=bg_light)
        
        # Label styles
        style.configure("Title.TLabel", background=bg_dark, foreground=fg_color, 
                       font=("Segoe UI", 24, "bold"))
        style.configure("Header.TLabel", background=bg_medium, foreground=fg_color, 
                       font=("Segoe UI", 12, "bold"))
        style.configure("Normal.TLabel", background=bg_medium, foreground=fg_color, 
                       font=("Segoe UI", 11))
        style.configure("Path.TLabel", background=bg_light, foreground="#b4b4b4", 
                       font=("Consolas", 10))
        style.configure("Status.TLabel", background=bg_medium, foreground=success_color, 
                       font=("Segoe UI", 11, "bold"))
        
        # Button styles
        style.configure("Accent.TButton", background=accent_color, foreground=fg_color, 
                       font=("Segoe UI", 10, "bold"), borderwidth=0)
        style.map("Accent.TButton", background=[("active", "#2f6ff2")])
        
        style.configure("Success.TButton", background=success_color, foreground=bg_dark, 
                       font=("Segoe UI", 10, "bold"), borderwidth=0)
        style.map("Success.TButton", background=[("active", "#27c6a7")])
        
        style.configure("Error.TButton", background=error_color, foreground=bg_dark, 
                       font=("Segoe UI", 10, "bold"), borderwidth=0)
        style.map("Error.TButton", background=[("active", "#ef4f73")])

        style.configure("TNotebook", background=bg_dark, borderwidth=0)
        style.configure("TNotebook.Tab", background=bg_medium, foreground=fg_color,
                       padding=(16, 8), font=("Segoe UI", 10, "bold"))
        style.map("TNotebook.Tab",
                 background=[("selected", bg_light)],
                 foreground=[("selected", fg_color)])

        style.configure("QCCard.TFrame", background=bg_light)
        style.configure("QCCardTitle.TLabel", background=bg_light, foreground=fg_color,
                   font=("Segoe UI", 10, "bold"))
        style.configure("QCCardValue.TLabel", background=bg_light, foreground="#4ec9b0",
                   font=("Segoe UI", 16, "bold"))
        style.configure("QCSubtle.TLabel", background=bg_medium, foreground="#b4b4b4",
                   font=("Segoe UI", 9))
        style.configure("AutoCard.TFrame", background=bg_light)
        style.configure("AutoCardTitle.TLabel", background=bg_light, foreground="#b4b4b4",
                   font=("Segoe UI", 9, "bold"))
        style.configure("AutoCardValue.TLabel", background=bg_light, foreground=fg_color,
                   font=("Segoe UI", 11, "bold"))
        style.configure("Treeview", rowheight=26)
        style.configure("CompareCard.TFrame", background=bg_light)
        style.configure("CompareLabel.TLabel", background=bg_light, foreground="#9ab0dc", font=("Segoe UI", 9, "bold"))
        style.configure("CompareValue.TLabel", background=bg_light, foreground=fg_color, font=("Segoe UI", 11, "bold"))
        style.configure("Shell.TFrame", background=bg_dark)
        style.configure("Sidebar.TFrame", background="#0f162a")
        style.configure("Topbar.TFrame", background="#0f162a")
        style.configure("Surface.TFrame", background="#121c33")
        style.configure("Details.TFrame", background="#0f162a")
        style.configure("PanelTitle.TLabel", background="#0f162a", foreground=fg_color, font=("Segoe UI", 11, "bold"))
        style.configure("Muted.TLabel", background="#0f162a", foreground="#8ea1c7", font=("Segoe UI", 9))
        style.configure("SidebarTitle.TLabel", background="#0f162a", foreground=fg_color, font=("Segoe UI", 13, "bold"))
        style.configure("Nav.TButton", background="#0f162a", foreground="#b8c8ea", font=("Segoe UI", 10), borderwidth=0, padding=(10, 8))
        style.map("Nav.TButton", background=[("active", "#1a2748")], foreground=[("active", "#e6efff")])
        style.configure("NavActive.TButton", background="#1f2e58", foreground="#6ce4ff", font=("Segoe UI", 10, "bold"), borderwidth=0, padding=(10, 8))
        style.map("NavActive.TButton", background=[("active", "#253a6e")], foreground=[("active", "#bdf5ff")])
        style.configure("MetricCard.TFrame", background="#121c33")
        style.configure("MetricLabel.TLabel", background="#121c33", foreground="#8ea1c7", font=("Segoe UI", 9, "bold"))
        style.configure("MetricValue.TLabel", background="#121c33", foreground="#e6efff", font=("Segoe UI", 16, "bold"))
        style.configure("Danger.TButton", background="#b64c6b", foreground="#f5f8ff", font=("Segoe UI", 10, "bold"), borderwidth=0)
        style.map("Danger.TButton", background=[("active", "#a63d5d")])

    def load_ui_settings(self):
        """Load persisted UI/preset settings."""
        defaults = {
            "processing_profile": "Streaming Clean",
            "master_lufs": -14.0,
            "master_true_peak": -1.0,
            "demucs_model": "htdemucs_ft",
            "device_pref": "Auto",
            "transcription_enabled": True,
            "transcription_model": "large-v3",
            "naming_rule": "{track}_master.wav",
            "qc_phase_floor": 0.0,
            "qc_lufs_low": -16.0,
            "qc_lufs_high": -8.0,
            "tone_macro": 0,
            "balance_macro": 0,
            "width_macro": 0,
        }

        if not os.path.exists(self.settings_path):
            return defaults

        try:
            with open(self.settings_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                defaults.update(data)
        except Exception:
            pass

        return defaults

    def save_ui_settings(self):
        """Persist UI/preset settings to disk."""
        payload = {
            "processing_profile": self.processing_profile_var.get().strip() or "Streaming Clean",
            "master_lufs": float(self.master_lufs_var.get() or -14),
            "master_true_peak": float(self.master_true_peak_var.get() or -1),
            "demucs_model": self.demucs_model_var.get().strip() or "htdemucs_ft",
            "device_pref": self.device_pref_var.get().strip() or "Auto",
            "transcription_enabled": bool(self.transcribe_enabled_var.get()),
            "transcription_model": self.transcribe_model_var.get().strip() or "large-v3",
            "naming_rule": self.naming_rule_var.get().strip() or "{track}_master.wav",
            "qc_phase_floor": float(self.qc_phase_floor_var.get() or 0.0),
            "qc_lufs_low": float(self.qc_lufs_low_var.get() or -16.0),
            "qc_lufs_high": float(self.qc_lufs_high_var.get() or -8.0),
            "tone_macro": int(self.tone_macro_var.get()),
            "balance_macro": int(self.balance_macro_var.get()),
            "width_macro": int(self.width_macro_var.get()),
        }
        with open(self.settings_path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, ensure_ascii=True)
        self.settings = payload

    def get_pipeline_options(self):
        """Build runtime pipeline options from current settings."""
        options = {
            "demucs_model": self.demucs_model_var.get().strip() or "htdemucs_ft",
            "master_lufs": -14.0,
            "master_true_peak": -1.0,
            "transcription_enabled": bool(self.transcribe_enabled_var.get()),
            "transcription_model": self.transcribe_model_var.get().strip() or "large-v3",
            "device_pref": self.device_pref_var.get().strip() or "Auto",
            "tone_macro": int(self.tone_macro_var.get()),
            "balance_macro": int(self.balance_macro_var.get()),
            "width_macro": int(self.width_macro_var.get()),
        }
        try:
            options["master_lufs"] = float(self.master_lufs_var.get())
        except Exception:
            pass
        try:
            options["master_true_peak"] = float(self.master_true_peak_var.get())
        except Exception:
            pass
        return options

    def build_modern_shell(self):
        """Build modern app shell with sidebar, topbar, workspace, and details drawer."""
        shell = ttk.Frame(self.root, style="Shell.TFrame")
        shell.grid(row=0, column=0, sticky=tk.NSEW)
        shell.columnconfigure(1, weight=1)
        shell.rowconfigure(0, weight=1)

        self.sidebar_frame = ttk.Frame(shell, style="Sidebar.TFrame", padding=(10, 12))
        self.sidebar_frame.grid(row=0, column=0, sticky=tk.NS)
        self.sidebar_frame.configure(width=220)
        self.sidebar_frame.grid_propagate(False)

        main_host = ttk.Frame(shell, style="Shell.TFrame")
        main_host.grid(row=0, column=1, sticky=tk.NSEW)
        main_host.columnconfigure(0, weight=1)
        main_host.rowconfigure(1, weight=1)

        self.details_panel = ttk.Frame(shell, style="Details.TFrame", padding=(10, 12))
        self.details_panel.grid(row=0, column=2, sticky=tk.NS)
        self.details_panel.configure(width=330)
        self.details_panel.grid_propagate(False)

        self.topbar_frame = ttk.Frame(main_host, style="Topbar.TFrame", padding=(12, 10))
        self.topbar_frame.grid(row=0, column=0, sticky=tk.EW)
        self.topbar_frame.columnconfigure(0, weight=1)

        self.workspace_host = ttk.Frame(main_host, style="Shell.TFrame", padding=(8, 8, 8, 10))
        self.workspace_host.grid(row=1, column=0, sticky=tk.NSEW)
        self.workspace_host.columnconfigure(0, weight=1)
        self.workspace_host.rowconfigure(0, weight=1)

        self.workspace_pages = {}
        section_keys = ["dashboard", "queue", "compare", "quality", "exports", "logs", "settings"]
        for key in section_keys:
            page = ttk.Frame(self.workspace_host, style="Dark.TFrame")
            page.grid(row=0, column=0, sticky=tk.NSEW)
            self.workspace_pages[key] = page

        self.automation_content = self.create_scrollable_tab_content(self.workspace_pages["queue"])
        self.compare_content = self.create_scrollable_tab_content(self.workspace_pages["compare"])
        self.quality_content = self.create_scrollable_tab_content(self.workspace_pages["quality"])
        self.dashboard_content = self.create_scrollable_tab_content(self.workspace_pages["dashboard"])
        self.exports_content = self.create_scrollable_tab_content(self.workspace_pages["exports"])
        self.logs_content = self.create_scrollable_tab_content(self.workspace_pages["logs"])
        self.settings_content = self.create_scrollable_tab_content(self.workspace_pages["settings"])

        self.build_top_command_bar()
        self.build_sidebar_nav()
        self.build_details_drawer()

        self.build_dashboard_page()
        self.build_directory_panel()
        self.build_queue_panel()
        self.build_status_panel()
        self.build_control_panel()
        self.build_log_panel()
        self.build_footer()
        self.build_compare_tab()
        self.build_quality_check_tab()
        self.build_exports_page()
        self.build_logs_page()
        self.build_settings_page()

        self.show_workspace("dashboard")

    def build_top_command_bar(self):
        """Build top status and command bar."""
        left = ttk.Frame(self.topbar_frame, style="Topbar.TFrame")
        left.grid(row=0, column=0, sticky=tk.W)

        ttk.Label(left, textvariable=self.current_section_var, style="PanelTitle.TLabel").pack(anchor=tk.W)
        ttk.Label(left, textvariable=self.session_summary_var, style="Muted.TLabel").pack(anchor=tk.W)

        right = ttk.Frame(self.topbar_frame, style="Topbar.TFrame")
        right.grid(row=0, column=1, sticky=tk.E)

        ttk.Label(right, textvariable=self.monitor_status_var, style="Muted.TLabel").pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(right, text="Start Monitor", style="Success.TButton", width=13, command=self.start_monitoring).pack(side=tk.LEFT, padx=3)
        ttk.Button(right, text="Stop Monitor", style="Danger.TButton", width=12, command=self.stop_monitoring).pack(side=tk.LEFT, padx=3)
        ttk.Button(right, text="Add Files", style="Accent.TButton", width=10, command=self.add_multiple_files).pack(side=tk.LEFT, padx=3)
        ttk.Button(right, text="Process Queue", style="Accent.TButton", width=12, command=self.process_queue).pack(side=tk.LEFT, padx=3)

    def build_sidebar_nav(self):
        """Build left navigation with page switching."""
        ttk.Label(self.sidebar_frame, text="AUTOMASTER PRO", style="SidebarTitle.TLabel").pack(anchor=tk.W, pady=(2, 2))
        ttk.Label(self.sidebar_frame, text="Audio Finishing Suite", style="Muted.TLabel").pack(anchor=tk.W, pady=(0, 10))

        nav_items = [
            ("dashboard", "Dashboard"),
            ("queue", "Processing Queue"),
            ("compare", "Compare & Analysis"),
            ("quality", "Quality Control"),
            ("exports", "Release Readiness"),
            ("logs", "Session Activity"),
            ("settings", "Settings & Presets"),
        ]
        self.nav_buttons = {}
        for key, title in nav_items:
            btn = ttk.Button(
                self.sidebar_frame,
                text=title,
                style="Nav.TButton",
                command=lambda k=key: self.show_workspace(k),
                width=22
            )
            btn.pack(fill=tk.X, pady=2)
            self.nav_buttons[key] = btn

        ttk.Separator(self.sidebar_frame, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=(10, 10))
        ttk.Label(self.sidebar_frame, text="Signal Chain", style="Muted.TLabel").pack(anchor=tk.W)
        ttk.Label(
            self.sidebar_frame,
            text="Input -> Stems -> Mix -> Master -> QC -> Export",
            style="Muted.TLabel",
            wraplength=180,
            justify=tk.LEFT
        ).pack(anchor=tk.W, pady=(4, 0))

    def show_workspace(self, key):
        """Switch the main workspace page."""
        if key not in self.workspace_pages:
            return
        self.workspace_pages[key].tkraise()
        labels = {
            "dashboard": "Dashboard",
            "queue": "Processing Queue",
            "compare": "Compare & Analysis",
            "quality": "Quality Control",
            "exports": "Release Readiness",
            "logs": "Session Activity",
            "settings": "Settings & Presets",
        }
        self.current_section_var.set(labels.get(key, "Workspace"))
        for page_key, button in self.nav_buttons.items():
            button.configure(style="NavActive.TButton" if page_key == key else "Nav.TButton")

    def build_details_drawer(self):
        """Build right-side details drawer for selected queue item."""
        ttk.Label(self.details_panel, text="Track Details", style="PanelTitle.TLabel").pack(anchor=tk.W)
        ttk.Label(self.details_panel, text="Selection-aware stage status and recovery actions", style="Muted.TLabel", wraplength=290, justify=tk.LEFT).pack(anchor=tk.W, pady=(0, 8))

        self.detail_track_var = tk.StringVar(value="-")
        self.detail_status_var = tk.StringVar(value="-")
        self.detail_stage_var = tk.StringVar(value="-")
        self.detail_preset_var = tk.StringVar(value="-")
        self.detail_result_var = tk.StringVar(value="-")
        self.detail_path_var = tk.StringVar(value="-")

        fields = [
            ("Track", self.detail_track_var),
            ("Stage Status", self.detail_status_var),
            ("Current Stage", self.detail_stage_var),
            ("Processing Profile", self.detail_preset_var),
            ("Result", self.detail_result_var),
        ]
        for title, var in fields:
            card = ttk.Frame(self.details_panel, style="Surface.TFrame", padding=8)
            card.pack(fill=tk.X, pady=3)
            ttk.Label(card, text=title.upper(), style="AutoCardTitle.TLabel").pack(anchor=tk.W)
            ttk.Label(card, textvariable=var, style="Normal.TLabel", wraplength=280, justify=tk.LEFT).pack(anchor=tk.W, pady=(4, 0))

        path_card = ttk.Frame(self.details_panel, style="Surface.TFrame", padding=8)
        path_card.pack(fill=tk.X, pady=3)
        ttk.Label(path_card, text="SOURCE PATH", style="AutoCardTitle.TLabel").pack(anchor=tk.W)
        ttk.Label(path_card, textvariable=self.detail_path_var, style="Path.TLabel", wraplength=280, justify=tk.LEFT).pack(anchor=tk.W, pady=(4, 0))

        ttk.Label(self.details_panel, text="Stage Timeline", style="PanelTitle.TLabel").pack(anchor=tk.W, pady=(10, 4))
        self.timeline_text = scrolledtext.ScrolledText(
            self.details_panel,
            wrap=tk.WORD,
            height=14,
            font=("Consolas", 9),
            bg="#0c1326",
            fg="#d6e2ff",
            relief=tk.FLAT,
            padx=8,
            pady=8
        )
        self.timeline_text.pack(fill=tk.BOTH, expand=True)

        actions = ttk.Frame(self.details_panel, style="Details.TFrame")
        actions.pack(fill=tk.X, pady=(8, 0))
        ttk.Button(actions, text="Retry Selected", style="Accent.TButton", command=self.retry_selected_queue_item).pack(fill=tk.X, pady=2)
        ttk.Button(actions, text="Recover Failed Batch", style="Accent.TButton", command=self.recover_failed_queue_items).pack(fill=tk.X, pady=2)
        ttk.Button(actions, text="Open Source", style="Accent.TButton", command=self.open_selected_source_path).pack(fill=tk.X, pady=2)
        ttk.Button(actions, text="Open Output Folder", style="Accent.TButton", command=lambda: os.startfile(self.dirs["output"])).pack(fill=tk.X, pady=2)

    def build_dashboard_page(self):
        """Build dashboard workspace with system and session overview."""
        header = ttk.Frame(self.dashboard_content, style="Medium.TFrame", padding=12)
        header.pack(fill=tk.X, padx=6, pady=6)
        ttk.Label(header, text="Dashboard", style="Header.TLabel").pack(anchor=tk.W)
        ttk.Label(header, text="Session-level monitoring, performance, and release readiness at a glance.", style="QCSubtle.TLabel").pack(anchor=tk.W, pady=(2, 0))

        cards = ttk.Frame(self.dashboard_content, style="Medium.TFrame")
        cards.pack(fill=tk.X, padx=6, pady=2)
        cards.columnconfigure(0, weight=1)
        cards.columnconfigure(1, weight=1)
        cards.columnconfigure(2, weight=1)
        cards.columnconfigure(3, weight=1)

        self.dashboard_monitor_value = tk.StringVar(value="Stopped")
        self.dashboard_device_value = tk.StringVar(value="Not initialized")
        self.dashboard_files_value = tk.StringVar(value="0")
        self.dashboard_avg_value = tk.StringVar(value="-")

        metric_data = [
            ("Monitor", self.dashboard_monitor_value),
            ("Device", self.dashboard_device_value),
            ("Files Processed", self.dashboard_files_value),
            ("Avg Processing Time", self.dashboard_avg_value),
        ]
        for col, (title, var) in enumerate(metric_data):
            card = ttk.Frame(cards, style="MetricCard.TFrame", padding=10)
            card.grid(row=0, column=col, sticky=tk.NSEW, padx=3, pady=3)
            ttk.Label(card, text=title.upper(), style="MetricLabel.TLabel").pack(anchor=tk.W)
            ttk.Label(card, textvariable=var, style="MetricValue.TLabel").pack(anchor=tk.W, pady=(6, 0))

        paths = ttk.Frame(self.dashboard_content, style="Medium.TFrame", padding=10)
        paths.pack(fill=tk.X, padx=6, pady=6)
        ttk.Label(paths, text="Session Paths", style="Header.TLabel").pack(anchor=tk.W)

        row1 = ttk.Frame(paths, style="Medium.TFrame")
        row1.pack(fill=tk.X, pady=(6, 2))
        ttk.Label(row1, text="Monitored Input", style="AutoCardTitle.TLabel").pack(side=tk.LEFT)
        ttk.Label(row1, text=self.dirs["input"], style="Path.TLabel").pack(side=tk.LEFT, padx=8, fill=tk.X, expand=True)
        ttk.Button(row1, text="Open", style="Accent.TButton", width=8, command=lambda: os.startfile(self.dirs["input"])).pack(side=tk.RIGHT)

        row2 = ttk.Frame(paths, style="Medium.TFrame")
        row2.pack(fill=tk.X, pady=(2, 0))
        ttk.Label(row2, text="Output Folder", style="AutoCardTitle.TLabel").pack(side=tk.LEFT)
        ttk.Label(row2, text=self.dirs["output"], style="Path.TLabel").pack(side=tk.LEFT, padx=8, fill=tk.X, expand=True)
        ttk.Button(row2, text="Open", style="Accent.TButton", width=8, command=lambda: os.startfile(self.dirs["output"])).pack(side=tk.RIGHT)

        lower = ttk.Frame(self.dashboard_content, style="Medium.TFrame")
        lower.pack(fill=tk.BOTH, expand=True, padx=6, pady=(2, 6))
        lower.columnconfigure(0, weight=1)
        lower.columnconfigure(1, weight=1)

        activity_card = ttk.Frame(lower, style="Medium.TFrame", padding=10)
        activity_card.grid(row=0, column=0, sticky=tk.NSEW, padx=(0, 4))
        ttk.Label(activity_card, text="Recent Activity", style="Header.TLabel").pack(anchor=tk.W)
        self.dashboard_activity_list = tk.Listbox(
            activity_card,
            height=12,
            bg="#0c1326",
            fg="#d6e2ff",
            relief=tk.FLAT,
            activestyle="none"
        )
        self.dashboard_activity_list.pack(fill=tk.BOTH, expand=True, pady=(6, 0))

        qc_card = ttk.Frame(lower, style="Medium.TFrame", padding=10)
        qc_card.grid(row=0, column=1, sticky=tk.NSEW, padx=(4, 0))
        ttk.Label(qc_card, text="Latest QC Results", style="Header.TLabel").pack(anchor=tk.W)
        ttk.Label(qc_card, textvariable=self.latest_qc_var, style="Normal.TLabel", wraplength=440, justify=tk.LEFT).pack(anchor=tk.W, pady=(8, 6))
        ttk.Button(qc_card, text="Open Quality Control", style="Accent.TButton", command=lambda: self.show_workspace("quality")).pack(anchor=tk.W, pady=2)
        ttk.Button(qc_card, text="Open Release Readiness", style="Accent.TButton", command=lambda: self.show_workspace("exports")).pack(anchor=tk.W, pady=2)

    def build_exports_page(self):
        """Build release-readiness exports view."""
        frame = ttk.Frame(self.exports_content, style="Medium.TFrame", padding=12)
        frame.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)

        top = ttk.Frame(frame, style="Medium.TFrame")
        top.pack(fill=tk.X)
        ttk.Label(top, text="Release Readiness", style="Header.TLabel").pack(side=tk.LEFT)
        ttk.Label(top, text="Final masters and delivery assets audit", style="QCSubtle.TLabel").pack(side=tk.LEFT, padx=8)
        ttk.Button(top, text="Refresh", style="Accent.TButton", width=10, command=self.refresh_exports_view).pack(side=tk.RIGHT, padx=2)
        ttk.Button(top, text="Open Output", style="Accent.TButton", width=12, command=lambda: os.startfile(self.dirs["output"])).pack(side=tk.RIGHT, padx=2)

        summary = ttk.Frame(frame, style="Medium.TFrame")
        summary.pack(fill=tk.X, pady=(8, 6))
        self.exports_ready_var = tk.StringVar(value="0")
        self.exports_review_var = tk.StringVar(value="0")
        self.exports_total_var = tk.StringVar(value="0")
        for idx, (title, var) in enumerate([
            ("Files", self.exports_total_var),
            ("Ready", self.exports_ready_var),
            ("Needs Review", self.exports_review_var),
        ]):
            card = ttk.Frame(summary, style="QCCard.TFrame", padding=8)
            card.grid(row=0, column=idx, sticky=tk.NSEW, padx=3)
            summary.columnconfigure(idx, weight=1)
            ttk.Label(card, text=title, style="QCCardTitle.TLabel").pack(anchor=tk.W)
            ttk.Label(card, textvariable=var, style="QCCardValue.TLabel").pack(anchor=tk.W, pady=(4, 0))

        table_wrap = ttk.Frame(frame, style="Medium.TFrame")
        table_wrap.pack(fill=tk.BOTH, expand=True, pady=(4, 0))

        self.exports_tree = ttk.Treeview(
            table_wrap,
            columns=("track", "master", "lyrics", "subtitle", "status", "updated"),
            show="headings",
            height=14
        )
        for col, title, width in [
            ("track", "Track", 260),
            ("master", "Master", 100),
            ("lyrics", "Lyrics TXT", 100),
            ("subtitle", "Subtitles SRT", 100),
            ("status", "Readiness", 120),
            ("updated", "Updated", 180),
        ]:
            self.exports_tree.heading(col, text=title)
            self.exports_tree.column(col, width=width, anchor=tk.W if col in ("track", "updated") else tk.CENTER)

        self.exports_tree.tag_configure("READY", foreground="#89d185")
        self.exports_tree.tag_configure("REVIEW", foreground="#dcdcaa")

        exp_scroll = ttk.Scrollbar(table_wrap, orient=tk.VERTICAL, command=self.exports_tree.yview)
        self.exports_tree.configure(yscrollcommand=exp_scroll.set)
        self.exports_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        exp_scroll.pack(side=tk.RIGHT, fill=tk.Y)

    def build_logs_page(self):
        """Build dedicated session activity page."""
        logs_frame = ttk.Frame(self.logs_content, style="Medium.TFrame", padding=12)
        logs_frame.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)

        top = ttk.Frame(logs_frame, style="Medium.TFrame")
        top.pack(fill=tk.X)
        ttk.Label(top, text="Session Activity", style="Header.TLabel").pack(side=tk.LEFT)
        ttk.Label(top, text="Operational logs and processing timeline", style="QCSubtle.TLabel").pack(side=tk.LEFT, padx=8)
        ttk.Button(top, text="Open Log File", style="Accent.TButton", width=12, command=lambda: os.startfile(os.path.join(self.dirs["logs"], "automaster.log"))).pack(side=tk.RIGHT, padx=2)
        ttk.Button(top, text="Clear View", style="Accent.TButton", width=10, command=self.clear_logs_page_view).pack(side=tk.RIGHT, padx=2)

        self.session_log_text = scrolledtext.ScrolledText(
            logs_frame,
            wrap=tk.WORD,
            font=("Consolas", 9),
            bg="#0c1326",
            fg="#d6e2ff",
            relief=tk.FLAT,
            padx=8,
            pady=8
        )
        self.session_log_text.pack(fill=tk.BOTH, expand=True, pady=(8, 0))

    def build_settings_page(self):
        """Build settings and processing presets page."""
        frame = ttk.Frame(self.settings_content, style="Medium.TFrame", padding=12)
        frame.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)

        ttk.Label(frame, text="Settings & Presets", style="Header.TLabel").pack(anchor=tk.W)
        ttk.Label(frame, text="Processing profiles, mastering targets, QC thresholds, and export rules.", style="QCSubtle.TLabel").pack(anchor=tk.W, pady=(2, 8))

        grid = ttk.Frame(frame, style="Medium.TFrame")
        grid.pack(fill=tk.BOTH, expand=True)
        for col in range(2):
            grid.columnconfigure(col, weight=1)

        left = ttk.Frame(grid, style="Medium.TFrame")
        left.grid(row=0, column=0, sticky=tk.NSEW, padx=(0, 4))
        right = ttk.Frame(grid, style="Medium.TFrame")
        right.grid(row=0, column=1, sticky=tk.NSEW, padx=(4, 0))

        self.build_settings_card(left, "Processing Profile", [
            ("Profile", "combo", self.processing_profile_var, ["Streaming Clean", "Punchy Pop", "Broadcast Tight", "Acoustic Natural"]),
            ("Demucs Model", "combo", self.demucs_model_var, ["htdemucs_ft", "htdemucs", "mdx_extra"]),
            ("Device", "combo", self.device_pref_var, ["Auto", "CUDA", "CPU"]),
        ])

        self.build_settings_card(left, "Mastering Target", [
            ("Target LUFS", "entry", self.master_lufs_var, None),
            ("True Peak (dBTP)", "entry", self.master_true_peak_var, None),
            ("Naming Rule", "entry", self.naming_rule_var, None),
        ])

        self.build_settings_card(right, "Transcription", [
            ("Enable subtitles/lyrics", "check", self.transcribe_enabled_var, None),
            ("Model", "combo", self.transcribe_model_var, ["tiny", "base", "small", "medium", "large", "large-v3"]),
        ])

        self.build_settings_card(right, "Quality Thresholds", [
            ("Phase Floor", "entry", self.qc_phase_floor_var, None),
            ("LUFS Low", "entry", self.qc_lufs_low_var, None),
            ("LUFS High", "entry", self.qc_lufs_high_var, None),
        ])

        actions = ttk.Frame(frame, style="Medium.TFrame")
        actions.pack(fill=tk.X, pady=(8, 0))
        ttk.Button(actions, text="Save Preset", style="Success.TButton", width=14, command=self.apply_and_save_settings).pack(side=tk.LEFT, padx=2)
        ttk.Button(actions, text="Reload Saved", style="Accent.TButton", width=14, command=self.reload_saved_settings).pack(side=tk.LEFT, padx=2)
        ttk.Button(actions, text="Open Logs", style="Accent.TButton", width=12, command=lambda: os.startfile(self.dirs["logs"])).pack(side=tk.LEFT, padx=2)

    def build_settings_card(self, parent, title, rows):
        """Render one grouped settings card."""
        card = ttk.Frame(parent, style="QCCard.TFrame", padding=10)
        card.pack(fill=tk.X, pady=4)
        ttk.Label(card, text=title, style="QCCardTitle.TLabel").pack(anchor=tk.W, pady=(0, 6))

        for label, control_type, variable, values in rows:
            row = ttk.Frame(card, style="QCCard.TFrame")
            row.pack(fill=tk.X, pady=2)
            ttk.Label(row, text=label, style="QCSubtle.TLabel").pack(side=tk.LEFT)
            if control_type == "combo":
                widget = ttk.Combobox(row, textvariable=variable, values=values or [], state="readonly")
            elif control_type == "check":
                widget = ttk.Checkbutton(row, variable=variable, text="")
            else:
                widget = ttk.Entry(row, textvariable=variable)
            widget.pack(side=tk.RIGHT, fill=tk.X, expand=True)

    def apply_and_save_settings(self):
        """Apply and persist settings from settings page."""
        try:
            self.save_ui_settings()
            self.latest_qc_var.set(self.last_qc_summary_text)
            logging.info("Settings saved and applied.")
        except Exception as exc:
            logging.error(f"Settings save failed: {exc}")

    def reload_saved_settings(self):
        """Reload saved settings values into active controls."""
        try:
            data = self.load_ui_settings()
            self.processing_profile_var.set(data.get("processing_profile", "Streaming Clean"))
            self.master_lufs_var.set(str(data.get("master_lufs", -14)))
            self.master_true_peak_var.set(str(data.get("master_true_peak", -1)))
            self.demucs_model_var.set(data.get("demucs_model", "htdemucs_ft"))
            self.device_pref_var.set(data.get("device_pref", "Auto"))
            self.transcribe_enabled_var.set(bool(data.get("transcription_enabled", True)))
            self.transcribe_model_var.set(data.get("transcription_model", "large-v3"))
            self.naming_rule_var.set(data.get("naming_rule", "{track}_master.wav"))
            self.qc_phase_floor_var.set(str(data.get("qc_phase_floor", 0.0)))
            self.qc_lufs_low_var.set(str(data.get("qc_lufs_low", -16.0)))
            self.qc_lufs_high_var.set(str(data.get("qc_lufs_high", -8.0)))
            self.tone_macro_var.set(int(data.get("tone_macro", 0)))
            self.balance_macro_var.set(int(data.get("balance_macro", 0)))
            self.width_macro_var.set(int(data.get("width_macro", 0)))
            logging.info("Saved settings reloaded.")
        except Exception as exc:
            logging.error(f"Settings reload failed: {exc}")

    def clear_logs_page_view(self):
        """Clear dedicated logs page text view."""
        if hasattr(self, "session_log_text"):
            self.session_log_text.delete(1.0, tk.END)
            self.session_logs.clear()

    def refresh_exports_view(self):
        """Refresh exports/release-readiness table."""
        if not hasattr(self, "exports_tree"):
            return

        self.exports_tree.delete(*self.exports_tree.get_children())
        output_files = [name for name in os.listdir(self.dirs["output"]) if name.lower().endswith(".wav")]
        output_files.sort(key=lambda n: os.path.getmtime(os.path.join(self.dirs["output"], n)), reverse=True)

        ready = 0
        review = 0
        for name in output_files:
            master_path = os.path.join(self.dirs["output"], name)
            base = os.path.splitext(name)[0]
            track = base[:-7] if base.lower().endswith("_master") else base
            txt_path = os.path.join(self.dirs["lyrics"], f"{track}_lyrics.txt")
            srt_path = os.path.join(self.dirs["lyrics"], f"{track}_subtitles.srt")

            has_lyrics = os.path.exists(txt_path)
            has_srt = os.path.exists(srt_path)
            status = "READY" if has_lyrics and has_srt else "REVIEW"
            if status == "READY":
                ready += 1
            else:
                review += 1

            updated = datetime.fromtimestamp(os.path.getmtime(master_path)).strftime("%Y-%m-%d %H:%M:%S")
            self.exports_tree.insert(
                "",
                tk.END,
                values=(track, "Yes", "Yes" if has_lyrics else "No", "Yes" if has_srt else "No", status, updated),
                tags=(status,)
            )

        self.exports_total_var.set(str(len(output_files)))
        self.exports_ready_var.set(str(ready))
        self.exports_review_var.set(str(review))

    def refresh_dashboard_cards(self):
        """Update dashboard-level summary metrics."""
        def render():
            pending = sum(1 for item in self.file_queue if item.get("status") == "pending")
            self.session_summary_var.set(f"{self.files_processed} complete | {pending} pending")
            self.monitor_status_var.set("Monitoring: Running" if self.is_running else "Monitoring: Stopped")
            self.dashboard_monitor_value.set("Running" if self.is_running else "Stopped")
            if self.pipeline and hasattr(self.pipeline, "device"):
                self.dashboard_device_value.set(self.pipeline.device.upper())
                self.device_status_var.set(f"Device: {self.pipeline.device.upper()}")
            else:
                self.dashboard_device_value.set("Not initialized")
                self.device_status_var.set("Device: Not initialized")

            self.dashboard_files_value.set(str(self.files_processed))
            if self.processing_durations:
                avg = sum(self.processing_durations) / max(len(self.processing_durations), 1)
                text = self.format_duration(avg)
                self.dashboard_avg_value.set(text)
                self.avg_time_var.set(text)
            else:
                self.dashboard_avg_value.set("-")
                self.avg_time_var.set("-")

            if hasattr(self, "dashboard_activity_list"):
                self.dashboard_activity_list.delete(0, tk.END)
                for entry in list(self.recent_activity)[-20:]:
                    self.dashboard_activity_list.insert(tk.END, entry)

        self.root.after(0, render)

    def build_tabs(self):
        """Build primary app tabs."""
        notebook_wrap = ttk.Frame(self.root, style="Dark.TFrame", padding=(8, 0, 8, 8))
        notebook_wrap.pack(fill=tk.BOTH, expand=True)

        self.notebook = ttk.Notebook(notebook_wrap)
        self.notebook.pack(fill=tk.BOTH, expand=True)

        self.automation_tab = ttk.Frame(self.notebook, style="Dark.TFrame")
        self.compare_tab = ttk.Frame(self.notebook, style="Dark.TFrame")
        self.quality_tab = ttk.Frame(self.notebook, style="Dark.TFrame")

        self.notebook.add(self.automation_tab, text="Automation")
        self.notebook.add(self.compare_tab, text="Compare & Visualizer")
        self.notebook.add(self.quality_tab, text="Quality Check")

        self.automation_content = self.create_scrollable_tab_content(self.automation_tab)
        self.compare_content = self.create_scrollable_tab_content(self.compare_tab)
        self.quality_content = self.create_scrollable_tab_content(self.quality_tab)

    def create_scrollable_tab_content(self, parent_tab):
        """Create vertically scrollable content area for a tab."""
        outer = ttk.Frame(parent_tab, style="Dark.TFrame")
        outer.pack(fill=tk.BOTH, expand=True)

        canvas = tk.Canvas(outer, bg="#0b1020", highlightthickness=0)
        scrollbar = ttk.Scrollbar(outer, orient=tk.VERTICAL, command=canvas.yview)
        scrollable = ttk.Frame(canvas, style="Dark.TFrame")

        window_id = canvas.create_window((0, 0), window=scrollable, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        def on_frame_configure(_event):
            canvas.configure(scrollregion=canvas.bbox("all"))

        def on_canvas_configure(event):
            canvas.itemconfig(window_id, width=event.width)

        scrollable.bind("<Configure>", on_frame_configure)
        canvas.bind("<Configure>", on_canvas_configure)

        def _on_mousewheel(event):
            canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

        def _bind_mousewheel(_event):
            canvas.bind_all("<MouseWheel>", _on_mousewheel)

        def _unbind_mousewheel(_event):
            canvas.unbind_all("<MouseWheel>")

        canvas.bind("<Enter>", _bind_mousewheel)
        canvas.bind("<Leave>", _unbind_mousewheel)

        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        return scrollable
        
    def build_header(self):
        """Build the header section."""
        header_frame = ttk.Frame(self.root, style="Dark.TFrame", padding=10)
        header_frame.pack(fill=tk.X)
        
        title_label = ttk.Label(header_frame, text="🎵 AutoMaster Pro", 
                               style="Title.TLabel")
        title_label.pack(side=tk.LEFT)
        
        subtitle_label = ttk.Label(header_frame, 
                                   text="Music Automation",
                                   style="Normal.TLabel")
        subtitle_label.pack(side=tk.LEFT, padx=(10, 0))
        
    def build_directory_panel(self):
        """Build the directory information panel."""
        dir_frame = ttk.Frame(self.automation_content, style="Medium.TFrame", padding=10)
        dir_frame.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Label(dir_frame, text="📁 Directories", style="Header.TLabel").pack(anchor=tk.W)
        
        # Directory grid - compact version
        grid_frame = ttk.Frame(dir_frame, style="Medium.TFrame")
        grid_frame.pack(fill=tk.X, pady=(5, 0))
        
        directories = [
            ("Input:", self.dirs["input"]),
            ("Output:", self.dirs["output"])
        ]
        
        for i, (label, path) in enumerate(directories):
            card = ttk.Frame(grid_frame, style="AutoCard.TFrame", padding=8)
            card.grid(row=i, column=0, sticky=tk.EW, pady=3)
            grid_frame.columnconfigure(0, weight=1)

            ttk.Label(card, text=label.replace(":", "").upper(), style="AutoCardTitle.TLabel").pack(anchor=tk.W)

            path_row = ttk.Frame(card, style="AutoCard.TFrame")
            path_row.pack(fill=tk.X, pady=(4, 0))

            path_text = ttk.Label(path_row, text=path, style="Path.TLabel")
            path_text.pack(side=tk.LEFT, fill=tk.X, expand=True)

            open_btn = ttk.Button(path_row, text="Open", 
                                 command=lambda p=path: os.startfile(p),
                                 style="Accent.TButton", width=8)
            open_btn.pack(side=tk.RIGHT, padx=(8, 0))
            
    def build_queue_panel(self):
        """Build the processing queue panel."""
        queue_frame = ttk.Frame(self.automation_content, style="Medium.TFrame", padding=10)
        queue_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # Header with controls
        header_frame = ttk.Frame(queue_frame, style="Medium.TFrame")
        header_frame.pack(fill=tk.X)
        
        ttk.Label(header_frame, text="Processing Queue", style="Header.TLabel").pack(side=tk.LEFT)
        
        # Queue count label
        self.queue_count_label = ttk.Label(header_frame, text="(0 pending)", 
                                          style="Normal.TLabel", foreground="#858585")
        self.queue_count_label.pack(side=tk.LEFT, padx=(5, 0))
        
        # Queue control buttons
        btn_frame = ttk.Frame(header_frame, style="Medium.TFrame")
        btn_frame.pack(side=tk.RIGHT)
        
        ttk.Button(btn_frame, text="Add Files", 
                  command=self.add_multiple_files,
                  style="Accent.TButton", width=11).pack(side=tk.LEFT, padx=1)
        
        ttk.Button(btn_frame, text="Recover Failed", 
                  command=self.recover_failed_queue_items,
                  style="Accent.TButton", width=13).pack(side=tk.LEFT, padx=1)

        ttk.Button(btn_frame, text="Clear Queue", 
                  command=self.clear_queue,
                  style="Accent.TButton", width=11).pack(side=tk.LEFT, padx=1)
        
        # Treeview for queue display
        tree_frame = ttk.Frame(queue_frame, style="Medium.TFrame")
        tree_frame.pack(fill=tk.BOTH, expand=True, pady=(5, 0))
        
        # Scrollbar
        scrollbar = ttk.Scrollbar(tree_frame)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        # Treeview
        self.queue_tree = ttk.Treeview(
            tree_frame,
            columns=("track", "status", "stage", "progress", "preset", "duration", "result"),
            show="headings",
            yscrollcommand=scrollbar.set,
            height=8
        )
        
        self.queue_tree.heading("track", text="Track")
        self.queue_tree.heading("status", text="Status")
        self.queue_tree.heading("stage", text="Stage")
        self.queue_tree.heading("progress", text="Progress")
        self.queue_tree.heading("preset", text="Preset")
        self.queue_tree.heading("duration", text="Duration")
        self.queue_tree.heading("result", text="Result")
        
        self.queue_tree.column("track", width=280, anchor=tk.W)
        self.queue_tree.column("status", width=100, anchor=tk.CENTER)
        self.queue_tree.column("stage", width=140, anchor=tk.W)
        self.queue_tree.column("progress", width=180, anchor=tk.W)
        self.queue_tree.column("preset", width=140, anchor=tk.W)
        self.queue_tree.column("duration", width=90, anchor=tk.CENTER)
        self.queue_tree.column("result", width=120, anchor=tk.W)
        
        # Configure tags for colors
        self.queue_tree.tag_configure("pending", foreground="#858585")
        self.queue_tree.tag_configure("processing", foreground="#4ec9b0")
        self.queue_tree.tag_configure("completed", foreground="#89d185")
        self.queue_tree.tag_configure("failed", foreground="#f48771")
        self.queue_tree.tag_configure("skipped", foreground="#dcdcaa")
        
        self.queue_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.config(command=self.queue_tree.yview)
        self.queue_tree.bind("<<TreeviewSelect>>", self.on_queue_row_select)
        
        # Configure treeview colors
        style = ttk.Style()
        style.configure("Treeview",
                       background="#1e1e1e",
                       foreground="#d4d4d4",
                       fieldbackground="#1e1e1e",
                       borderwidth=0)
        style.configure("Treeview.Heading",
                       background="#2d2d2d",
                       foreground="#ffffff",
                       borderwidth=0)
        style.map("Treeview",
                 background=[("selected", "#007acc")],
                 foreground=[("selected", "#ffffff")])
            
    def build_status_panel(self):
        """Build the status monitoring panel."""
        status_frame = ttk.Frame(self.automation_content, style="Medium.TFrame", padding=10)
        status_frame.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Label(status_frame, text="📊 Status", style="Header.TLabel").pack(anchor=tk.W)
        ttk.Label(
            status_frame,
            text="Live processing health and timing overview",
            style="QCSubtle.TLabel"
        ).pack(anchor=tk.W, pady=(2, 6))

        status_grid = ttk.Frame(status_frame, style="Medium.TFrame")
        status_grid.pack(fill=tk.X)

        status_grid.columnconfigure(0, weight=1)
        status_grid.columnconfigure(1, weight=2)
        status_grid.columnconfigure(2, weight=1)
        status_grid.columnconfigure(3, weight=1)
        status_grid.columnconfigure(4, weight=1)

        monitor_card = ttk.Frame(status_grid, style="AutoCard.TFrame", padding=8)
        monitor_card.grid(row=0, column=0, sticky=tk.EW, padx=3)
        ttk.Label(monitor_card, text="MONITOR", style="AutoCardTitle.TLabel").pack(anchor=tk.W)
        self.status_label = ttk.Label(monitor_card, text="● Stopped", style="AutoCardValue.TLabel", foreground="#f48771")
        self.status_label.pack(anchor=tk.W, pady=(4, 0))

        activity_card = ttk.Frame(status_grid, style="AutoCard.TFrame", padding=8)
        activity_card.grid(row=0, column=1, sticky=tk.EW, padx=3)
        ttk.Label(activity_card, text="ACTIVITY", style="AutoCardTitle.TLabel").pack(anchor=tk.W)
        self.activity_label = ttk.Label(activity_card, text="Idle", style="AutoCardValue.TLabel")
        self.activity_label.pack(anchor=tk.W, pady=(4, 0))

        done_card = ttk.Frame(status_grid, style="AutoCard.TFrame", padding=8)
        done_card.grid(row=0, column=2, sticky=tk.EW, padx=3)
        ttk.Label(done_card, text="DONE", style="AutoCardTitle.TLabel").pack(anchor=tk.W)
        self.files_label = ttk.Label(done_card, text="0", style="AutoCardValue.TLabel")
        self.files_label.pack(anchor=tk.W, pady=(4, 0))

        step_card = ttk.Frame(status_grid, style="AutoCard.TFrame", padding=8)
        step_card.grid(row=0, column=3, sticky=tk.EW, padx=3)
        ttk.Label(step_card, text="LAST STEP", style="AutoCardTitle.TLabel").pack(anchor=tk.W)
        self.step_time_label = ttk.Label(step_card, text="-", style="AutoCardValue.TLabel")
        self.step_time_label.pack(anchor=tk.W, pady=(4, 0))

        total_card = ttk.Frame(status_grid, style="AutoCard.TFrame", padding=8)
        total_card.grid(row=0, column=4, sticky=tk.EW, padx=3)
        ttk.Label(total_card, text="TOTAL", style="AutoCardTitle.TLabel").pack(anchor=tk.W)
        self.total_time_label = ttk.Label(total_card, text="-", style="AutoCardValue.TLabel")
        self.total_time_label.pack(anchor=tk.W, pady=(4, 0))

        transcription_frame = ttk.Frame(status_frame, style="AutoCard.TFrame", padding=10)
        transcription_frame.pack(fill=tk.X, pady=(8, 0))

        header_row = ttk.Frame(transcription_frame, style="AutoCard.TFrame")
        header_row.pack(fill=tk.X)
        ttk.Label(header_row, text="TRANSCRIPTION", style="AutoCardTitle.TLabel").pack(side=tk.LEFT)

        self.transcription_track_label = ttk.Label(
            header_row,
            text="No transcript yet",
            style="AutoCardValue.TLabel"
        )
        self.transcription_track_label.pack(side=tk.LEFT, padx=(8, 0))

        details_row = ttk.Frame(transcription_frame, style="AutoCard.TFrame")
        details_row.pack(fill=tk.X, pady=(6, 0))

        self.transcription_info_label = ttk.Label(
            details_row,
            text="Backend: - | Model: - | Segments: -",
            style="Normal.TLabel"
        )
        self.transcription_info_label.pack(side=tk.LEFT)

        btn_row = ttk.Frame(transcription_frame, style="AutoCard.TFrame")
        btn_row.pack(fill=tk.X, pady=(6, 0))

        self.open_lyrics_txt_btn = ttk.Button(
            btn_row,
            text="Open Lyrics TXT",
            style="Accent.TButton",
            width=14,
            state=tk.DISABLED,
            command=lambda: self.open_generated_file(self.last_lyrics_txt_path)
        )
        self.open_lyrics_txt_btn.pack(side=tk.LEFT, padx=(0, 4))

        self.open_lyrics_srt_btn = ttk.Button(
            btn_row,
            text="Open Subtitle SRT",
            style="Accent.TButton",
            width=15,
            state=tk.DISABLED,
            command=lambda: self.open_generated_file(self.last_lyrics_srt_path)
        )
        self.open_lyrics_srt_btn.pack(side=tk.LEFT, padx=4)

    def open_generated_file(self, path):
        """Open generated lyrics/subtitle file if present."""
        if not path:
            return
        if os.path.exists(path):
            try:
                os.startfile(path)
            except OSError as exc:
                logging.warning(f"Could not open file: {exc}")
        
    def build_control_panel(self):
        """Build the control buttons panel."""
        control_frame = ttk.Frame(self.automation_content, style="Medium.TFrame", padding=8)
        control_frame.pack(fill=tk.X, padx=5, pady=5)
        
        btn_container = ttk.Frame(control_frame, style="Medium.TFrame")
        btn_container.pack(fill=tk.X)

        ttk.Label(btn_container, text="Queue Controls", style="AutoCardTitle.TLabel").pack(side=tk.LEFT, padx=(0, 10))
        
        self.start_btn = ttk.Button(btn_container, text="Start Monitor", 
                                    command=self.start_monitoring,
                                    style="Success.TButton", width=13)
        self.start_btn.pack(side=tk.LEFT, padx=2)
        
        self.stop_btn = ttk.Button(btn_container, text="Stop Monitor", 
                                   command=self.stop_monitoring,
                                   style="Danger.TButton", width=12, state=tk.DISABLED)
        self.stop_btn.pack(side=tk.LEFT, padx=2)
        
        self.process_btn = ttk.Button(btn_container, text="Process Queue", 
                                      command=self.process_queue,
                                      style="Success.TButton", width=12)
        self.process_btn.pack(side=tk.LEFT, padx=2)

        self.pause_btn = ttk.Button(btn_container, text="Pause Queue",
                                    command=self.toggle_queue_pause,
                                    style="Accent.TButton", width=11, state=tk.DISABLED)
        self.pause_btn.pack(side=tk.LEFT, padx=2)

        self.stop_queue_btn = ttk.Button(btn_container, text="Stop Queue",
                                         command=self.request_stop_queue,
                                         style="Danger.TButton", width=10, state=tk.DISABLED)
        self.stop_queue_btn.pack(side=tk.LEFT, padx=2)
        
        clear_btn = ttk.Button(btn_container, text="Clear Logs", 
                              command=self.clear_logs,
                              style="Accent.TButton", width=10)
        clear_btn.pack(side=tk.LEFT, padx=2)

        profile_row = ttk.Frame(control_frame, style="Medium.TFrame")
        profile_row.pack(fill=tk.X, pady=(8, 0))

        ttk.Label(profile_row, text="Processing Profile:", style="QCSubtle.TLabel").pack(side=tk.LEFT)
        ttk.Combobox(
            profile_row,
            textvariable=self.processing_profile_var,
            values=["Streaming Clean", "Punchy Pop", "Broadcast Tight", "Acoustic Natural"],
            width=24,
            state="readonly"
        ).pack(side=tk.LEFT, padx=(6, 12))

        ttk.Label(profile_row, text="Quick Macros:", style="QCSubtle.TLabel").pack(side=tk.LEFT, padx=(0, 8))
        ttk.Label(profile_row, text="Tone", style="QCSubtle.TLabel").pack(side=tk.LEFT)
        tk.Scale(profile_row, from_=-5, to=5, orient=tk.HORIZONTAL, variable=self.tone_macro_var,
                 resolution=1, length=90, bg="#111831", fg="#9fb2d9", troughcolor="#1c2541",
                 highlightthickness=0).pack(side=tk.LEFT, padx=(2, 8))
        ttk.Label(profile_row, text="Balance", style="QCSubtle.TLabel").pack(side=tk.LEFT)
        tk.Scale(profile_row, from_=-5, to=5, orient=tk.HORIZONTAL, variable=self.balance_macro_var,
                 resolution=1, length=90, bg="#111831", fg="#9fb2d9", troughcolor="#1c2541",
                 highlightthickness=0).pack(side=tk.LEFT, padx=(2, 8))
        ttk.Label(profile_row, text="Width", style="QCSubtle.TLabel").pack(side=tk.LEFT)
        tk.Scale(profile_row, from_=-5, to=5, orient=tk.HORIZONTAL, variable=self.width_macro_var,
                 resolution=1, length=90, bg="#111831", fg="#9fb2d9", troughcolor="#1c2541",
                 highlightthickness=0).pack(side=tk.LEFT, padx=(2, 0))

        ttk.Label(
            control_frame,
            text="Tip: Use Queue controls for batch sessions and Monitor controls for auto-ingest workflows.",
            style="QCSubtle.TLabel"
        ).pack(anchor=tk.W, pady=(6, 0))
        
    def build_log_panel(self):
        """Build the log display panel."""
        log_frame = ttk.Frame(self.automation_content, style="Medium.TFrame", padding=10)
        log_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=(5, 0))

        log_header = ttk.Frame(log_frame, style="Medium.TFrame")
        log_header.pack(fill=tk.X)

        ttk.Label(log_header, text="📝 Activity Log", style="Header.TLabel").pack(side=tk.LEFT)
        ttk.Label(log_header, text="Real-time system messages", style="QCSubtle.TLabel").pack(side=tk.LEFT, padx=(8, 0))
        
        # Text widget for logs
        self.log_text = scrolledtext.ScrolledText(
            log_frame, 
            wrap=tk.WORD, 
            font=("Consolas", 8),
            bg="#1e1e1e",
            fg="#d4d4d4",
            insertbackground="white",
            relief=tk.FLAT,
            padx=8,
            pady=8,
            height=8
        )
        self.log_text.configure(state=tk.NORMAL)
        self.log_text.bind("<Button-1>", lambda event: self.log_text.focus_set())
        self.log_text.pack(fill=tk.BOTH, expand=True, pady=(5, 0))
        
        # Configure text tags for colored logs
        self.log_text.tag_config("INFO", foreground="#4ec9b0")
        self.log_text.tag_config("WARNING", foreground="#dcdcaa")
        self.log_text.tag_config("ERROR", foreground="#f48771")
        self.log_text.tag_config("SUCCESS", foreground="#89d185")
        self.log_text.tag_config("TIMESTAMP", foreground="#858585")
        
    def build_footer(self):
        """Build the footer section."""
        footer_frame = ttk.Frame(self.automation_content, style="Dark.TFrame", padding=5)
        footer_frame.pack(fill=tk.X)
        
        footer_text = "Add files → Process queue | Start monitor for automatic processing"
        ttk.Label(footer_frame, text=footer_text, style="Normal.TLabel",
                 foreground="#858585", font=("Segoe UI", 8)).pack()

    def build_compare_tab(self):
        """Build A/B compare tab with playback and EQ visualizer."""
        compare_frame = ttk.Frame(self.compare_content, style="Medium.TFrame", padding=12)
        compare_frame.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)

        ttk.Label(compare_frame, text="🎧 Original vs Processed Compare", style="Header.TLabel").pack(anchor=tk.W)
        ttk.Label(
            compare_frame,
            text="A/B playback with live spectrum bars and quality metric deltas.",
            style="QCSubtle.TLabel"
        ).pack(anchor=tk.W, pady=(4, 8))

        selector = ttk.Frame(compare_frame, style="Medium.TFrame")
        selector.pack(fill=tk.X)
        selector.columnconfigure(1, weight=1)

        ttk.Label(selector, text="Original:", style="Normal.TLabel").grid(row=0, column=0, sticky=tk.W, padx=(0, 6), pady=2)
        self.compare_original_var = tk.StringVar()
        ttk.Entry(selector, textvariable=self.compare_original_var).grid(row=0, column=1, sticky=tk.EW, pady=2)
        ttk.Button(selector, text="Browse", style="Accent.TButton", width=10,
                   command=lambda: self.select_compare_file("original")).grid(row=0, column=2, padx=(6, 2), pady=2)
        ttk.Button(selector, text="▶ Play", style="Success.TButton", width=10,
                   command=lambda: self.play_compare_track("original")).grid(row=0, column=3, padx=2, pady=2)

        ttk.Label(selector, text="Processed:", style="Normal.TLabel").grid(row=1, column=0, sticky=tk.W, padx=(0, 6), pady=2)
        self.compare_processed_var = tk.StringVar()
        ttk.Entry(selector, textvariable=self.compare_processed_var).grid(row=1, column=1, sticky=tk.EW, pady=2)
        ttk.Button(selector, text="Browse", style="Accent.TButton", width=10,
                   command=lambda: self.select_compare_file("processed")).grid(row=1, column=2, padx=(6, 2), pady=2)
        ttk.Button(selector, text="▶ Play", style="Success.TButton", width=10,
                   command=lambda: self.play_compare_track("processed")).grid(row=1, column=3, padx=2, pady=2)

        ttk.Button(selector, text="Auto Pair", style="Accent.TButton", width=10,
               command=self.auto_pair_compare_tracks).grid(row=0, column=4, rowspan=2, padx=(6, 0), pady=2)

        controls = ttk.Frame(compare_frame, style="Medium.TFrame")
        controls.pack(fill=tk.X, pady=(8, 8))
        ttk.Button(controls, text="Analyze Pair", style="Accent.TButton", width=14,
                   command=self.run_compare_analysis).pack(side=tk.LEFT, padx=(0, 4))
        ttk.Button(controls, text="Pause / Resume", style="Accent.TButton", width=14,
                   command=self.toggle_compare_pause).pack(side=tk.LEFT, padx=4)
        ttk.Button(controls, text="⏹ Stop", style="Error.TButton", width=12,
                   command=self.stop_compare_playback).pack(side=tk.LEFT, padx=4)

        self.compare_status_label = ttk.Label(
            controls,
            text="Ready. Select two tracks for A/B compare.",
            style="Normal.TLabel"
        )
        self.compare_status_label.pack(side=tk.LEFT, padx=(10, 0))

        self.compare_backend_label = ttk.Label(
            controls,
            text="Playback: Detecting...",
            style="QCSubtle.TLabel"
        )
        self.compare_backend_label.pack(side=tk.RIGHT, padx=(8, 0))

        viz_wrap = ttk.Frame(compare_frame, style="CompareCard.TFrame", padding=10)
        viz_wrap.pack(fill=tk.BOTH, expand=True)
        ttk.Label(viz_wrap, text="EQ Visualizer", style="CompareLabel.TLabel").pack(anchor=tk.W)

        self.eq_canvas = tk.Canvas(viz_wrap, bg="#080d1f", highlightthickness=0, relief=tk.FLAT, height=180)
        self.eq_canvas.pack(fill=tk.X, pady=(6, 8))

        metrics_frame = ttk.Frame(viz_wrap, style="CompareCard.TFrame")
        metrics_frame.pack(fill=tk.BOTH, expand=True)

        self.compare_summary_label = ttk.Label(
            metrics_frame,
            text="Run analysis to see original vs processed deltas.",
            style="CompareValue.TLabel"
        )
        self.compare_summary_label.pack(anchor=tk.W, pady=(0, 6))

        self.compare_detail_text = scrolledtext.ScrolledText(
            metrics_frame,
            wrap=tk.WORD,
            font=("Consolas", 10),
            bg="#0a1127",
            fg="#d4dfff",
            insertbackground="white",
            relief=tk.FLAT,
            padx=8,
            pady=8,
            height=12
        )
        self.compare_detail_text.pack(fill=tk.BOTH, expand=True)
        self.compare_detail_text.insert(tk.END, "Original vs Processed details will appear here.\n")

        self.init_playback_backend()
        self.draw_eq_bars([0.0] * self.eq_bar_count)

    def update_compare_backend_label(self):
        """Update playback backend indicator text in Compare tab."""
        if not hasattr(self, "compare_backend_label"):
            return

        if self.playback_backend_ready and self.playback_backend == "pygame":
            self.compare_backend_label.config(text="Playback: pygame (HQ)")
        elif self.playback_backend_ready and self.playback_backend == "winsound":
            self.compare_backend_label.config(text="Playback: winsound (WAV fallback)")
        else:
            self.compare_backend_label.config(text="Playback: unavailable")

    def init_playback_backend(self):
        """Initialize high-quality playback backend."""
        if PYGAME_AVAILABLE:
            try:
                if not pygame.mixer.get_init():
                    pygame.mixer.init(frequency=48000, size=-16, channels=2, buffer=512)
                self.playback_backend_ready = True
                self.playback_backend = "pygame"
                self.update_compare_backend_label()
                return
            except Exception:
                pass

        if WINSOUND_AVAILABLE:
            self.playback_backend_ready = True
            self.playback_backend = "winsound"
            self.update_compare_backend_label()
            return

        self.playback_backend_ready = False
        self.playback_backend = "none"
        self.update_compare_backend_label()

    def select_compare_file(self, role):
        """Select original or processed file for compare tab."""
        initial_dir = self.dirs["input"] if role == "original" else self.dirs["output"]
        current = self.compare_files.get(role)
        if current and os.path.exists(current):
            initial_dir = os.path.dirname(current)

        file_path = filedialog.askopenfilename(
            title=f"Select {role.title()} Track",
            initialdir=initial_dir,
            filetypes=[
                ("Audio Files", "*.wav *.mp3 *.flac *.aiff"),
                ("All Files", "*.*")
            ]
        )
        if not file_path:
            return

        normalized = os.path.abspath(file_path)
        self.compare_files[role] = normalized
        if role == "original":
            self.compare_original_var.set(normalized)
        else:
            self.compare_processed_var.set(normalized)

        self.compare_status_label.config(text=f"Loaded {role}: {os.path.basename(normalized)}")

    def normalize_track_key(self, file_path):
        """Normalize file names to match original and processed pairs."""
        name = os.path.basename(file_path)
        base = os.path.splitext(name)[0]
        base = base.replace("_master", "")
        for suffix in ["__PROCESSED", "__SKIPPED"]:
            if suffix in base:
                base = base.split(suffix)[0]
        return base.strip().lower()

    def normalize_processing_track_name(self, source):
        """Normalize a source filename/path to a stable track name."""
        base = os.path.splitext(os.path.basename(source))[0]
        for suffix in ["__PROCESSED", "__SKIPPED"]:
            if suffix in base:
                base = base.split(suffix)[0]
        if base.lower().endswith("_master"):
            base = base[:-7]
        if base.lower().endswith("_mix"):
            base = base[:-4]
        return base.strip()

    def is_path_within(self, root_dir, file_path):
        """Return True when file_path is inside root_dir."""
        try:
            root_abs = os.path.abspath(root_dir)
            file_abs = os.path.abspath(file_path)
            return os.path.commonpath([root_abs, file_abs]) == root_abs
        except ValueError:
            return False

    def auto_pair_compare_tracks(self):
        """Auto-select best original/processed pair from input and output folders."""
        input_files = []
        for name in os.listdir(self.dirs["input"]):
            path = os.path.join(self.dirs["input"], name)
            if os.path.isfile(path) and name.lower().endswith((".wav", ".mp3", ".flac", ".aiff")):
                input_files.append(path)

        output_files = []
        for name in os.listdir(self.dirs["output"]):
            path = os.path.join(self.dirs["output"], name)
            if os.path.isfile(path) and name.lower().endswith((".wav", ".mp3", ".flac", ".aiff")):
                output_files.append(path)

        if not input_files or not output_files:
            self.compare_status_label.config(text="Need files in both input and output folders for auto-pair.")
            return

        output_map = {}
        for path in output_files:
            key = self.normalize_track_key(path)
            existing = output_map.get(key)
            if not existing or os.path.getmtime(path) > os.path.getmtime(existing):
                output_map[key] = path

        chosen_pair = None
        sorted_inputs = sorted(input_files, key=os.path.getmtime, reverse=True)
        for input_path in sorted_inputs:
            key = self.normalize_track_key(input_path)
            match = output_map.get(key)
            if match:
                chosen_pair = (input_path, match)
                break

        if not chosen_pair:
            chosen_pair = (sorted_inputs[0], max(output_files, key=os.path.getmtime))

        original, processed = chosen_pair
        self.compare_files["original"] = original
        self.compare_files["processed"] = processed
        self.compare_original_var.set(original)
        self.compare_processed_var.set(processed)
        self.compare_status_label.config(
            text=f"Auto-paired: {os.path.basename(original)} ↔ {os.path.basename(processed)}"
        )

    def run_compare_analysis(self):
        """Analyze selected original and processed tracks."""
        if self.compare_original_var.get().strip():
            self.compare_files["original"] = self.compare_original_var.get().strip()
        if self.compare_processed_var.get().strip():
            self.compare_files["processed"] = self.compare_processed_var.get().strip()

        original = self.compare_files.get("original")
        processed = self.compare_files.get("processed")

        if not original or not processed:
            self.compare_status_label.config(text="Select both original and processed files first.")
            return

        if not os.path.exists(original) or not os.path.exists(processed):
            self.compare_status_label.config(text="One or both selected files no longer exist.")
            return

        self.compare_status_label.config(text="Running compare analysis...")
        threading.Thread(target=self.run_compare_analysis_thread, args=(original, processed), daemon=True).start()

    def run_compare_analysis_thread(self, original, processed):
        """Background compare analysis worker."""
        try:
            original_report = analyze_audio_quality(original)
            processed_report = analyze_audio_quality(processed)
            self.compare_reports["original"] = original_report
            self.compare_reports["processed"] = processed_report
            self.root.after(0, self.render_compare_analysis)
        except Exception as exc:
            self.root.after(0, lambda: self.compare_status_label.config(text=f"Compare analysis failed: {exc}"))

    def render_compare_analysis(self):
        """Render original vs processed analysis details."""
        original = self.compare_reports.get("original")
        processed = self.compare_reports.get("processed")
        if not original or not processed:
            return

        loud_orig = original.get("loudness", {})
        loud_proc = processed.get("loudness", {})

        def fmt_delta(a, b, unit=""):
            if a is None or b is None:
                return "-"
            return f"{b - a:+.2f}{unit}"

        orig_lufs = loud_orig.get("input_i") if loud_orig.get("analysis_available") else None
        proc_lufs = loud_proc.get("input_i") if loud_proc.get("analysis_available") else None
        orig_tp = loud_orig.get("input_tp") if loud_orig.get("analysis_available") else None
        proc_tp = loud_proc.get("input_tp") if loud_proc.get("analysis_available") else None

        summary = (
            f"Processed {processed.get('status', 'UNKNOWN')} | "
            f"LUFS {fmt_delta(orig_lufs, proc_lufs, ' LUFS')} | "
            f"TP {fmt_delta(orig_tp, proc_tp, ' dBTP')}"
        )
        self.compare_summary_label.config(text=summary)

        lines = [
            "COMPARE SUMMARY",
            "-" * 56,
            f"Original File : {os.path.basename(original.get('file_path', ''))}",
            f"Processed File: {os.path.basename(processed.get('file_path', ''))}",
            "",
            "Quick Checklist:",
            f"[{'OK' if processed.get('clipped_percent', 0.0) == 0 else 'X'}] No clipping",
            f"[{'OK' if (proc_tp is None or proc_tp <= -1.0) else 'X'}] True peak <= -1.0 dBTP",
            f"[{'OK' if (proc_lufs is None or -16.0 <= proc_lufs <= -8.0) else '!'}] LUFS in streaming range",
            f"[{'OK' if processed.get('status') != 'FAIL' else 'X'}] Automated QC not failing",
            "",
            "Key Deltas:",
            f"- Peak: {fmt_delta(original.get('peak_dbfs'), processed.get('peak_dbfs'), ' dBFS')}",
            f"- RMS: {fmt_delta(original.get('rms_dbfs'), processed.get('rms_dbfs'), ' dBFS')}",
            f"- LUFS: {fmt_delta(orig_lufs, proc_lufs, ' LUFS')}",
            f"- True Peak: {fmt_delta(orig_tp, proc_tp, ' dBTP')}",
            f"- Clipping: {fmt_delta(original.get('clipped_percent'), processed.get('clipped_percent'), ' %')}",
            "",
            "Original  |  Processed",
            f"Status: {original.get('status')}  |  {processed.get('status')}",
            f"Peak:   {original.get('peak_dbfs', 0.0):.2f} dBFS  |  {processed.get('peak_dbfs', 0.0):.2f} dBFS",
            f"RMS:    {original.get('rms_dbfs', 0.0):.2f} dBFS  |  {processed.get('rms_dbfs', 0.0):.2f} dBFS",
            f"Clip:   {original.get('clipped_percent', 0.0):.4f}%  |  {processed.get('clipped_percent', 0.0):.4f}%",
            "",
            "Processed Issues:",
        ]
        for level, message in processed.get("issues", []):
            lines.append(f"[{level}] {message}")
        lines.append("-" * 56)

        self.compare_detail_text.delete(1.0, tk.END)
        self.compare_detail_text.insert(tk.END, "\n".join(lines))
        self.compare_status_label.config(text="Compare analysis complete.")

    def play_compare_track(self, role):
        """Play original or processed track with EQ visualizer."""
        if role == "original" and self.compare_original_var.get().strip():
            self.compare_files["original"] = self.compare_original_var.get().strip()
        if role == "processed" and self.compare_processed_var.get().strip():
            self.compare_files["processed"] = self.compare_processed_var.get().strip()

        path = self.compare_files.get(role)
        if not path:
            self.compare_status_label.config(text=f"Select a {role} file first.")
            return
        if not os.path.exists(path):
            self.compare_status_label.config(text=f"{role.title()} file no longer exists.")
            return
        if not self.playback_backend_ready:
            self.compare_status_label.config(text="Playback backend unavailable. Install pygame for full playback support.")
            return

        try:
            if self.visualizer_job:
                try:
                    self.root.after_cancel(self.visualizer_job)
                except Exception:
                    pass
                self.visualizer_job = None

            if self.playback_backend == "pygame":
                pygame.mixer.music.load(path)
                pygame.mixer.music.play()
            elif self.playback_backend == "winsound":
                if not path.lower().endswith(".wav"):
                    self.compare_status_label.config(text="Winsound fallback supports WAV only. Install pygame for MP3/FLAC playback.")
                    return
                winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
            else:
                self.compare_status_label.config(text="No playback backend available.")
                return

            self.current_playback_path = path
            self.current_playback_role = role
            self.is_compare_playing = True
            self.playback_start_time = time.time()
            viz_ready = True
            try:
                self.ensure_visualizer_cache(path)
            except Exception as viz_exc:
                viz_ready = False
                self.draw_eq_bars([0.0] * self.eq_bar_count)
                logging.warning(f"Visualizer unavailable for {path}: {viz_exc}")

            self.compare_status_label.config(text=f"Playing {role}: {os.path.basename(path)}")
            if not viz_ready:
                self.compare_status_label.config(text=f"Playing {role} (visualizer unavailable for this format).")
            self.schedule_visualizer_update()
        except Exception as exc:
            self.compare_status_label.config(text=f"Playback failed: {exc}")

    def toggle_compare_pause(self):
        """Pause or resume compare playback."""
        if not self.playback_backend_ready:
            return
        if not self.current_playback_path:
            return

        if self.playback_backend != "pygame":
            self.compare_status_label.config(text="Pause/resume is available with pygame backend only.")
            return

        try:
            if pygame.mixer.music.get_busy() and self.is_compare_playing:
                pygame.mixer.music.pause()
                self.is_compare_playing = False
                self.compare_status_label.config(text="Playback paused.")
            else:
                pygame.mixer.music.unpause()
                self.is_compare_playing = True
                self.compare_status_label.config(text="Playback resumed.")
                self.schedule_visualizer_update()
        except Exception as exc:
            self.compare_status_label.config(text=f"Pause/resume failed: {exc}")

    def stop_compare_playback(self):
        """Stop playback and reset visualizer."""
        if self.playback_backend_ready and self.playback_backend == "pygame":
            try:
                pygame.mixer.music.stop()
            except Exception:
                pass
        elif self.playback_backend_ready and self.playback_backend == "winsound":
            try:
                winsound.PlaySound(None, 0)
            except Exception:
                pass

        self.is_compare_playing = False
        self.current_playback_path = None
        self.current_playback_role = None
        if self.visualizer_job:
            try:
                self.root.after_cancel(self.visualizer_job)
            except Exception:
                pass
            self.visualizer_job = None

        self.draw_eq_bars([0.0] * self.eq_bar_count)
        self.compare_status_label.config(text="Playback stopped.")

    def ensure_visualizer_cache(self, file_path):
        """Precompute EQ frames for visualizer updates."""
        if file_path in self.compare_audio_cache:
            return

        audio, sample_rate = sf.read(file_path, dtype="float32", always_2d=True)
        mono = np.mean(audio, axis=1)
        duration = len(mono) / float(sample_rate)

        frame_size = 2048
        hop_size = 1024
        window = np.hanning(frame_size).astype(np.float32)
        freq_bins = np.fft.rfftfreq(frame_size, d=1.0 / sample_rate)
        band_edges = np.logspace(np.log10(40), np.log10(min(18000, sample_rate / 2 - 10)), self.eq_bar_count + 1)

        frames = []
        if len(mono) < frame_size:
            mono = np.pad(mono, (0, frame_size - len(mono)))

        for start in range(0, max(1, len(mono) - frame_size), hop_size):
            frame = mono[start:start + frame_size]
            if len(frame) < frame_size:
                frame = np.pad(frame, (0, frame_size - len(frame)))
            spectrum = np.abs(np.fft.rfft(frame * window))
            band_values = []
            for idx in range(self.eq_bar_count):
                low = band_edges[idx]
                high = band_edges[idx + 1]
                mask = (freq_bins >= low) & (freq_bins < high)
                if np.any(mask):
                    band_values.append(float(np.mean(spectrum[mask])))
                else:
                    band_values.append(0.0)
            frames.append(np.array(band_values, dtype=np.float32))

        if not frames:
            frames = [np.zeros(self.eq_bar_count, dtype=np.float32)]

        frame_matrix = np.vstack(frames)
        frame_matrix = np.log1p(frame_matrix)
        max_value = float(np.max(frame_matrix)) if frame_matrix.size else 1.0
        if max_value > 0:
            frame_matrix = frame_matrix / max_value

        self.compare_audio_cache[file_path] = {
            "frames": frame_matrix,
            "duration": duration,
        }

    def schedule_visualizer_update(self):
        """Schedule next visualizer render while playing."""
        if not self.is_compare_playing or not self.current_playback_path:
            return

        if self.current_playback_path not in self.compare_audio_cache:
            self.visualizer_job = self.root.after(200, self.schedule_visualizer_update)
            return

        cache = self.compare_audio_cache[self.current_playback_path]
        frames = cache["frames"]
        duration = max(cache["duration"], 0.001)

        if self.playback_backend == "pygame":
            if self.playback_backend_ready and not pygame.mixer.music.get_busy():
                self.stop_compare_playback()
                return
            pos_ms = pygame.mixer.music.get_pos() if self.playback_backend_ready else 0
            pos_sec = max(0.0, pos_ms / 1000.0)
        else:
            pos_sec = max(0.0, time.time() - self.playback_start_time)
            if pos_sec >= duration:
                self.stop_compare_playback()
                return

        progress = min(1.0, pos_sec / duration)
        frame_index = min(len(frames) - 1, int(progress * (len(frames) - 1)))
        levels = frames[frame_index]
        self.draw_eq_bars(levels)

        self.visualizer_job = self.root.after(45, self.schedule_visualizer_update)

    def draw_eq_bars(self, levels):
        """Draw futuristic EQ bar visualizer."""
        self.eq_canvas.update_idletasks()
        width = max(self.eq_canvas.winfo_width(), 10)
        height = max(self.eq_canvas.winfo_height(), 10)
        self.eq_canvas.delete("all")

        bars = len(levels)
        if bars == 0:
            return

        bar_width = width / bars
        for index, value in enumerate(levels):
            norm = max(0.0, min(1.0, float(value)))
            bar_height = (height - 20) * norm
            x0 = index * bar_width + 1
            x1 = (index + 1) * bar_width - 2
            y1 = height - 6
            y0 = y1 - bar_height

            r = int(50 + (180 * norm))
            g = int(120 + (110 * norm))
            b = int(255 - (120 * norm))
            color = f"#{r:02x}{g:02x}{b:02x}"
            self.eq_canvas.create_rectangle(x0, y0, x1, y1, fill=color, width=0)

            if norm > 0.65:
                glow_y = max(0, y0 - 2)
                self.eq_canvas.create_line(x0, glow_y, x1, glow_y, fill="#9be3ff", width=1)

    def build_quality_check_tab(self):
        """Build the quality-check tab for post-processing analysis."""
        qc_frame = ttk.Frame(self.quality_content, style="Medium.TFrame", padding=12)
        qc_frame.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)

        ttk.Label(qc_frame, text="✅ Post-Processing Quality Check", style="Header.TLabel").pack(anchor=tk.W)
        ttk.Label(
            qc_frame,
            text="Select multiple mastered files, analyze them, and review checklist summary + per-file details.",
            style="QCSubtle.TLabel"
        ).pack(anchor=tk.W, pady=(4, 8))

        controls = ttk.Frame(qc_frame, style="Medium.TFrame")
        controls.pack(fill=tk.X)

        self.qc_files_label = ttk.Label(controls, text="0 files selected", style="Normal.TLabel")
        self.qc_files_label.pack(side=tk.LEFT, fill=tk.X, expand=True)

        ttk.Button(
            controls,
            text="Select Files",
            command=self.select_qc_files,
            style="Accent.TButton",
            width=12
        ).pack(side=tk.LEFT, padx=2)

        ttk.Button(
            controls,
            text="Load All Masters",
            command=self.use_all_masters,
            style="Accent.TButton",
            width=16
        ).pack(side=tk.LEFT, padx=2)

        ttk.Button(
            controls,
            text="Clear",
            command=self.clear_qc_selection,
            style="Accent.TButton",
            width=10
        ).pack(side=tk.LEFT, padx=2)

        self.qc_analyze_btn = ttk.Button(
            controls,
            text="Analyze Batch",
            command=self.run_quality_check_batch,
            style="Success.TButton",
            width=14
        )
        self.qc_analyze_btn.pack(side=tk.LEFT, padx=(6, 0))

        self.qc_status_label = ttk.Label(qc_frame, text="Choose files, then run batch analysis.", style="Normal.TLabel")
        self.qc_status_label.pack(anchor=tk.W, pady=(8, 6))

        summary_frame = ttk.Frame(qc_frame, style="Medium.TFrame")
        summary_frame.pack(fill=tk.X, pady=(0, 8))

        self.qc_summary_vars = {
            "total": tk.StringVar(value="0"),
            "pass": tk.StringVar(value="0"),
            "warn": tk.StringVar(value="0"),
            "fail": tk.StringVar(value="0"),
        }

        self.build_qc_summary_card(summary_frame, "Files", self.qc_summary_vars["total"], 0)
        self.build_qc_summary_card(summary_frame, "Pass", self.qc_summary_vars["pass"], 1)
        self.build_qc_summary_card(summary_frame, "Warn", self.qc_summary_vars["warn"], 2)
        self.build_qc_summary_card(summary_frame, "Fail", self.qc_summary_vars["fail"], 3)

        checklist_frame = ttk.Frame(qc_frame, style="Medium.TFrame")
        checklist_frame.pack(fill=tk.BOTH, expand=True)

        table_wrap = ttk.Frame(checklist_frame, style="Medium.TFrame")
        table_wrap.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 5))

        ttk.Label(table_wrap, text="Checklist Summary", style="Header.TLabel").pack(anchor=tk.W, pady=(0, 4))

        self.qc_tree = ttk.Treeview(
            table_wrap,
            columns=("file", "status", "lufs", "tp", "clip", "phase"),
            show="headings",
            height=14
        )
        self.qc_tree.heading("file", text="File")
        self.qc_tree.heading("status", text="Status")
        self.qc_tree.heading("lufs", text="LUFS")
        self.qc_tree.heading("tp", text="True Peak")
        self.qc_tree.heading("clip", text="Clipping")
        self.qc_tree.heading("phase", text="Phase")

        self.qc_tree.column("file", width=340, anchor=tk.W)
        self.qc_tree.column("status", width=80, anchor=tk.CENTER)
        self.qc_tree.column("lufs", width=90, anchor=tk.CENTER)
        self.qc_tree.column("tp", width=90, anchor=tk.CENTER)
        self.qc_tree.column("clip", width=90, anchor=tk.CENTER)
        self.qc_tree.column("phase", width=90, anchor=tk.CENTER)

        self.qc_tree.tag_configure("PASS", foreground="#89d185")
        self.qc_tree.tag_configure("WARN", foreground="#dcdcaa")
        self.qc_tree.tag_configure("FAIL", foreground="#f48771")
        self.qc_tree.tag_configure("ERROR", foreground="#f48771")
        self.qc_tree.bind("<<TreeviewSelect>>", self.on_qc_row_select)

        qc_scrollbar = ttk.Scrollbar(table_wrap, orient=tk.VERTICAL, command=self.qc_tree.yview)
        self.qc_tree.configure(yscrollcommand=qc_scrollbar.set)
        self.qc_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        qc_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.qc_result_text = scrolledtext.ScrolledText(
            checklist_frame,
            wrap=tk.WORD,
            font=("Consolas", 9),
            bg="#1e1e1e",
            fg="#d4d4d4",
            insertbackground="white",
            relief=tk.FLAT,
            padx=8,
            pady=8,
            height=14,
            width=48
        )
        self.qc_result_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=False)
        self.qc_result_text.insert(tk.END, "Select files and run analysis.\nClick a row to view detailed checklist.\n")

    def build_qc_summary_card(self, parent, title, value_var, column):
        """Create one summary card for QC dashboard."""
        card = ttk.Frame(parent, style="QCCard.TFrame", padding=10)
        card.grid(row=0, column=column, sticky=tk.NSEW, padx=3)
        parent.columnconfigure(column, weight=1)

        ttk.Label(card, text=title, style="QCCardTitle.TLabel").pack(anchor=tk.W)
        ttk.Label(card, textvariable=value_var, style="QCCardValue.TLabel").pack(anchor=tk.W, pady=(4, 0))

    def select_qc_files(self):
        """Select multiple audio files for quality checks."""
        file_paths = filedialog.askopenfilenames(
            title="Select Mastered Audio Files",
            filetypes=[
                ("Audio Files", "*.wav *.mp3 *.flac *.aiff"),
                ("WAV Files", "*.wav"),
                ("All Files", "*.*")
            ]
        )

        if not file_paths:
            return

        deduped = []
        seen = set()
        for path in file_paths:
            normalized = os.path.abspath(path)
            if normalized not in seen:
                seen.add(normalized)
                deduped.append(normalized)

        self.qc_selected_files = deduped
        self.qc_files_label.config(text=f"{len(self.qc_selected_files)} files selected")
        self.qc_status_label.config(text="Files loaded. Ready for batch analysis.")

    def use_all_masters(self):
        """Load all mastered WAV files from output folder."""
        output_dir = self.dirs["output"]
        wav_files = []
        for name in os.listdir(output_dir):
            path = os.path.join(output_dir, name)
            if os.path.isfile(path) and name.lower().endswith(".wav"):
                wav_files.append(path)

        if not wav_files:
            self.qc_status_label.config(text="No mastered WAV files found in output folder.")
            return

        wav_files.sort(key=os.path.getmtime, reverse=True)
        self.qc_selected_files = wav_files
        self.qc_files_label.config(text=f"{len(self.qc_selected_files)} files selected")
        self.qc_status_label.config(text=f"Loaded {len(self.qc_selected_files)} mastered files from output folder.")

    def clear_qc_selection(self):
        """Reset selected files and current QC results."""
        self.qc_selected_files = []
        self.qc_reports_by_file = {}
        self.qc_files_label.config(text="0 files selected")
        self.qc_status_label.config(text="Selection cleared.")
        self.qc_tree.delete(*self.qc_tree.get_children())
        self.qc_result_text.delete(1.0, tk.END)
        self.qc_result_text.insert(tk.END, "Select files and run analysis.\nClick a row to view detailed checklist.\n")
        self.update_qc_summary([])

    def run_quality_check_batch(self):
        """Run quality checks for selected files in a worker thread."""
        if not self.qc_selected_files:
            self.qc_status_label.config(text="Please select one or more files first.")
            return

        valid_files = [path for path in self.qc_selected_files if os.path.exists(path)]
        if not valid_files:
            self.qc_status_label.config(text="Selected files do not exist anymore.")
            return

        self.qc_analyze_btn.config(state=tk.DISABLED)
        self.qc_tree.delete(*self.qc_tree.get_children())
        self.qc_result_text.delete(1.0, tk.END)
        self.qc_reports_by_file = {}
        self.update_qc_summary([])
        self.qc_status_label.config(text=f"Running analysis for {len(valid_files)} file(s)...")

        threading.Thread(target=self.run_quality_check_thread, args=(valid_files,), daemon=True).start()

    def run_quality_check_thread(self, file_paths):
        """Background worker for batch quality analysis."""
        reports = []
        try:
            total = len(file_paths)
            for index, file_path in enumerate(file_paths, start=1):
                report = analyze_audio_quality(file_path)
                reports.append(report)
                self.root.after(0, lambda i=index, t=total: self.qc_status_label.config(
                    text=f"Analyzing files... {i}/{t}"
                ))

            self.root.after(0, lambda: self.display_quality_batch_report(reports))
        except Exception as exc:
            self.root.after(0, lambda: self.qc_status_label.config(text=f"Quality check failed: {exc}"))
        finally:
            self.root.after(0, lambda: self.qc_analyze_btn.config(state=tk.NORMAL))

    def display_quality_batch_report(self, reports):
        """Render summary checklist table for all analyzed files."""
        self.update_qc_summary(reports)

        for report in reports:
            file_path = report.get("file_path", "")
            file_name = os.path.basename(file_path)
            status = report.get("status", "UNKNOWN")
            loudness = report.get("loudness", {})

            lufs = "-"
            tp = "-"
            if loudness.get("analysis_available"):
                lufs = f"{loudness.get('input_i', 0.0):.2f}"
                tp = f"{loudness.get('input_tp', 0.0):.2f}"

            clip = f"{report.get('clipped_percent', 0.0):.4f}%"
            phase = report.get("phase_correlation")
            phase_text = "-" if phase is None else f"{phase:.2f}"

            self.qc_tree.insert(
                "",
                tk.END,
                iid=file_path,
                values=(file_name, status, lufs, tp, clip, phase_text),
                tags=(status,)
            )
            self.qc_reports_by_file[file_path] = report

        if reports:
            first_path = reports[0].get("file_path")
            if first_path:
                self.qc_tree.selection_set(first_path)
                self.display_quality_report_detail(self.qc_reports_by_file[first_path])

        self.qc_status_label.config(text=f"Batch quality check complete: {len(reports)} file(s) analyzed.")
        logging.info(f"QC batch complete: {len(reports)} file(s)")

    def update_qc_summary(self, reports):
        """Update summary cards from report statuses."""
        total = len(reports)
        pass_count = sum(1 for report in reports if report.get("status") == "PASS")
        warn_count = sum(1 for report in reports if report.get("status") == "WARN")
        fail_count = sum(1 for report in reports if report.get("status") == "FAIL")

        self.qc_summary_vars["total"].set(str(total))
        self.qc_summary_vars["pass"].set(str(pass_count))
        self.qc_summary_vars["warn"].set(str(warn_count))
        self.qc_summary_vars["fail"].set(str(fail_count))
        if total > 0:
            self.last_qc_summary_text = f"{pass_count} PASS | {warn_count} WARN | {fail_count} FAIL (total {total})"
            self.latest_qc_var.set(self.last_qc_summary_text)

    def on_qc_row_select(self, _event):
        """Show detailed checklist for selected file row."""
        selected = self.qc_tree.selection()
        if not selected:
            return

        file_path = selected[0]
        report = self.qc_reports_by_file.get(file_path)
        if report:
            self.display_quality_report_detail(report)

    def display_quality_report_detail(self, report):
        """Render detailed checklist for one selected file."""
        status = report.get("status", "UNKNOWN")
        file_name = os.path.basename(report.get("file_path", ""))
        loudness = report.get("loudness", {})

        lines = [
            "=" * 70,
            f"FILE: {file_name}",
            f"STATUS: {status}",
            "-" * 70,
            "CHECKLIST:",
            f"[{'OK' if report.get('clipped_percent', 0.0) == 0.0 else 'X'}] No clipping above full scale",
            f"[{'OK' if (not loudness.get('analysis_available') or loudness.get('input_tp', 0.0) <= -1.0) else 'X'}] True peak <= -1.0 dBTP",
            f"[{'OK' if (not loudness.get('analysis_available') or (-16.0 <= loudness.get('input_i', -14.0) <= -8.0)) else '!'}] LUFS in typical streaming range",
            f"[{'OK' if (report.get('phase_correlation') is None or report.get('phase_correlation', 1.0) >= 0.0) else 'X'}] Stereo phase safe for mono",
            "-" * 70,
            "DETAILS:",
            f"Sample Rate: {report.get('sample_rate')} Hz",
            f"Channels: {report.get('channels')}",
            f"Peak: {report.get('peak_dbfs', 0.0):.2f} dBFS",
            f"RMS: {report.get('rms_dbfs', 0.0):.2f} dBFS",
            f"Clipped Samples: {report.get('clipped_samples')} ({report.get('clipped_percent', 0.0):.4f}%)",
        ]

        phase = report.get("phase_correlation")
        mono_loss = report.get("mono_fold_loss_db")
        if phase is not None:
            lines.append(f"Phase Correlation: {phase:.2f}")
        if mono_loss is not None:
            lines.append(f"Mono Fold-Down Delta: {mono_loss:.2f} dB")

        if loudness.get("analysis_available"):
            lines.extend([
                "",
                "LOUDNESS (ffmpeg loudnorm):",
                f"- Integrated Loudness: {loudness.get('input_i'):.2f} LUFS",
                f"- True Peak: {loudness.get('input_tp'):.2f} dBTP",
                f"- Loudness Range: {loudness.get('input_lra'):.2f} LU",
                f"- Threshold: {loudness.get('input_thresh'):.2f} LUFS",
            ])
        else:
            lines.extend([
                "",
                "LOUDNESS (ffmpeg loudnorm):",
                f"- Not available: {loudness.get('analysis_error')}",
            ])

        lines.extend(["", "ISSUES:"])
        for level, message in report.get("issues", []):
            lines.append(f"[{level}] {message}")
        lines.append("=" * 70)
        lines.append("")

        self.qc_result_text.delete(1.0, tk.END)
        self.qc_result_text.insert(tk.END, "\n".join(lines))
        self.qc_result_text.see(tk.END)
        
    def setup_gui_logging(self):
        """Setup logging to display in GUI."""
        # Clear all existing handlers
        logger = logging.getLogger()
        for handler in logger.handlers[:]:
            logger.removeHandler(handler)
        logger.handlers = []

        # Set root logger level
        logger.setLevel(logging.DEBUG)

        # Create custom handler
        self.gui_handler = GUILogHandler(self.log_text, self.update_activity)
        self.gui_handler.setLevel(logging.DEBUG)
        formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s',
                                     datefmt='%H:%M:%S')
        self.gui_handler.setFormatter(formatter)
        logger.addHandler(self.gui_handler)

        # Also log to file
        log_file = os.path.join(self.dirs["logs"], "automaster.log")
        file_handler = logging.FileHandler(log_file, encoding="utf-8", mode='a')
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

        logger.info("===== GUI STARTED =====")
        logger.info(f"Python: {sys.executable}")

    def set_monitor_stopped_state(self, activity_text="Idle"):
        """Reset monitor UI controls to stopped state."""
        self.start_btn.config(state=tk.NORMAL)
        self.stop_btn.config(state=tk.DISABLED)
        self.status_label.config(text="● Stopped", foreground="#f48771")
        self.activity_label.config(text=activity_text)
        self.monitor_status_var.set("Monitoring: Stopped")
        self.refresh_dashboard_cards()
        
    def start_monitoring(self):
        """Start the file monitoring service."""
        if self.is_running:
            return
        
        self.is_running = True
        self.start_btn.config(state=tk.DISABLED)
        self.stop_btn.config(state=tk.NORMAL)
        self.status_label.config(text="● Running", foreground="#4ec9b0")
        self.activity_label.config(text="Starting monitor...")
        self.monitor_status_var.set("Monitoring: Running")
        logging.info("=== AutoMaster Pro Started ===")
        logging.info(f"Monitoring: {self.dirs['input']}")
        
        # Start monitoring in separate thread
        def monitor():
            try:
                self.pipeline = AudioPipeline(self.dirs, self.get_pipeline_options())
                event_handler = AudioFileHandler(self.pipeline, processing_lock=self.processing_lock)
                self.observer = Observer()
                self.observer.schedule(event_handler, self.dirs["input"], recursive=False)
                self.observer.start()
                self.root.after(0, self.refresh_dashboard_cards)

                while self.is_running:
                    time.sleep(1)
            except Exception as exc:
                logging.exception("Monitoring error")
                self.is_running = False
                err_msg = str(exc).strip() or "unknown error"
                self.root.after(
                    0,
                    lambda msg=f"Monitor error: {err_msg[:80]}": self.set_monitor_stopped_state(msg)
                )
            finally:
                if self.observer:
                    try:
                        self.observer.stop()
                    except Exception:
                        pass
                    try:
                        if self.observer.is_alive():
                            self.observer.join()
                    except Exception:
                        pass
        
        self.monitor_thread = threading.Thread(target=monitor, daemon=True)
        self.monitor_thread.start()
        
    def stop_monitoring(self):
        """Stop the file monitoring service."""
        if not self.is_running:
            return
        
        self.is_running = False
        self.set_monitor_stopped_state("Idle")
        
        logging.info("=== AutoMaster Pro Stopped ===")
        
    def add_multiple_files(self):
        """Allow user to select and add multiple files to the queue."""
        file_paths = filedialog.askopenfilenames(
            title="Select Audio Files",
            filetypes=[
                ("Audio Files", "*.wav *.mp3 *.aiff *.flac"),
                ("WAV Files", "*.wav"),
                ("MP3 Files", "*.mp3"),
                ("AIFF Files", "*.aiff"),
                ("FLAC Files", "*.flac"),
                ("All Files", "*.*")
            ]
        )

        if not file_paths:
            return

        added_count = 0
        for file_path in file_paths:
            normalized_path = os.path.abspath(file_path)
            filename = os.path.basename(normalized_path)
            track_name = self.normalize_processing_track_name(filename)

            if self.is_already_processed(track_name):
                logging.warning(f"SKIP {filename} - already processed")
                continue

            if any(os.path.abspath(item.get("path", "")) == normalized_path for item in self.file_queue):
                logging.warning(f"SKIP {filename} - already in queue")
                continue

            item_id = f"job_{int(time.time() * 1000)}_{added_count}"
            queue_item = {
                "id": item_id,
                "filename": filename,
                "path": normalized_path,
                "track_name": track_name,
                "status": "pending",
                "stage": "Queued",
                "progress": "Waiting for processing slot",
                "preset": self.processing_profile_var.get().strip() or "Streaming Clean",
                "duration": "-",
                "result": "Pending",
                "timeline": [f"{datetime.now().strftime('%H:%M:%S')}  Queued"],
            }
            self.file_queue.append(queue_item)
            added_count += 1
            logging.info(f"QUEUE {filename}")
            self.root.after(0, lambda item=queue_item: self.add_to_queue_display(item))

        if added_count > 0:
            logging.info(f"TOTAL: {added_count} file(s) added")
            self.update_queue_count()
            self.refresh_dashboard_cards()
        else:
            logging.warning("No new files added (all skipped)")
    
    def add_to_queue_display(self, item):
        """Add an item to the queue treeview."""
        tag = item.get("status", "pending")
        values = (
            item.get("track_name", item.get("filename", "")),
            tag.title(),
            item.get("stage", "-"),
            item.get("progress", "-"),
            item.get("preset", "-"),
            item.get("duration", "-"),
            item.get("result", "-"),
        )
        self.queue_tree.insert("", tk.END, iid=item["id"], values=values, tags=(tag,))

    def get_queue_item(self, item_id):
        """Return queue item by id."""
        for item in self.file_queue:
            if item.get("id") == item_id:
                return item
        return None

    def update_queue_display(self, item_id, status, stage=None, progress=None, result=None, duration=None):
        """Update one queue item in table and model."""
        def update():
            item = self.get_queue_item(item_id)
            if not item:
                return

            item["status"] = status
            if stage is not None:
                item["stage"] = stage
            if progress is not None:
                item["progress"] = progress
            if result is not None:
                item["result"] = result
            if duration is not None:
                item["duration"] = duration

            stamp = datetime.now().strftime("%H:%M:%S")
            timeline_line = (
                f"{stamp}  {item.get('stage', '-')}  |  {item.get('progress', '-')}"
                f"  |  {item.get('status', '').upper()}"
            )
            history = item.setdefault("timeline", [])
            if not history or history[-1] != timeline_line:
                history.append(timeline_line)

            values = (
                item.get("track_name", item.get("filename", "")),
                item.get("status", "-").title(),
                item.get("stage", "-"),
                item.get("progress", "-"),
                item.get("preset", "-"),
                item.get("duration", "-"),
                item.get("result", "-"),
            )
            if self.queue_tree.exists(item_id):
                self.queue_tree.item(item_id, values=values, tags=(status,))

            if self.queue_selected_item_id == item_id:
                self.update_details_drawer(item)

            self.update_queue_count()
            self.refresh_dashboard_cards()

        self.root.after(0, update)

    def on_queue_row_select(self, _event):
        """Handle queue table row selection."""
        selected = self.queue_tree.selection()
        if not selected:
            self.queue_selected_item_id = None
            return
        self.queue_selected_item_id = selected[0]
        item = self.get_queue_item(self.queue_selected_item_id)
        if item:
            self.update_details_drawer(item)

    def update_details_drawer(self, item):
        """Render selected queue item into right-side details drawer."""
        self.detail_track_var.set(item.get("track_name", "-"))
        self.detail_status_var.set(item.get("status", "-").upper())
        self.detail_stage_var.set(item.get("stage", "-"))
        self.detail_preset_var.set(item.get("preset", "-"))
        self.detail_result_var.set(item.get("result", "-"))
        self.detail_path_var.set(item.get("path", "-"))

        self.timeline_text.delete(1.0, tk.END)
        for entry in item.get("timeline", []):
            self.timeline_text.insert(tk.END, entry + "\n")
        self.timeline_text.see(tk.END)

    def retry_selected_queue_item(self):
        """Reset selected queue item back to pending."""
        if not self.queue_selected_item_id:
            return
        item = self.get_queue_item(self.queue_selected_item_id)
        if not item:
            return
        self.update_queue_display(
            item["id"],
            "pending",
            stage="Retry Queued",
            progress="Manual retry requested",
            result="Pending",
            duration="-"
        )
        logging.info(f"Retry queued: {item.get('filename')}")

    def recover_failed_queue_items(self):
        """Reset all failed items to pending."""
        failed = [item for item in self.file_queue if item.get("status") == "failed"]
        if not failed:
            logging.info("No failed queue items to recover.")
            return
        for item in failed:
            self.update_queue_display(
                item["id"],
                "pending",
                stage="Recovered",
                progress="Waiting for retry",
                result="Pending",
                duration="-"
            )
        logging.info(f"Recovered {len(failed)} failed queue item(s).")

    def open_selected_source_path(self):
        """Open source file location for selected queue item."""
        if not self.queue_selected_item_id:
            return
        item = self.get_queue_item(self.queue_selected_item_id)
        if not item:
            return
        path = item.get("path")
        if path and os.path.exists(path):
            os.startfile(os.path.dirname(path))
    
    def clear_queue(self):
        """Clear all pending items from the queue."""
        if self.is_processing:
            self.file_queue = [item for item in self.file_queue if item.get("status") == "processing"]
        else:
            self.file_queue = []
        self.queue_tree.delete(*self.queue_tree.get_children())
        for item in self.file_queue:
            self.add_to_queue_display(item)
        if self.queue_selected_item_id and not self.get_queue_item(self.queue_selected_item_id):
            self.queue_selected_item_id = None
            self.detail_track_var.set("-")
            self.detail_status_var.set("-")
            self.detail_stage_var.set("-")
            self.detail_preset_var.set("-")
            self.detail_result_var.set("-")
            self.detail_path_var.set("-")
            self.timeline_text.delete(1.0, tk.END)
        self.update_queue_count()
        self.refresh_dashboard_cards()
        logging.info("Queue cleared")
    
    def update_queue_count(self):
        """Update the queue count label."""
        pending = sum(1 for item in self.file_queue if item.get("status") == "pending")
        active = sum(1 for item in self.file_queue if item.get("status") == "processing")
        failed = sum(1 for item in self.file_queue if item.get("status") == "failed")
        self.root.after(0, lambda: self.queue_count_label.config(
            text=f"({pending} pending | {active} active | {failed} failed)"))

    def toggle_queue_pause(self):
        """Pause/resume queue progression between tracks."""
        if not self.is_processing:
            return
        self.queue_paused = not self.queue_paused
        self.pause_btn.config(text="Resume Queue" if self.queue_paused else "Pause Queue")
        logging.info("Queue paused." if self.queue_paused else "Queue resumed.")

    def request_stop_queue(self):
        """Request graceful queue stop after current track/stage."""
        if not self.is_processing:
            return
        self.stop_queue_requested = True
        logging.warning("Queue stop requested. Finishing current stage before stop.")
    
    def process_queue(self):
        """Process all pending files in the queue."""
        pending_files = [item for item in self.file_queue if item.get("status") == "pending"]
        
        if not pending_files:
            logging.info("No files in queue to process")
            self.activity_label.config(text="No files in queue")
            return
        
        if self.is_processing:
            logging.warning("Already processing files. Please wait...")
            return
        
        logging.info(f"Starting queue processing: {len(pending_files)} file(s)")
        
        self.process_btn.config(state=tk.DISABLED)
        self.pause_btn.config(state=tk.NORMAL, text="Pause Queue")
        self.stop_queue_btn.config(state=tk.NORMAL)
        self.queue_paused = False
        self.stop_queue_requested = False
        
        threading.Thread(target=self.process_queue_thread, 
                        args=(pending_files,), 
                        daemon=True).start()
    
    def process_queue_thread(self, files_to_process):
        """Process queue files in a separate thread."""
        self.is_processing = True
        logging.info("===== START PROCESSING =====")
        
        try:
            if not self.pipeline:
                self.pipeline = AudioPipeline(self.dirs, self.get_pipeline_options())
            
            for item in files_to_process:
                if self.stop_queue_requested:
                    logging.warning("Queue stop requested. Halting remaining pending items.")
                    break

                while self.queue_paused and not self.stop_queue_requested:
                    time.sleep(0.2)

                if self.stop_queue_requested:
                    break

                filename = item['filename']
                file_path = item['path']
                track_name = item.get('track_name') or self.normalize_processing_track_name(filename)
                item_id = item["id"]
                temp_path = None
                temp_is_copy = False
                
                try:
                    logging.info(f"PROCESS {filename}")
                    self.update_queue_display(item_id, 'processing', stage="Validation", progress="Preparing source file", result="In progress")

                    if self.is_already_processed(track_name):
                        self.update_queue_display(item_id, 'skipped', stage="Validation", progress="Already processed", result="Skipped")
                        logging.warning(f"SKIP {filename} - already processed")
                        continue
                    
                    if not self.wait_for_file_stability(file_path):
                        raise Exception("File is still in use. Please close other apps and try again.")

                    _, ext = os.path.splitext(filename)
                    work_name = f"{track_name}{ext}"
                    temp_path = os.path.join(self.dirs["queue_work"], work_name)
                    if os.path.abspath(file_path) != os.path.abspath(temp_path):
                        self.copy_with_retries(file_path, temp_path)
                        temp_is_copy = True
                    
                    with self.processing_lock:
                        if self.is_already_processed(track_name):
                            self.update_queue_display(item_id, 'skipped', stage="Validation", progress="Already processed", result="Skipped")
                            logging.warning(f"SKIP {filename} - already processed")
                            continue

                        self.process_track_with_progress(temp_path, item)
                    
                    self.update_queue_display(item_id, 'completed', stage="Completed", progress="Finished successfully", result="Output ready")
                    self.files_processed += 1
                    self.root.after(0, lambda: self.files_label.config(
                        text=str(self.files_processed)))
                    if self.pipeline:
                        self.pipeline.record_processed(track_name)
                        if self.is_path_within(self.dirs["input"], file_path):
                            self.pipeline.mark_file_processed(file_path)
                    logging.info(f"DONE {filename}")
                    self.root.after(0, self.refresh_exports_view)
                    
                except Exception as e:
                    self.update_queue_display(
                        item_id,
                        'failed',
                        stage="Failed",
                        progress=f"Error: {str(e)[:60]}",
                        result="Needs review"
                    )
                    logging.error(f"FAIL {filename} - {str(e)[:100]}")
                finally:
                    if temp_is_copy and temp_path and os.path.exists(temp_path):
                        try:
                            os.remove(temp_path)
                        except OSError:
                            pass
                    self.update_queue_count()
                    self.refresh_dashboard_cards()
        
        finally:
            self.is_processing = False
            self.root.after(0, lambda: self.process_btn.config(state=tk.NORMAL))
            self.root.after(0, lambda: self.pause_btn.config(state=tk.DISABLED, text="Pause Queue"))
            self.root.after(0, lambda: self.stop_queue_btn.config(state=tk.DISABLED))
            self.queue_paused = False
            self.stop_queue_requested = False
            logging.info("===== QUEUE DONE =====")
    
    def process_track_with_progress(self, file_path, queue_item):
        """Process a track and update progress in the queue display."""
        filename = queue_item["filename"]
        item_id = queue_item["id"]
        total_start = time.perf_counter()
        self.update_timing_labels(step="-", total="-")
        
        self.update_queue_display(item_id, 'processing', stage="Stem Separation", progress="Demucs in progress")
        stage_start = time.perf_counter()
        track_name = os.path.splitext(os.path.basename(file_path))[0]
        
        stems_folder = self.pipeline.run_demucs(file_path, track_name)
        if not stems_folder:
            raise Exception("Stem separation failed")
        stem_secs = time.perf_counter() - stage_start
        logging.info(f"Stem separation done in {self.format_duration(stem_secs)}")
        self.update_timing_labels(step=f"Stems: {self.format_duration(stem_secs)}")
        
        self.update_queue_display(item_id, 'processing', stage="Auto Mix", progress="Signal chain rendering")
        stage_start = time.perf_counter()
        mixed_file_path = os.path.join(self.dirs["mixed"], f"{track_name}_mix.wav")
        mix_success = self.pipeline.run_automix(stems_folder, mixed_file_path)
        if not mix_success:
            raise Exception("Mixing failed")
        mix_secs = time.perf_counter() - stage_start
        logging.info(f"Mixing done in {self.format_duration(mix_secs)}")
        self.update_timing_labels(step=f"Mix: {self.format_duration(mix_secs)}")
        
        self.update_queue_display(item_id, 'processing', stage="Mastering", progress="Targeting loudness profile")
        stage_start = time.perf_counter()
        final_output_path = os.path.join(self.dirs["output"], f"{track_name}_master.wav")
        master_success = self.pipeline.run_automaster(mixed_file_path, final_output_path)
        if not master_success:
            raise Exception("Mastering failed")

        self.update_queue_display(item_id, 'processing', stage="Finalization", progress="Archiving stems and assets")
        finalize_result = self.pipeline.finalize_track_assets(track_name, stems_folder, final_output_path)
        self.root.after(0, lambda data=finalize_result: self.update_transcription_panel(data))

        master_secs = time.perf_counter() - stage_start
        logging.info(f"Mastering done in {self.format_duration(master_secs)}")
        self.update_timing_labels(step=f"Master: {self.format_duration(master_secs)}")

        total_secs = time.perf_counter() - total_start
        duration_text = self.format_duration(total_secs)
        self.processing_durations.append(total_secs)
        self.update_queue_display(
            item_id,
            'processing',
            stage="Final Checks",
            progress=f"Done ({duration_text})",
            duration=duration_text
        )
        logging.info(f"Total processing time: {self.format_duration(total_secs)}")
        self.update_timing_labels(total=self.format_duration(total_secs))

    def format_duration(self, seconds):
        """Format seconds as a short human-readable string."""
        if seconds < 60:
            return f"{seconds:.1f}s"
        minutes = int(seconds // 60)
        rem = seconds - (minutes * 60)
        return f"{minutes}m {rem:.0f}s"

    def update_timing_labels(self, step=None, total=None):
        """Update timing labels in the status panel."""
        def update():
            if step is not None:
                self.step_time_label.config(text=step)
            if total is not None:
                self.total_time_label.config(text=total)

        self.root.after(0, update)

    def is_already_processed(self, track_name):
        """Check if a track was already processed to avoid duplicates."""
        track_name = self.normalize_processing_track_name(track_name)
        master_path = os.path.join(self.dirs["output"], f"{track_name}_master.wav")
        if os.path.exists(master_path):
            return True

        index_path = os.path.join(self.dirs["logs"], "processed_tracks.json")
        if os.path.exists(index_path):
            try:
                with open(index_path, "r", encoding="utf-8") as handle:
                    data = handle.read().strip()
                if data:
                    processed = set(json.loads(data))
                    return track_name in processed
            except Exception:
                return False

        return False

    def wait_for_file_stability(self, file_path, check_interval=1, stable_count_required=2, max_retries=30):
        """Wait until file size stays constant before processing."""
        last_size = -1
        stable_count = 0

        for _ in range(max_retries):
            try:
                current_size = os.path.getsize(file_path)
            except FileNotFoundError:
                return False

            if current_size == last_size and current_size > 0:
                stable_count += 1
            else:
                stable_count = 0

            if stable_count >= stable_count_required:
                return True

            last_size = current_size
            time.sleep(check_interval)

        return False

    def copy_with_retries(self, src, dest, retries=5, delay=1):
        """Copy a file with retries for transient locks (WinError 32)."""
        last_error = None
        for _ in range(retries):
            try:
                shutil.copy2(src, dest)
                return
            except OSError as e:
                last_error = e
                time.sleep(delay)

        if last_error:
            raise last_error
            
    def update_activity(self, message):
        """Update the current activity label."""
        def update():
            display_message = message
            if " - " in message:
                parts = message.split(" - ", 2)
                if len(parts) == 3:
                    display_message = parts[2]

            self.recent_activity.append(display_message)
            self.session_logs.append(message)
            if hasattr(self, "session_log_text"):
                self.session_log_text.insert(tk.END, message + "\n")
                self.session_log_text.see(tk.END)
            self.refresh_dashboard_cards()

            if "TRANSCRIPT|" in message:
                self.consume_transcript_log_message(message)
                return

            # Extract key activity from message
            if "Separating Stems" in message:
                self.activity_label.config(text="Separating stems...")
            elif "Auto-Mixing" in message:
                self.activity_label.config(text="Mixing tracks...")
            elif "Auto-Mastering" in message:
                self.activity_label.config(text="Mastering audio...")
            elif "SUCCESS" in message:
                self.activity_label.config(text="Track completed!")
                self.files_processed += 1
                self.files_label.config(text=str(self.files_processed))
                self.refresh_dashboard_cards()
            elif "File stability confirmed" in message:
                self.activity_label.config(text="Processing track...")
            elif "QC batch complete" in message:
                self.latest_qc_var.set(display_message)
            elif not self.is_running:
                self.activity_label.config(text="Idle")
        
        self.root.after(0, update)

    def consume_transcript_log_message(self, message):
        """Parse structured transcript logs and update UI panel."""
        try:
            payload = message.split("TRANSCRIPT|", 1)[1]
            parts = payload.split("|")
            parsed = {}
            for part in parts:
                if "=" in part:
                    key, value = part.split("=", 1)
                    parsed[key.strip()] = value.strip()

            transcript = {
                "success": "error" not in parsed,
                "backend": parsed.get("backend") if parsed.get("backend") != "None" else None,
                "model": parsed.get("model") if parsed.get("model") != "None" else None,
                "segment_count": int(parsed.get("segments", "0") or 0),
                "txt_path": parsed.get("txt"),
                "srt_path": parsed.get("srt"),
                "error": parsed.get("error"),
            }

            self.update_transcription_panel({
                "track_name": parsed.get("track", "Unknown"),
                "transcription": transcript,
            })
        except Exception:
            return

    def update_transcription_panel(self, data):
        """Render latest transcription details in automation status panel."""
        if not data:
            return

        track_name = data.get("track_name") or "Unknown"
        transcription = data.get("transcription") or {}

        backend = transcription.get("backend") or "-"
        model = transcription.get("model") or "-"
        segments = transcription.get("segment_count", 0)
        txt_path = transcription.get("txt_path")
        srt_path = transcription.get("srt_path")

        success = bool(transcription.get("success"))
        error = transcription.get("error")

        self.transcription_track_label.config(text=track_name)
        if success:
            self.transcription_info_label.config(
                text=f"Backend: {backend} | Model: {model} | Segments: {segments}",
                foreground="#3be7c4"
            )
        else:
            err_text = error or "Transcription unavailable"
            self.transcription_info_label.config(
                text=f"Backend: {backend} | Model: {model} | Segments: {segments} | {err_text[:80]}",
                foreground="#ffb86b"
            )

        self.last_lyrics_txt_path = txt_path if txt_path and os.path.exists(txt_path) else None
        self.last_lyrics_srt_path = srt_path if srt_path and os.path.exists(srt_path) else None

        self.open_lyrics_txt_btn.config(state=tk.NORMAL if self.last_lyrics_txt_path else tk.DISABLED)
        self.open_lyrics_srt_btn.config(state=tk.NORMAL if self.last_lyrics_srt_path else tk.DISABLED)
        self.refresh_exports_view()
        
    def clear_logs(self):
        """Clear the log display."""
        self.log_text.delete(1.0, tk.END)
        if hasattr(self, "session_log_text"):
            self.session_log_text.delete(1.0, tk.END)
        self.session_logs.clear()
        logging.info("Logs cleared")
        
    def on_closing(self):
        """Handle window close event."""
        self.stop_compare_playback()
        if self.playback_backend_ready and self.playback_backend == "pygame":
            try:
                pygame.mixer.quit()
            except Exception:
                pass
        if self.is_running:
            self.stop_monitoring()
        self.root.destroy()


class GUILogHandler(logging.Handler):
    """Custom logging handler that writes to the GUI text widget."""
    
    def __init__(self, text_widget, activity_callback):
        super().__init__()
        self.text_widget = text_widget
        self.activity_callback = activity_callback
        
    def emit(self, record):
        msg = self.format(record)
        
        def append():
            # Determine tag based on log level
            if record.levelno >= logging.ERROR:
                tag = "ERROR"
            elif record.levelno >= logging.WARNING:
                tag = "WARNING"
            elif "SUCCESS" in msg or "DONE" in msg:
                tag = "SUCCESS"
            else:
                tag = "INFO"
            
            # Insert timestamp
            timestamp = msg.split(" - ")[0]
            rest = " - ".join(msg.split(" - ")[1:])
            try:
                self.text_widget.configure(state=tk.NORMAL)
                self.text_widget.insert(tk.END, timestamp, "TIMESTAMP")
                self.text_widget.insert(tk.END, " - ")
                self.text_widget.insert(tk.END, rest + "\n", tag)
                self.text_widget.see(tk.END)
                self.text_widget.update_idletasks()
            finally:
                self.text_widget.configure(state=tk.NORMAL)

            # Update activity
            self.activity_callback(msg)
        
        # Schedule UI update in main thread
        self.text_widget.after(0, append)


def main():
    root = tk.Tk()
    app = AutoMasterProGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
