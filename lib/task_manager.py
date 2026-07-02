import multiprocessing
import subprocess
import threading
from typing import Any


class TaskCancelledError(Exception):
    """Raised when the user cancels the current task."""


class TaskManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._cancelled = False
        self._subprocesses: list[subprocess.Popen[Any]] = []
        self._worker_process: multiprocessing.Process | None = None

    def reset(self) -> None:
        with self._lock:
            self._cancelled = False
            self._subprocesses.clear()
            self._worker_process = None

    @property
    def cancelled(self) -> bool:
        with self._lock:
            return self._cancelled

    def check_cancelled(self) -> None:
        if self.cancelled:
            raise TaskCancelledError()

    def register_subprocess(self, process: subprocess.Popen[Any]) -> None:
        with self._lock:
            self._subprocesses.append(process)

    def unregister_subprocess(self, process: subprocess.Popen[Any]) -> None:
        with self._lock:
            if process in self._subprocesses:
                self._subprocesses.remove(process)

    def register_worker(self, process: multiprocessing.Process) -> None:
        with self._lock:
            self._worker_process = process

    def unregister_worker(self) -> None:
        with self._lock:
            self._worker_process = None

    def cancel(self) -> None:
        with self._lock:
            self._cancelled = True
            for process in self._subprocesses:
                if process.poll() is None:
                    process.terminate()
            if self._worker_process and self._worker_process.is_alive():
                self._worker_process.terminate()
                self._worker_process.join(timeout=2)
            self._subprocesses.clear()
            self._worker_process = None