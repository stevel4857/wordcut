import threading
from datetime import datetime
from pathlib import Path

import webview

from lib.paths import APP_TITLE, downloads_dir, is_frozen, log_file, ui_dir
from lib.task_manager import TaskCancelledError, TaskManager
from lib.transcribe import transcribe_words
from lib.video_edit import export_video
from lib.video_info import get_video_info as probe_video_info
from lib.youtube import download_video


def log(message: str) -> None:
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    path = log_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(f"[{stamp}] {message}\n")


class EditorApi:
    def __init__(self) -> None:
        self._window: webview.Window | None = None
        self._video_path: Path | None = None
        self._words: list[dict] = []
        self._busy = False
        self._status = "Ready."
        self._task_manager = TaskManager()

    def set_window(self, window: webview.Window) -> None:
        self._window = window

    def get_status(self) -> dict:
        return {
            "busy": self._busy,
            "status": self._status,
            "video_path": str(self._video_path) if self._video_path else "",
            "word_count": len(self._words),
            "removed_count": sum(1 for w in self._words if w.get("removed")),
            "words": self._words,
        }

    def get_video_info(self, path: str) -> dict:
        video_path = Path(path)
        if not video_path.exists():
            return {"ok": False, "error": f"File not found: {path}"}
        try:
            info = probe_video_info(video_path)
            log(
                f"video info for {video_path.name}: "
                f"{info['duration_label']}, estimate {info['estimate_label']}"
            )
            return info
        except Exception as exc:  # noqa: BLE001 - return probe errors to the UI
            log(f"video info error: {exc}")
            return {"ok": False, "error": str(exc)}

    def pick_video_file(self) -> str:
        if not self._window:
            log("pick_video_file called before window was ready")
            return ""
        result = self._window.create_file_dialog(
            webview.OPEN_DIALOG,
            file_types=("Video Files (*.mp4;*.mkv;*.mov;*.webm)", "All files (*.*)"),
        )
        path = result[0] if result else ""
        log(f"pick_video_file -> {path!r}")
        return path

    def _set_status(self, message: str) -> None:
        self._status = message
        log(message)

    def cancel_task(self) -> dict:
        log("cancel_task called")
        was_busy = self._busy
        self._task_manager.cancel()
        self._busy = False
        self._video_path = None
        self._words = []
        self._status = "Cancelled." if was_busy else "Ready."
        log(self._status)
        return {
            "ok": True,
            "status": self._status,
            "words": self._words,
            "cleared": True,
        }

    def _run_async(self, label: str, worker) -> dict:
        if self._busy:
            return {"ok": False, "error": "Another task is already running."}

        self._task_manager.reset()
        self._set_status(label)
        self._busy = True

        def run() -> None:
            try:
                worker()
            except TaskCancelledError:
                self._video_path = None
                self._words = []
                self._set_status("Cancelled.")
                log("task cancelled")
            except Exception as exc:  # noqa: BLE001 - surface errors to the UI
                self._set_status(f"Error: {exc}")
                log(f"task error: {exc}")
            finally:
                self._busy = False
                log("task finished")

        threading.Thread(target=run, daemon=True).start()
        return {"ok": True}

    def load_local_video(self, path: str) -> dict:
        log(f"load_local_video called with {path!r}")
        video_path = Path(path)
        if not video_path.exists():
            log(f"file not found: {video_path}")
            return {"ok": False, "error": f"File not found: {path}"}

        def worker() -> None:
            self._video_path = video_path
            self._words = transcribe_words(
                video_path,
                on_status=self._set_status,
                task_manager=self._task_manager,
            )
            self._set_status(f"Ready. Loaded {len(self._words)} words from {video_path.name}.")

        return self._run_async("Starting transcription...", worker)

    def load_youtube_video(self, url: str) -> dict:
        url = (url or "").strip()
        log(f"load_youtube_video called with {url!r}")
        if not url:
            return {"ok": False, "error": "Paste a YouTube URL first."}

        def worker() -> None:
            self._set_status("Step 1/4: Downloading from YouTube...")
            video_path = download_video(url, downloads_dir(), task_manager=self._task_manager)
            self._video_path = video_path
            self._set_status(f"Step 2/4: Download complete. Preparing {video_path.name}...")
            self._words = transcribe_words(
                video_path,
                on_status=lambda message: self._set_status(f"Transcribing: {message}"),
                task_manager=self._task_manager,
            )
            self._set_status(f"Ready. Loaded {len(self._words)} words from {video_path.name}.")

        return self._run_async("Starting YouTube download...", worker)

    def toggle_word(self, word_id: int) -> dict:
        for word in self._words:
            if word["id"] == word_id:
                word["removed"] = not word["removed"]
                break
        removed = sum(1 for w in self._words if w.get("removed"))
        kept = len(self._words) - removed
        self._set_status(f"{kept} words kept, {removed} marked for removal.")
        return {"ok": True, "words": self._words}

    def restore_all_words(self) -> dict:
        for word in self._words:
            word["removed"] = False
        self._set_status(f"Restored all {len(self._words)} words.")
        return {"ok": True, "words": self._words}

    def export_edited_video(self) -> dict:
        if not self._video_path:
            return {"ok": False, "error": "Load a video first."}
        if not self._words:
            return {"ok": False, "error": "No transcript loaded."}

        output_path = self._video_path.with_name(f"{self._video_path.stem}_edited.mp4")
        video_path = self._video_path
        words = list(self._words)

        def worker() -> None:
            self._set_status("Exporting edited video with FFmpeg...")
            export_video(video_path, words, output_path, task_manager=self._task_manager)
            self._set_status(f"Done. Saved to {output_path}")

        return self._run_async("Starting export...", worker)


def main() -> None:
    log("app starting")
    api = EditorApi()
    window = webview.create_window(
        APP_TITLE,
        str(ui_dir() / "index.html"),
        js_api=api,
        width=960,
        height=720,
        min_size=(800, 600),
    )
    api.set_window(window)
    webview.start(debug=not is_frozen())


if __name__ == "__main__":
    main()