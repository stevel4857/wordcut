from pathlib import Path

from lib.ffmpeg_util import ffmpeg_env, run_subprocess
from lib.paths import bundled_ffmpeg_dir
from lib.task_manager import TaskManager


def download_video(url: str, output_dir: Path, task_manager: TaskManager | None = None) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    template = str(output_dir / "%(title).80B-%(id)s.%(ext)s")

    command = [
        "yt-dlp",
        "-f",
        "bv*+ba/b",
        "--merge-output-format",
        "mp4",
        "-o",
        template,
        url,
    ]

    ffmpeg_dir = bundled_ffmpeg_dir()
    if ffmpeg_dir.exists():
        command.extend(["--ffmpeg-location", str(ffmpeg_dir)])

    run_subprocess(command, task_manager=task_manager, check=True)

    videos = sorted(output_dir.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not videos:
        raise FileNotFoundError("yt-dlp finished but no MP4 was found.")

    return videos[0]