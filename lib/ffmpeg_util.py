import os
import subprocess
from typing import Any

from lib.paths import bundled_ffmpeg_dir, bundled_ffmpeg_exe, bundled_ffprobe_exe
from lib.task_manager import TaskCancelledError, TaskManager


def ffmpeg_exe() -> str:
    bundled = bundled_ffmpeg_exe()
    if bundled.exists():
        return str(bundled)
    return "ffmpeg"


def ffprobe_exe() -> str:
    bundled = bundled_ffprobe_exe()
    if bundled.exists():
        return str(bundled)
    return "ffprobe"


def ffmpeg_env() -> dict[str, str]:
    env = os.environ.copy()
    bundled_dir = bundled_ffmpeg_dir()
    if bundled_dir.exists():
        env["PATH"] = f"{bundled_dir}{os.pathsep}{env.get('PATH', '')}"
    return env


def _run_command(
    command: list[str],
    task_manager: TaskManager | None = None,
    **kwargs: Any,
) -> subprocess.CompletedProcess:
    check = kwargs.pop("check", False)
    if task_manager:
        task_manager.check_cancelled()
        process = subprocess.Popen(
            command,
            stdout=kwargs.pop("stdout", subprocess.PIPE),
            stderr=kwargs.pop("stderr", subprocess.PIPE),
            env=kwargs.pop("env", ffmpeg_env()),
            **kwargs,
        )
        task_manager.register_subprocess(process)
        try:
            stdout, stderr = process.communicate()
            task_manager.check_cancelled()
            if check and process.returncode != 0:
                raise subprocess.CalledProcessError(process.returncode, command, stdout, stderr)
            return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)
        except TaskCancelledError:
            if process.poll() is None:
                process.terminate()
            raise
        finally:
            task_manager.unregister_subprocess(process)

    kwargs.setdefault("env", ffmpeg_env())
    kwargs.setdefault("capture_output", True)
    return subprocess.run(command, check=check, **kwargs)


def run_ffmpeg(args: list[str], task_manager: TaskManager | None = None, **kwargs: Any) -> subprocess.CompletedProcess:
    command = [ffmpeg_exe(), *args]
    return _run_command(command, task_manager=task_manager, **kwargs)


def run_ffprobe(args: list[str], task_manager: TaskManager | None = None, **kwargs: Any) -> subprocess.CompletedProcess:
    command = [ffprobe_exe(), *args]
    return _run_command(command, task_manager=task_manager, **kwargs)


def run_subprocess(
    command: list[str],
    task_manager: TaskManager | None = None,
    **kwargs: Any,
) -> subprocess.CompletedProcess:
    kwargs.setdefault("env", ffmpeg_env())
    return _run_command(command, task_manager=task_manager, **kwargs)