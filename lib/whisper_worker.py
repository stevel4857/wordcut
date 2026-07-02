from pathlib import Path
from queue import Empty

from faster_whisper import WhisperModel
from faster_whisper.transcribe import Segment


def _segment_to_words(segment: Segment, word_id: int) -> tuple[list[dict], int]:
    text = (segment.text or "").strip()
    if not text:
        return [], word_id

    parts = text.split()
    duration = max(segment.end - segment.start, 0.001)
    slot = duration / len(parts)
    words: list[dict] = []

    for index, part in enumerate(parts):
        start = segment.start + index * slot
        end = start + slot
        words.append(
            {
                "id": word_id,
                "word": part,
                "start": round(start, 3),
                "end": round(end, 3),
                "removed": False,
            }
        )
        word_id += 1

    return words, word_id


def _collect_words(segments) -> list[dict]:
    words: list[dict] = []
    word_id = 0

    for segment in segments:
        if segment.words:
            for word in segment.words:
                text = (word.word or "").strip()
                if not text:
                    continue
                words.append(
                    {
                        "id": word_id,
                        "word": text,
                        "start": round(word.start, 3),
                        "end": round(word.end, 3),
                        "removed": False,
                    }
                )
                word_id += 1
        else:
            segment_words, word_id = _segment_to_words(segment, word_id)
            words.extend(segment_words)

    return words


def transcribe_audio(audio_path: str, model_dir: str, model_size: str = "base") -> tuple[list[dict], str]:
    model = WhisperModel(model_size, device="cpu", compute_type="int8", download_root=model_dir)
    words: list[dict] = []
    last_language = "unknown"

    for vad_filter in (False, True):
        segments, info = model.transcribe(
            audio_path,
            word_timestamps=True,
            vad_filter=vad_filter,
            language=None,
        )
        last_language = info.language or "unknown"
        words = _collect_words(segments)
        if words:
            return words, last_language

    return [], last_language


def whisper_process_main(
    audio_path: str,
    model_dir: str,
    model_size: str,
    result_queue,
    status_queue,
) -> None:
    try:
        status_queue.put(f"Step 2/3: Loading Whisper '{model_size}' model...")
        status_queue.put("Step 3/3: Transcribing speech... this is the slow part.")
        words, language = transcribe_audio(audio_path, model_dir, model_size)
        if not words:
            raise RuntimeError(
                "Whisper could not find spoken words in this video. "
                f"Detected language: {language}. "
                "Try a video with clearer speech."
            )
        result_queue.put(("ok", words))
    except Exception as exc:  # noqa: BLE001 - forward worker errors to parent process
        result_queue.put(("error", str(exc)))


def run_whisper_process(
    audio_path: Path,
    model_dir: Path,
    task_manager,
    on_status,
    model_size: str = "base",
) -> list[dict]:
    import multiprocessing

    result_queue: multiprocessing.Queue = multiprocessing.Queue()
    status_queue: multiprocessing.Queue = multiprocessing.Queue()
    process = multiprocessing.Process(
        target=whisper_process_main,
        args=(str(audio_path), str(model_dir), model_size, result_queue, status_queue),
    )
    task_manager.register_worker(process)
    process.start()

    result = None
    try:
        while process.is_alive() or not result_queue.empty() or not status_queue.empty():
            while not status_queue.empty():
                on_status(status_queue.get_nowait())
            task_manager.check_cancelled()
            try:
                result = result_queue.get(timeout=0.3)
                break
            except Empty:
                continue
    finally:
        if process.is_alive():
            process.terminate()
            process.join(timeout=2)
        task_manager.unregister_worker()

    if task_manager.cancelled:
        from lib.task_manager import TaskCancelledError

        raise TaskCancelledError()

    if result is None:
        raise RuntimeError("Whisper did not return a transcription result.")

    status, payload = result
    if status == "error":
        raise RuntimeError(payload)
    return payload