import tempfile
from pathlib import Path

from lib.ffmpeg_util import run_ffmpeg
from lib.task_manager import TaskManager


def build_keep_segments(words: list[dict], padding: float = 0.04) -> list[tuple[float, float]]:
    kept = [w for w in words if not w.get("removed")]
    if not kept:
        return []

    intervals = [
        (max(0.0, word["start"] - padding), word["end"] + padding)
        for word in sorted(kept, key=lambda w: w["start"])
    ]

    segments: list[tuple[float, float]] = [intervals[0]]
    for start, end in intervals[1:]:
        last_start, last_end = segments[-1]
        if start < last_end:
            segments[-1] = (last_start, max(last_end, end))
        else:
            segments.append((start, end))

    return segments


def export_video(
    input_path: Path,
    words: list[dict],
    output_path: Path,
    task_manager: TaskManager | None = None,
) -> Path:
    segments = build_keep_segments(words)
    if not segments:
        raise ValueError("No words left to keep. Restore some words before exporting.")

    output_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="wordcut-cut-") as temp_dir:
        temp = Path(temp_dir)
        segment_files: list[Path] = []

        for index, (start, end) in enumerate(segments):
            segment_path = temp / f"segment_{index:04d}.mp4"
            run_ffmpeg(
                [
                    "-y",
                    "-i",
                    str(input_path),
                    "-ss",
                    str(start),
                    "-to",
                    str(end),
                    "-c:v",
                    "libx264",
                    "-preset",
                    "fast",
                    "-c:a",
                    "aac",
                    str(segment_path),
                ],
                task_manager=task_manager,
                check=True,
            )
            segment_files.append(segment_path)

        concat_list = temp / "segments.txt"
        lines = [f"file '{path.as_posix()}'" for path in segment_files]
        concat_list.write_text("\n".join(lines) + "\n", encoding="utf-8")

        run_ffmpeg(
            [
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_list),
                "-c",
                "copy",
                str(output_path),
            ],
            task_manager=task_manager,
            check=True,
        )

    return output_path