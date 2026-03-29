import json
import os
import re
import subprocess
import numpy as np
import soundfile as sf


def _safe_db(value, floor=1e-12):
    return 20.0 * np.log10(max(float(value), floor))


def _extract_loudnorm_json(stderr_text):
    match = re.search(r"\{\s*\"input_i\".*?\}", stderr_text, re.DOTALL)
    if not match:
        return None

    try:
        return json.loads(match.group(0))
    except Exception:
        return None


def analyze_audio_quality(file_path):
    if not os.path.exists(file_path):
        raise FileNotFoundError(file_path)

    audio, sample_rate = sf.read(file_path, dtype="float32", always_2d=True)
    channels = audio.shape[1]

    abs_peak = float(np.max(np.abs(audio)))
    peak_dbfs = float(_safe_db(abs_peak))

    rms = float(np.sqrt(np.mean(np.square(audio))))
    rms_dbfs = float(_safe_db(rms))

    clip_threshold = 0.999
    clipped_samples = int(np.sum(np.abs(audio) >= clip_threshold))
    total_samples = int(audio.size)
    clipped_percent = float((clipped_samples / total_samples) * 100.0) if total_samples else 0.0

    phase_correlation = None
    mono_fold_loss_db = None
    if channels >= 2:
        left = audio[:, 0]
        right = audio[:, 1]
        left_std = float(np.std(left))
        right_std = float(np.std(right))

        if left_std > 0 and right_std > 0:
            phase_correlation = float(np.corrcoef(left, right)[0, 1])
        else:
            phase_correlation = 1.0

        stereo_energy = float((np.mean(np.square(left)) + np.mean(np.square(right))) / 2.0)
        mono = (left + right) / 2.0
        mono_energy = float(np.mean(np.square(mono)))
        mono_fold_loss_db = float(10.0 * np.log10(max(mono_energy, 1e-12) / max(stereo_energy, 1e-12)))

    loudness = {
        "input_i": None,
        "input_tp": None,
        "input_lra": None,
        "input_thresh": None,
        "analysis_available": False,
        "analysis_error": None,
    }

    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-i",
        file_path,
        "-af",
        "loudnorm=I=-14:TP=-1:LRA=11:print_format=json",
        "-f",
        "null",
        "-",
    ]

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        loudnorm_data = _extract_loudnorm_json(result.stderr)
        if loudnorm_data:
            loudness["input_i"] = float(loudnorm_data.get("input_i", 0.0))
            loudness["input_tp"] = float(loudnorm_data.get("input_tp", 0.0))
            loudness["input_lra"] = float(loudnorm_data.get("input_lra", 0.0))
            loudness["input_thresh"] = float(loudnorm_data.get("input_thresh", 0.0))
            loudness["analysis_available"] = True
        else:
            loudness["analysis_error"] = "Could not parse loudness analysis output from ffmpeg."
    except FileNotFoundError:
        loudness["analysis_error"] = "ffmpeg not found in PATH. Install ffmpeg to enable LUFS/true-peak checks."
    except subprocess.CalledProcessError as exc:
        stderr_msg = (exc.stderr or "").strip()
        loudness["analysis_error"] = f"ffmpeg loudness analysis failed: {stderr_msg[:300]}"

    issues = []

    if clipped_percent > 0.0:
        issues.append(("FAIL", f"Clipping detected ({clipped_percent:.4f}% samples at or above full scale)."))

    if loudness["analysis_available"]:
        input_i = loudness["input_i"]
        input_tp = loudness["input_tp"]

        if input_tp is not None and input_tp > -1.0:
            issues.append(("FAIL", f"True peak is too high ({input_tp:.2f} dBTP, target <= -1.0 dBTP)."))

        if input_i is not None and (input_i < -16.0 or input_i > -8.0):
            issues.append(("WARN", f"Integrated loudness is outside typical streaming range ({input_i:.2f} LUFS)."))

    if phase_correlation is not None:
        if phase_correlation < 0.0:
            issues.append(("FAIL", f"Negative stereo phase correlation ({phase_correlation:.2f}) indicates mono-cancel risk."))
        elif phase_correlation < 0.3:
            issues.append(("WARN", f"Low stereo phase correlation ({phase_correlation:.2f}). Check mono compatibility."))

    if mono_fold_loss_db is not None and mono_fold_loss_db < -2.0:
        issues.append(("WARN", f"Mono fold-down loses {abs(mono_fold_loss_db):.2f} dB. Stereo content may collapse in mono."))

    status = "PASS"
    if any(level == "FAIL" for level, _ in issues):
        status = "FAIL"
    elif issues:
        status = "WARN"

    if not issues:
        issues.append(("PASS", "No major quality issues detected by automated checks."))

    return {
        "file_path": file_path,
        "sample_rate": int(sample_rate),
        "channels": int(channels),
        "peak_dbfs": peak_dbfs,
        "rms_dbfs": rms_dbfs,
        "clipped_samples": clipped_samples,
        "clipped_percent": clipped_percent,
        "phase_correlation": phase_correlation,
        "mono_fold_loss_db": mono_fold_loss_db,
        "loudness": loudness,
        "status": status,
        "issues": issues,
    }
