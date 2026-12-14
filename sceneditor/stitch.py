from __future__ import annotations

import re
import subprocess
from pathlib import Path

import imageio_ffmpeg

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()


def _run(args: list[str]) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        [FFMPEG, "-hide_banner", "-loglevel", "error", *args],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {proc.stderr.strip()[:800]}")
    return proc


def extract_last_frame(video: Path, out_png: Path) -> Path:
    """Grab the final frame of a clip so the next scene can start from it."""
    out_png.parent.mkdir(parents=True, exist_ok=True)
    _run(
        [
            "-sseof",
            "-0.2",
            "-i",
            str(video),
            "-frames:v",
            "1",
            "-update",
            "1",
            "-y",
            str(out_png),
        ]
    )
    if not out_png.exists() or out_png.stat().st_size == 0:
        _run(
            [
                "-i",
                str(video),
                "-frames:v",
                "1",
                "-update",
                "1",
                "-y",
                str(out_png),
            ]
        )
    return out_png


def stitch_clips(clips: list[Path], out_path: Path) -> Path:
    """Concatenate scene clips into the final cut (re-encode for reliability)."""
    if not clips:
        raise ValueError("No clips to stitch")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    encode = [
        "-c:v",
        "libx264",
        "-crf",
        "18",
        "-preset",
        "veryfast",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        "-y",
    ]

    if len(clips) == 1:
        _run(["-i", str(clips[0]), *encode, str(out_path)])
        return out_path

    list_file = out_path.with_suffix(".concat.txt")
    list_file.write_text(
        "".join(f"file '{clip.resolve().as_posix()}'\n" for clip in clips),
        encoding="utf-8",
    )
    try:
        _run(
            [
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(list_file),
                *encode,
                str(out_path),
            ]
        )
    finally:
        list_file.unlink(missing_ok=True)
    return out_path


def probe_duration(path: Path) -> float:
    proc = subprocess.run(
        [FFMPEG, "-hide_banner", "-i", str(path)],
        capture_output=True,
        text=True,
    )
    match = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", proc.stderr)
    if not match:
        return 0.0
    hours, minutes, seconds = match.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)
