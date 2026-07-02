from collections.abc import Callable
from pathlib import Path

from lib.ffmpeg_util import run_ffmpeg
from lib.paths import whisper_model_dir
from lib.task_manager import TaskCancelledError, TaskManager
from lib.whisper_worker import run_whisper_process

StatusCallback = Callable[[str], None]


def extract_audio(video_path: Path, audio_path: Path, task_manager: TaskManager | None = None) -> None:
    audio_path.parent.mkdir(parents=True, exist_ok=True)
    run_ffmpeg(
        [
            "-y",
            "-i",
            str(video_path),
            "-vn",
            "-acodec",
            "pcm_s16le",
            "-ar",
            "16000",
            "-ac",
            "1",
            str(audio_path),
        ],
        task_manager=task_manager,
        check=True,
    )
    if not audio_path.exists() or audio_path.stat().st_size < 1000:
        raise RuntimeError("Could not extract audio from this video. Does it have an audio track?")


def transcribe_words(
    video_path: Path,
    model_size: str = "base",
    on_status: StatusCallback | None = None,
    task_manager: TaskManager | None = None,
) -> list[dict]:
    def status(message: str) -> None:
        if task_manager:
            task_manager.check_cancelled()
        if on_status:
            on_status(message)

    work_dir = video_path.parent / ".work"
    work_dir.mkdir(parents=True, exist_ok=True)
    audio_path = work_dir / f"{video_path.stem}.wav"

    status("Step 1/3: Extracting audio with FFmpeg...")
    extract_audio(video_path, audio_path, task_manager=task_manager)

    model_dir = whisper_model_dir()
    words = run_whisper_process(
        audio_path=audio_path,
        model_dir=model_dir,
        task_manager=task_manager,
        on_status=status,
        model_size=model_size,
    )

    status(f"Transcription complete. Found {len(words)} words.")
    return words