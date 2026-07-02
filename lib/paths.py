import os
import sys
from pathlib import Path

APP_NAME = "VideoTextEditor"
APP_TITLE = "WordCut Video Editor"


def is_frozen() -> bool:
    return getattr(sys, "frozen", False)


def app_root() -> Path:
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS"))
    return Path(__file__).resolve().parent.parent


def user_data_dir() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA", Path.home()))
    path = base / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def ui_dir() -> Path:
    return app_root() / "ui"


def resources_dir() -> Path:
    return app_root() / "resources"


def bundled_ffmpeg_dir() -> Path:
    return resources_dir() / "ffmpeg"


def bundled_ffmpeg_exe() -> Path:
    return bundled_ffmpeg_dir() / "ffmpeg.exe"


def bundled_ffprobe_exe() -> Path:
    return bundled_ffmpeg_dir() / "ffprobe.exe"


def whisper_model_dir() -> Path:
    bundled = resources_dir() / "whisper-models"
    if bundled.exists() and any(bundled.iterdir()):
        return bundled
    path = user_data_dir() / "whisper-models"
    path.mkdir(parents=True, exist_ok=True)
    return path


def downloads_dir() -> Path:
    path = user_data_dir() / "downloads"
    path.mkdir(parents=True, exist_ok=True)
    return path


def log_file() -> Path:
    return user_data_dir() / "debug.log"