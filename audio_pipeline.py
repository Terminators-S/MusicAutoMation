import os
import time
import json
import shutil
import subprocess
import logging
import sys
import soundfile as sf
import numpy as np
from pedalboard import Pedalboard, Compressor, HighpassFilter, Reverb, Gain
from transcription import transcribe_audio_to_text_and_srt

class AudioPipeline:
    def __init__(self, dirs, options=None):
        self.dirs = dirs
        self.options = options or {}

        # Runtime processing profile
        self.demucs_model = str(self.options.get("demucs_model", "htdemucs_ft"))
        self.master_target_lufs = self._safe_float(self.options.get("master_lufs"), -14.0)
        self.master_true_peak = self._safe_float(self.options.get("master_true_peak"), -1.0)
        self.transcription_enabled = bool(self.options.get("transcription_enabled", True))
        self.transcription_model = str(self.options.get("transcription_model", "large-v3"))
        self.device_pref = str(self.options.get("device_pref", "Auto")).strip().lower()
        self.tone_macro = self._safe_int(self.options.get("tone_macro"), 0)
        self.balance_macro = self._safe_int(self.options.get("balance_macro"), 0)
        self.width_macro = self._safe_int(self.options.get("width_macro"), 0)

        self.processed_index_path = os.path.join(self.dirs["logs"], "processed_tracks.json")
        self.processed_tracks = self.load_processed_index()
        
        # Auto-detect GPU
        self.device = self.detect_device()
        logging.info(f"Using device: {self.device.upper()}")

    def _safe_float(self, value, default):
        try:
            return float(value)
        except Exception:
            return default

    def _safe_int(self, value, default):
        try:
            return int(value)
        except Exception:
            return default
    
    def detect_device(self):
        """Detect if CUDA GPU is available."""
        if self.device_pref == "cpu":
            logging.info("Device preference forced to CPU.")
            return "cpu"

        try:
            import torch
            if torch.cuda.is_available():
                gpu_name = torch.cuda.get_device_name(0)
                logging.info(f"GPU detected: {gpu_name}")
                return "cuda"
            if self.device_pref == "cuda":
                logging.warning("CUDA preferred but no CUDA device was detected. Falling back to CPU.")
        except Exception:
            if self.device_pref == "cuda":
                logging.warning("CUDA preferred but torch CUDA checks failed. Falling back to CPU.")
        
        logging.info("Using CPU (GPU unavailable)")
        return "cpu"

    def process_track(self, input_path):
        """Orchestrates the full pipeline for a single track."""
        filename = os.path.basename(input_path)
        track_name = os.path.splitext(filename)[0]

        if self.is_already_processed(track_name):
            logging.warning(f"Skipped already processed: {track_name}")
            self.mark_file_skipped(input_path)
            return
        
        logging.info(f"--- Processing: {track_name} ---")

        # Step 1: Stem Separation
        stems_folder = self.run_demucs(input_path, track_name)
        if not stems_folder:
            self.handle_error(input_path)
            return

        # Step 2: Auto-Mixing
        mixed_file_path = os.path.join(self.dirs["mixed"], f"{track_name}_mix.wav")
        mix_success = self.run_automix(stems_folder, mixed_file_path)
        if not mix_success:
            self.handle_error(input_path)
            return

        # Step 3: Auto-Mastering
        final_output_path = os.path.join(self.dirs["output"], f"{track_name}_master.wav")
        master_success = self.run_automaster(mixed_file_path, final_output_path)
        
        if master_success:
            self.finalize_track_assets(track_name, stems_folder, final_output_path)
            logging.info(f"SUCCESS: Track completed -> {final_output_path}")
            self.mark_file_processed(input_path)
            self.record_processed(track_name)
        else:
            self.handle_error(input_path)

    def finalize_track_assets(self, track_name, stems_folder, final_output_path):
        """Archive separated stems and generate lyrics/subtitles."""
        result = {
            "track_name": track_name,
            "archive_path": None,
            "transcription": None,
        }

        try:
            archived_path = self.archive_stems(track_name, stems_folder)
            if archived_path:
                logging.info(f"Stems archived: {archived_path}")
                result["archive_path"] = archived_path
        except Exception as exc:
            logging.warning(f"Stem archive failed for {track_name}: {exc}")

        try:
            source_for_transcription = os.path.join(stems_folder, "vocals.wav")
            if not os.path.exists(source_for_transcription):
                source_for_transcription = final_output_path

            if not self.transcription_enabled:
                result["transcription"] = {
                    "success": False,
                    "backend": None,
                    "model": self.transcription_model,
                    "segment_count": 0,
                    "txt_path": None,
                    "srt_path": None,
                    "error": "Transcription disabled in settings.",
                }
                return result

            transcript = transcribe_audio_to_text_and_srt(
                audio_path=source_for_transcription,
                output_dir=self.dirs.get("lyrics", self.dirs["output"]),
                track_name=track_name,
                model_size=self.transcription_model,
            )
            result["transcription"] = transcript

            if transcript.get("success"):
                logging.info(
                    f"Lyrics/Subtitles generated ({transcript.get('backend')}:{transcript.get('model')}): "
                    f"{transcript.get('txt_path')} | {transcript.get('srt_path')}"
                )
                logging.info(
                    "TRANSCRIPT|"
                    f"track={track_name}|"
                    f"backend={transcript.get('backend')}|"
                    f"model={transcript.get('model')}|"
                    f"segments={transcript.get('segment_count')}|"
                    f"txt={transcript.get('txt_path')}|"
                    f"srt={transcript.get('srt_path')}"
                )
            else:
                logging.warning(f"Transcription not generated for {track_name}: {transcript.get('error')}")
                logging.warning(
                    "TRANSCRIPT|"
                    f"track={track_name}|"
                    f"backend={transcript.get('backend')}|"
                    f"model={transcript.get('model')}|"
                    f"segments={transcript.get('segment_count')}|"
                    f"error={transcript.get('error')}"
                )
        except Exception as exc:
            logging.warning(f"Transcription step failed for {track_name}: {exc}")
            result["transcription"] = {
                "success": False,
                "backend": None,
                "model": None,
                "segment_count": 0,
                "txt_path": None,
                "srt_path": None,
                "error": str(exc),
            }

        return result

    def archive_stems(self, track_name, stems_folder):
        """Copy stems to a dedicated archive folder for long-term reuse."""
        archive_root = self.dirs.get("stems_archive")
        if not archive_root:
            return None

        if not stems_folder or not os.path.exists(stems_folder):
            return None

        os.makedirs(archive_root, exist_ok=True)
        destination = os.path.join(archive_root, track_name)

        if os.path.exists(destination):
            suffix = 1
            while True:
                candidate = os.path.join(archive_root, f"{track_name}_{suffix}")
                if not os.path.exists(candidate):
                    destination = candidate
                    break
                suffix += 1

        shutil.copytree(stems_folder, destination)
        return destination

    def load_processed_index(self):
        """Load processed track names from disk."""
        if not os.path.exists(self.processed_index_path):
            return set()

        try:
            with open(self.processed_index_path, "r", encoding="utf-8") as handle:
                data = handle.read().strip()
            if not data:
                return set()
            return set(json.loads(data))
        except Exception:
            return set()

    def save_processed_index(self):
        """Persist processed track names to disk."""
        try:
            with open(self.processed_index_path, "w", encoding="utf-8") as handle:
                json.dump(sorted(self.processed_tracks), handle, ensure_ascii=True)
        except Exception:
            pass

    def is_already_processed(self, track_name):
        """Check if a track name is already processed."""
        master_path = os.path.join(self.dirs["output"], f"{track_name}_master.wav")
        if os.path.exists(master_path):
            return True
        return track_name in self.processed_tracks

    def record_processed(self, track_name):
        """Record a processed track name."""
        self.processed_tracks.add(track_name)
        self.save_processed_index()

    def mark_file_processed(self, input_path):
        """Rename a processed input file to avoid reprocessing."""
        if not input_path:
            return

        if not os.path.exists(input_path):
            return

        base, ext = os.path.splitext(input_path)
        if base.endswith("__PROCESSED") or base.endswith("__SKIPPED"):
            return

        new_path = f"{base}__PROCESSED{ext}"
        if os.path.exists(new_path):
            suffix = 1
            while True:
                candidate = f"{base}__PROCESSED_{suffix}{ext}"
                if not os.path.exists(candidate):
                    new_path = candidate
                    break
                suffix += 1

        last_error = None
        for _ in range(5):
            try:
                os.replace(input_path, new_path)
                logging.info(f"Input renamed: {new_path}")
                return
            except OSError as e:
                last_error = e
                time.sleep(1)

        if last_error:
            logging.warning(f"Could not rename input file: {last_error}")

    def mark_file_skipped(self, input_path):
        """Rename a skipped input file to avoid reprocessing."""
        if not input_path:
            return

        if not os.path.exists(input_path):
            return

        base, ext = os.path.splitext(input_path)
        if base.endswith("__SKIPPED") or base.endswith("__PROCESSED"):
            return

        new_path = f"{base}__SKIPPED{ext}"
        if os.path.exists(new_path):
            suffix = 1
            while True:
                candidate = f"{base}__SKIPPED_{suffix}{ext}"
                if not os.path.exists(candidate):
                    new_path = candidate
                    break
                suffix += 1

        last_error = None
        for _ in range(5):
            try:
                os.replace(input_path, new_path)
                logging.info(f"Input renamed (skipped): {new_path}")
                return
            except OSError as e:
                last_error = e
                time.sleep(1)

        if last_error:
            logging.warning(f"Could not rename skipped file: {last_error}")

    def run_demucs(self, input_path, track_name):
        """Runs Demucs via subprocess with auto GPU detection."""
        logging.info("Step 1: Separating Stems (Demucs)...")
        
        cmd = [
            sys.executable, "-m", "demucs.separate",
            "-n", self.demucs_model,
            "-d", self.device,  # Use detected device (cuda or cpu)
            "--float32",  # Force WAV output to avoid torchcodec dependency
            input_path,
            "-o", self.dirs["stems"]
        ]

        try:
            subprocess.run(cmd, check=True, capture_output=True, text=True)
            # Demucs output structure: output_dir/model_name/track_name/
            expected_path = os.path.join(self.dirs["stems"], self.demucs_model, track_name)
            
            if os.path.exists(expected_path):
                return expected_path
            else:
                logging.error(f"Demucs finished but output folder not found: {expected_path}")
                return None

        except subprocess.CalledProcessError as e:
            logging.error(f"Demucs Failed: {e.stderr}")
            return None
        except Exception as e:
            logging.error(f"Demucs Unexpected Error: {e}")
            return None

    def run_automix(self, stems_folder, output_path):
        """Reads stems, applies DSP, and exports mix."""
        logging.info("Step 2: Auto-Mixing (Pedalboard)...")
        
        try:
            # Define stem paths
            stems = {
                "vocals": os.path.join(stems_folder, "vocals.wav"),
                "drums": os.path.join(stems_folder, "drums.wav"),
                "bass": os.path.join(stems_folder, "bass.wav"),
                "other": os.path.join(stems_folder, "other.wav")
            }

            # Check if all stems exist
            for name, path in stems.items():
                if not os.path.exists(path):
                    logging.error(f"Missing stem: {name} at {path}")
                    return False

            # Load Audio
            # Note: Assuming all stems have same sample rate and length (Demucs guarantees this)
            # Pedalboard expects (channels, samples), but soundfile returns (samples, channels).
            # We must transpose (.T) the arrays and use float32 for compatibility.
            vocals, sr = sf.read(stems["vocals"], dtype="float32")
            drums, _ = sf.read(stems["drums"], dtype="float32")
            bass, _ = sf.read(stems["bass"], dtype="float32")
            other, _ = sf.read(stems["other"], dtype="float32")
            
            vocals, drums, bass, other = vocals.T, drums.T, bass.T, other.T

            # --- DSP Chains ---
            
            # Vocals: HPF to clean mud, Light Reverb
            vocal_chain = Pedalboard([
                HighpassFilter(cutoff_frequency_hz=100),
                Reverb(room_size=0.2, wet_level=0.2, dry_level=0.8)
            ])
            vocals_processed = vocal_chain(vocals, sr)

            # Bass: Compression to glue low end
            bass_chain = Pedalboard([
                Compressor(threshold_db=-15, ratio=3, attack_ms=10, release_ms=100)
            ])
            bass_processed = bass_chain(bass, sr)

            # Lightweight macro controls from UI profile panel.
            tone_gain = max(0.6, 1.0 + (self.tone_macro * 0.03))
            balance_offset = self.balance_macro * 0.03
            vocals_processed = vocals_processed * max(0.6, 1.0 + balance_offset)
            bass_processed = bass_processed * max(0.6, 1.0 - balance_offset)
            other = other * tone_gain

            if vocals_processed.ndim == 2 and vocals_processed.shape[0] >= 2 and self.width_macro != 0:
                width_scale = max(0.6, 1.0 + (self.width_macro * 0.04))
                mid = (vocals_processed[0] + vocals_processed[1]) * 0.5
                side = (vocals_processed[0] - vocals_processed[1]) * 0.5 * width_scale
                vocals_processed = np.vstack((mid + side, mid - side))

            # Drums & Other: Kept mostly dry, just ensuring array shape matches for summing
            # (Pedalboard returns float32 numpy arrays)
            
            # Summing (Mixing)
            # Ensure we don't clip immediately, though mastering handles levels later.
            final_mix = vocals_processed + bass_processed + drums + other

            # Write to disk
            sf.write(output_path, final_mix.T, sr)
            logging.info(f"Mix exported to: {output_path}")
            return True

        except Exception as e:
            logging.error(f"Mixing Error: {e}")
            return False

    def run_automaster(self, input_mix, output_path):
        """Runs ffmpeg-normalize for DistroKid standards."""
        logging.info("Step 3: Auto-Mastering (ffmpeg-normalize)...")

        cmd = [
            "ffmpeg-normalize", input_mix,
            "-nt", "ebu",       # EBU R128 normalization
            "-t", f"{self.master_target_lufs}",     # Target LUFS
            "-tp", f"{self.master_true_peak}",      # True Peak target dBTP
            "-c:a", "pcm_s16le",# Codec: WAV 16-bit
            "-o", output_path,
            "-f"                # Force overwrite
        ]

        try:
            subprocess.run(cmd, check=True, capture_output=True, text=True)
            return True
        except subprocess.CalledProcessError as e:
            logging.error(f"Mastering Failed: {e.stderr}")
            return False

    def handle_error(self, input_path):
        """Moves the raw input file to the error folder."""
        filename = os.path.basename(input_path)
        dest = os.path.join(self.dirs["errors"], filename)
        last_error = None
        for _ in range(5):
            try:
                shutil.move(input_path, dest)
                logging.warning(f"File moved to ERROR folder: {dest}")
                return
            except Exception as e:
                last_error = e
                time.sleep(1)

        if last_error:
            logging.error(f"Could not move file to error folder: {last_error}")
