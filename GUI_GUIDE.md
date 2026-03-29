# 🎨 AutoMaster Pro GUI - User Guide

## 🚀 Getting Started

### Launch the Application
- **Method 1**: Double-click `run_gui.bat` (easiest)
- **Method 2**: Run `python gui.py` in terminal

## 📺 Interface Overview

```
╔════════════════════════════════════════════════════════════╗
║  🎵 AutoMaster Pro - Automated Music Processing          ║
╠════════════════════════════════════════════════════════════╣
║  📁 DIRECTORIES                                            ║
║  ┌──────────────────────────────────────────────────────┐  ║
║  │ Input Folder:  [Path]                    [📂 Open]  │  ║
║  │ Output Folder: [Path]                    [📂 Open]  │  ║
║  │ Stems Folder:  [Path]                    [📂 Open]  │  ║
║  │ Mixed Folder:  [Path]                    [📂 Open]  │  ║
║  └──────────────────────────────────────────────────────┘  ║
╠════════════════════════════════════════════════════════════╣
║  📊 STATUS                                                 ║
║  ┌──────────────────────────────────────────────────────┐  ║
║  │ Monitor Status:    ● Running / ● Stopped            │  ║
║  │ Current Activity:  Processing track...              │  ║
║  │ Files Processed:   5                                │  ║
║  └──────────────────────────────────────────────────────┘  ║
╠════════════════════════════════════════════════════════════╣
║  🎛️ CONTROLS                                               ║
║  ┌──────────────────────────────────────────────────────┐  ║
║  │  [▶ Start Monitoring] [⏹ Stop Monitoring]          │  ║
║  │  [📎 Add File Manually] [🗑 Clear Logs]             │  ║
║  └──────────────────────────────────────────────────────┘  ║
╠════════════════════════════════════════════════════════════╣
║  📝 ACTIVITY LOG                                           ║
║  ┌──────────────────────────────────────────────────────┐  ║
║  │ 14:23:45 - INFO - AutoMaster Pro Started           │  ║
║  │ 14:24:12 - INFO - New file detected: track.wav     │  ║
║  │ 14:24:15 - INFO - Separating Stems (Demucs)...     │  ║
║  │ 14:26:30 - INFO - Auto-Mixing (Pedalboard)...      │  ║
║  │ 14:27:15 - INFO - Auto-Mastering...                │  ║
║  │ 14:28:00 - SUCCESS - Track completed!              │  ║
║  └──────────────────────────────────────────────────────┘  ║
╚════════════════════════════════════════════════════════════╝
```

## 🎯 Step-by-Step Workflow

### Automatic Mode (Monitor Folder)

1. **Start Monitoring**
   - Click the green **"▶ Start Monitoring"** button
   - Status indicator changes to **● Running** (green)

2. **Add Files**
   - Open File Explorer
   - Navigate to `1_Raw_Input` folder (click **📂 Open** button)
   - Drag & drop or copy your audio files into this folder

3. **Watch Progress**
   - Files are automatically detected
   - Activity log shows real-time progress:
     - 🔵 **Blue**: Info messages (file detected, stages starting)
     - 🟢 **Green**: Success messages (stages completed)
     - 🟡 **Yellow**: Warnings
     - 🔴 **Red**: Errors
   - Current Activity shows: "Separating stems..." → "Mixing tracks..." → "Mastering audio..." → "Track completed!"

4. **Get Results**
   - Click **📂 Open** next to Output Folder
   - Find your `*_master.wav` file
   - Ready for DistroKid upload!

5. **Stop When Done**
   - Click red **"⏹ Stop Monitoring"** button
   - Status changes to **● Stopped** (red)

### Manual Mode (One-Time Processing)

1. **Don't Start Monitoring** (leave it stopped)

2. **Add File Manually**
   - Click **"📎 Add File Manually"** button
   - Browse and select your audio file
   - File is copied to Input folder and processed immediately

3. **Watch Progress**
   - Activity log shows processing stages
   - No need to start monitoring for one-time use

