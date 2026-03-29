import os
import logging
from threading import Lock

_MODEL_CACHE = {}
_MODEL_LOCK = Lock()
_DEPENDENCY_WARNING_EMITTED = False


def _format_srt_timestamp(seconds):
    total_ms = int(max(0.0, float(seconds)) * 1000)
    hours = total_ms // 3600000
    minutes = (total_ms % 3600000) // 60000
    secs = (total_ms % 60000) // 1000
    millis = total_ms % 1000
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def _load_faster_whisper_model(model_size):
    from faster_whisper import WhisperModel
    cache_key = ("faster-whisper", model_size)
    with _MODEL_LOCK:
        if cache_key in _MODEL_CACHE:
            return _MODEL_CACHE[cache_key]
        model = WhisperModel(model_size, device="auto", compute_type="auto")
        _MODEL_CACHE[cache_key] = model
        return model


def _load_openai_whisper_model(model_size):
    import whisper
    cache_key = ("openai-whisper", model_size)
    with _MODEL_LOCK:
        if cache_key in _MODEL_CACHE:
            return _MODEL_CACHE[cache_key]
        model = whisper.load_model(model_size)
        _MODEL_CACHE[cache_key] = model
        return model


def _transcribe_with_faster_whisper(audio_path, model_size, language=None):
    model = _load_faster_whisper_model(model_size)
    segments, info = model.transcribe(
        audio_path,
        language=None if not language or language == "auto" else language,
        vad_filter=True,
        beam_size=8,
        best_of=5,
        temperature=0.0,
    )

    normalized_segments = []
    for segment in segments:
        text = (segment.text or "").strip()
        if not text:
            continue
        normalized_segments.append({
            "start": float(segment.start),
            "end": float(segment.end),
            "text": text,
        })

    return normalized_segments, "faster-whisper"


def _transcribe_with_openai_whisper(audio_path, model_size, language=None):
    model = _load_openai_whisper_model(model_size)
    result = model.transcribe(
        audio_path,
        language=None if not language or language == "auto" else language,
        task="transcribe",
        fp16=False,
        temperature=0.0,
        best_of=5,
        beam_size=8,
    )

    normalized_segments = []
    for segment in result.get("segments", []):
        text = (segment.get("text") or "").strip()
        if not text:
            continue
        normalized_segments.append({
            "start": float(segment.get("start", 0.0)),
            "end": float(segment.get("end", 0.0)),
            "text": text,
        })

    return normalized_segments, "openai-whisper"


def transcribe_audio_to_text_and_srt(audio_path, output_dir, track_name=None, language="auto", model_size=None):
    """Transcribe audio into lyric text and SRT subtitle files.

    Returns a dictionary with keys:
    - success (bool)
    - txt_path (str | None)
    - srt_path (str | None)
    - backend (str | None)
    - model (str)
    - error (str | None)
    - segment_count (int)
    """
    if not os.path.exists(audio_path):
        return {
            "success": False,
            "txt_path": None,
            "srt_path": None,
            "backend": None,
            "model": model_size or "large-v3",
            "error": f"Audio file not found: {audio_path}",
            "segment_count": 0,
        }

    os.makedirs(output_dir, exist_ok=True)
    name = track_name or os.path.splitext(os.path.basename(audio_path))[0]
    model_size = model_size or os.getenv("AUTOMASTER_TRANSCRIBE_MODEL", "large-v3")

    transcribe_errors = []
    segments = None
    backend = None

    try:
        segments, backend = _transcribe_with_faster_whisper(audio_path, model_size, language=language)
    except Exception as exc:
        transcribe_errors.append(f"faster-whisper: {exc}")

    if segments is None:
        fallback_model = "large" if model_size == "large-v3" else model_size
        try:
            segments, backend = _transcribe_with_openai_whisper(audio_path, fallback_model, language=language)
            model_size = fallback_model
        except Exception as exc:
            transcribe_errors.append(f"openai-whisper: {exc}")

    if segments is None:
        message = " | ".join(transcribe_errors) if transcribe_errors else "No whisper backend available"

        guidance = (
            "Install one backend: `pip install faster-whisper` "
            "or `pip install openai-whisper`"
        )

        global _DEPENDENCY_WARNING_EMITTED
        if not _DEPENDENCY_WARNING_EMITTED:
            logging.warning(f"Transcription skipped: {message}")
            logging.warning(guidance)
            _DEPENDENCY_WARNING_EMITTED = True

        return {
            "success": False,
            "txt_path": None,
            "srt_path": None,
            "backend": None,
            "model": model_size,
            "error": f"{message}. {guidance}",
            "segment_count": 0,
        }

    if not segments:
        return {
            "success": False,
            "txt_path": None,
            "srt_path": None,
            "backend": backend,
            "model": model_size,
            "error": "No speech/lyrics segments detected.",
            "segment_count": 0,
        }

    txt_path = os.path.join(output_dir, f"{name}_lyrics.txt")
    srt_path = os.path.join(output_dir, f"{name}_subtitles.srt")

    with open(txt_path, "w", encoding="utf-8") as txt_file:
        for segment in segments:
            txt_file.write(segment["text"] + "\n")

    with open(srt_path, "w", encoding="utf-8") as srt_file:
        for idx, segment in enumerate(segments, start=1):
            start = _format_srt_timestamp(segment["start"])
            end = _format_srt_timestamp(segment["end"])
            srt_file.write(f"{idx}\n")
            srt_file.write(f"{start} --> {end}\n")
            srt_file.write(segment["text"] + "\n\n")

    return {
        "success": True,
        "txt_path": txt_path,
        "srt_path": srt_path,
        "backend": backend,
        "model": model_size,
        "error": None,
        "segment_count": len(segments),
    }
