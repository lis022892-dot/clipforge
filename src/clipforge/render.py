"""Cut real video files into clips with ffmpeg.

ClipForge core stays zero-dependency; rendering shells out to the system
ffmpeg binary only when the user explicitly asks for rendered files.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from .core import Clip


class RenderError(RuntimeError):
    pass


def ffmpeg_path() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise RenderError(
            "ffmpeg not found on PATH. Install it (https://ffmpeg.org/download.html) "
            "or use `clipforge plan` to get timestamps and cut in your editor.")
    return exe


def _run(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        tail = (proc.stderr or "").strip().splitlines()[-3:]
        raise RenderError("ffmpeg failed: " + " | ".join(tail))


def render_clips(video: str | Path, clips: list[Clip], out_dir: str | Path,
                 join: bool = False) -> list[Path]:
    """Cut each clip window out of `video` into out_dir/clip-NN.mp4.

    With join=True the pieces are also concatenated into compilation.mp4.
    Re-encodes (libx264/aac) so cuts land on exact timestamps.
    """
    exe = ffmpeg_path()
    video = Path(video)
    if not video.exists():
        raise RenderError(f"video file not found: {video}")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    pieces: list[Path] = []
    for clip in clips:
        target = out / f"clip-{clip.rank:02d}.mp4"
        _run([exe, "-y", "-ss", f"{clip.start:.3f}", "-i", str(video),
              "-t", f"{clip.end - clip.start:.3f}",
              "-c:v", "libx264", "-c:a", "aac", "-movflags", "+faststart",
              str(target)])
        pieces.append(target)
    if join and pieces:
        listing = out / "concat-list.txt"
        listing.write_text("".join(f"file '{p.resolve()}'\n" for p in pieces),
                           encoding="utf-8")
        _run([exe, "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
              "-c", "copy", str(out / "compilation.mp4")])
        pieces.append(out / "compilation.mp4")
    return pieces