4. **Get Results**
   - Check `4_DistroKid_Ready` folder for finished track

## 🎨 Interface Elements Explained

### Directory Panel
- **Input Folder**: Where you drop raw audio files
- **Output Folder**: Where finished, DistroKid-ready tracks appear
- **Stems Folder**: Where separated instrument tracks are stored
- **Mixed Folder**: Where unmastered mixes are saved
- **📂 Open Buttons**: Quick access to open any folder in File Explorer

### Status Panel
- **Monitor Status**: Shows if file monitoring is active
  - **● Running** (green): Actively watching for new files
  - **● Stopped** (red): Not monitoring
- **Current Activity**: Shows what the system is currently doing
- **Files Processed**: Total count of successfully completed tracks

### Control Buttons
- **▶ Start Monitoring** (green): Begin watching Input folder for new files
- **⏹ Stop Monitoring** (red): Stop watching for files
- **📎 Add File Manually** (blue): Select a file to process immediately
- **🗑 Clear Logs** (blue): Clear the activity log (doesn't delete files)

### Activity Log
- **Color-Coded Messages**:
  - **Gray timestamp**: Time each event occurred
  - **Green text**: Successful operations and completions
  - **Blue text**: Informational messages
  - **Yellow text**: Warnings (non-critical issues)
  - **Red text**: Errors (critical issues)
- **Auto-Scrolling**: Automatically scrolls to show latest messages
- **Full History**: Shows all events since app started

## 💡 Tips & Best Practices

### For Best Results
1. **Use WAV or FLAC** files for highest quality
2. **Let files finish uploading** before processing (system waits for stability)
3. **Keep monitoring running** if processing multiple files
4. **Check the log** if something seems wrong

### Understanding Processing Time
- **Small tracks** (3-5 min): ~5-10 minutes processing
- **Medium tracks** (5-10 min): ~10-15 minutes processing
- **Long tracks** (10+ min): ~20-30+ minutes processing

Main bottleneck is **Stem Separation** (Demucs AI model)

### Troubleshooting
- **Track not processing?**
  - Check that monitoring is started (● Running)
  - Verify file format is supported (.wav, .mp3, .aiff, .flac)
  - Look for red error messages in activity log

- **Processing failed?**
  - Failed files move to `1_Raw_Input/_ERROR/`
  - Check activity log for error details
  - Common causes: corrupted files, unsupported formats

- **Can't find output file?**
  - Click **📂 Open** next to Output Folder
  - Look for files ending in `_master.wav`
  - Check if processing completed (watch activity log)

- **App frozen?**
  - Processing is CPU-intensive and may appear frozen
  - Check activity log - if messages still appearing, it's working
  - Be patient, especially during stem separation

### Keyboard Shortcuts
- **Close App**: Click X or Alt+F4
- **Copy from Log**: Select text, Ctrl+C
- **Scroll Log**: Mouse wheel or scrollbar

## 🎵 Output File Details

Your mastered files are named: `[original_name]_master.wav`

**Specifications**:
- **Loudness**: -14 LUFS (Spotify, Apple Music, DistroKid standard)
- **True Peak**: -1.0 dB (prevents clipping/distortion)
- **Format**: WAV 16-bit PCM
- **Sample Rate**: Same as input file
- **Quality**: Professional, distribution-ready

## 🚨 Common Errors & Solutions

| Error Message | Cause | Solution |
|--------------|-------|----------|
| "Import could not be resolved" | Missing packages | Already handled by setup |
| "Demucs Failed" | Audio file corrupted | Try different file |
| "Missing stem" | Separation incomplete | Check source file quality |
| "Mixing Error" | Processing issue | Check logs for details |
| "Mastering Failed" | FFmpeg issue | Verify FFmpeg installed |

## 📞 Need Help?

1. **Check the Activity Log** - Most issues show error messages
2. **Check `Logs/automaster.log`** - Full detailed logs
3. **Review README.md** - Full technical documentation
4. **Verify Requirements** - FFmpeg installed, Python packages present

---

**Enjoy your automated music production workflow!** 🎵🎸🎹
