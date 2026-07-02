import json
from pathlib import Path

from lib.ffmpeg_util import run_ffprobe


def get_video_duration(video_path: Path) -> float:
    result = run_ffprobe(
        [
            "-v",
            "quiet",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(video_path),
        ],
        check=True,
    )
    data = json.loads(result.stdout.decode("utf-8", errors="replace"))
    duration = float(data.get("format", {}).get("duration", 0) or 0)
    if duration > 0:
        return duration

    longest = 0.0
    for stream in data.get("streams", []):
        stream_duration = float(stream.get("duration", 0) or 0)
        longest = max(longest, stream_duration)
    return longest


def has_audio_track(video_path: Path) -> bool:
    result = run_ffprobe(
        [
            "-v",
            "quiet",
            "-print_format",
            "json",
            "-show_streams",
            str(video_path),
        ],
        check=True,
    )
    data = json.loads(result.stdout.decode("utf-8", errors="replace"))
    return any(stream.get("codec_type") == "audio" for stream in data.get("streams", []))


def format_duration(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    minutes, secs = divmod(total, 60)
    if minutes and secs:
        return f"{minutes} min {secs} sec"
    if minutes:
        return f"{minutes} min"
    return f"{secs} sec"


def estimate_transcription_seconds(duration_seconds: float) -> int:
    """Rough CPU estimate for faster-whisper base on a typical Windows laptop."""
    if duration_seconds <= 0:
        return 30
    overhead = 18
    processing = duration_seconds * 0.35
    return max(20, int(round(overhead + processing)))


def format_estimate(seconds: int) -> str:
    if seconds < 60:
        return f"~{seconds} seconds"
    minutes = max(1, int(round(seconds / 60)))
    return f"~{minutes} minute{'s' if minutes != 1 else ''}"


def get_video_info(video_path: Path) -> dict:
    duration = get_video_duration(video_path)
    estimate_seconds = estimate_transcription_seconds(duration)
    audio = has_audio_track(video_path)

    return {
        "ok": True,
        "duration_seconds": round(duration, 1),
        "duration_label": format_duration(duration),
        "estimate_seconds": estimate_seconds,
        "estimate_label": format_estimate(estimate_seconds),
        "has_audio": audio,
        "size_mb": round(video_path.stat().st_size / (1024 * 1024), 1),
        "filename": video_path.name,
    }