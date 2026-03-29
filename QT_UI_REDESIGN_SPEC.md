# AutoMaster Pro Qt UI Redesign Spec

## 1) Recommended Project Structure

```text
MusicAutomation/
  qt_gui.py
  qt_app/
    app.py
    theme.py
    models.py
    components/
      common.py
      inspector.py
      waveform.py
    pages/
      dashboard_page.py
      queue_page.py
      compare_page.py
      quality_page.py
      release_page.py
      activity_page.py
      settings_page.py
    services/
      backend_adapter.py
```

The legacy backend and processing modules remain in place and are reused through `qt_app/services/backend_adapter.py`.

## 2) Full PySide6 UI Architecture

- `MainWindow` in `qt_app/app.py` is the shell.
- Shell layout uses three major regions:
- left sidebar navigation
- center workspace with top command bar and stacked pages
- right inspector panel for selected track/job
- `QSplitter` provides resizable desktop panes.
- `BackendAdapter` isolates all backend calls and emits UI signals.
- Pages are modular and communicate by signal/slot only.

## 3) Reusable Component Classes

- `MetricCard`: compact KPI card for dashboard/QC/release.
- `SectionHeader`: shared title + subtitle block.
- `StatusBadge`: severity/status capsule.
- `ActionBar`: reusable action row helper.
- `InspectorPanel`: track details, stage timeline, retry/recover/open actions.
- `WaveformCompareWidget`: custom waveform renderer.
- `SpectrumWidget`: custom spectrum delta bar renderer.

## 4) Screen-by-Screen Layout

### Dashboard
- Monitoring/device/session metrics cards.
- Monitored input/output paths.
- Session activity feed.
- QC snapshot and transcript summary.
- Quick actions for Add Tracks, Start Monitoring, Process Queue.

### Processing Queue
- Control row: Add, Start/Stop Monitoring, Process, Pause, Stop Queue, Clear Queue.
- Tool row: search, retry selected, recover failed batch, open source/output.
- Sortable queue table with required columns.
- Empty-state message when queue is empty.
- Right inspector shows stage timeline and recovery actions.

### Compare & Analysis
- Original/processed selectors with browse and auto pair.
- A/B transport controls.
- Delta metric cards for loudness/peak/phase/clipping.
- Waveform and spectrum comparison widgets.

### Quality Control
- PASS/WARN/FAIL summary cards.
- Filterable QC table with LUFS/TP/clipping/phase/mono columns.
- Issue explanation panel for selected track.

### Release Readiness
- Readiness summary cards.
- Delivery asset status table.
- Open output and delivery asset folder actions.

### Session Activity
- Structured log stream.
- Filters for severity, stage, and track.
- Clear and open-log actions.

### Settings & Presets
- Processing profile, Demucs model, device preference.
- Mastering target controls.
- Signal chain macros (tonal shaping, balance, stereo width).
- Transcription and QC thresholds.
- Monitoring autostart and log level.
- Save/reload preset controls.

## 5) Desktop Interaction Patterns

- Single-click sidebar navigation with active-state highlighting.
- Global topbar actions always available.
- Row selection drives inspector details.
- Retry/recover actions from queue and inspector.
- Search/filter patterns on queue/QC/activity pages.
- Resize panels with splitters for operator preference.

## 6) Empty/Error/Loading States

- Queue empty state text: `Awaiting Jobs. Add tracks or start monitoring...`
- Compare validation state: warns when original/processed file is missing.
- QC run status messages emitted per file in status bar.
- Monitoring start failures are logged and surfaced to UI state.
- Processing failures are marked per-track with `Review Recommended`.

## 7) Microcopy System (Professional)

- `Processing Queue`
- `Compare & Analysis`
- `Quality Control`
- `Release Readiness`
- `Session Activity`
- `Processing Profile`
- `Stage Status`
- `Output Integrity`
- `Delivery Assets`
- `Monitoring Active`
- `Awaiting Jobs`
- `Review Recommended`
- `Retry Stage`
- `Open Output Folder`

## 8) Dark Theme System

Theme is centralized in `qt_app/theme.py`.

- Deep graphite/navy background layers.
- High-contrast text hierarchy.
- Restrained cyan accent.
- Severity colors for PASS/WARN/FAIL and stage badges.
- Unified styling for cards, tables, inputs, buttons, sidebar, topbar, and inspector.

## 9) Animation/Transition Direction

- Subtle page transition animation when switching stacked pages.
- Hover/pressed visual transitions from stylesheet state rules.
- Progressive queue/progress status updates via signal emissions.
- Expandable technical panels can be added using the existing split/inspector model.

## 10) Backend Integration Contract

`BackendAdapter` preserves current processing workflow and directory structure.

- Uses existing `AudioPipeline` stages in order:
- stem separation
- auto mix
- auto master
- transcript asset finalize
- Keeps current monitored/input/output folder model.
- Preserves queue lock behavior and stop/pause semantics.
- Uses existing QC analysis (`quality_check.analyze_audio_quality`).
- Preserves logging and timing via Python logging + session event stream.
- Provides mapping layer methods used by UI:
- queue management
- monitoring start/stop
- retry/recover
- compare analysis
- QC batch
- release summary
- playback controls
- settings load/save/reload

## Implementation Notes

- Launch with `run_gui.bat` (now prefers `venv\Scripts\python.exe`).
- Qt entrypoint is `qt_gui.py`.
- Legacy Tkinter UI remains available as fallback (`gui.py`) if Qt launch fails.
