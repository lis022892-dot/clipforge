"""Cut real video files into clips with ffmpeg.

ClipForge core stays zero-dependency; rendering shells out to the system
ffmpeg binary only when the user explicitly asks for rendered files.

Cuts are two-pass precise: pass 1 coarse-seeks with stream copy
(keyframe jump, timestamps preserved) into a temp chunk around the
clip; pass 2 trims that chunk frame-accurately with re-encode, so
the boundary lands on the planned word edge instead of the nearest
keyframe. Before cutting, a silencedetect cross-check warns when a
planned boundary lands inside speech rather than silence — the
usual symptom of transcript timings that drifted from the audio.
"""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

from .core import Clip

COARSE_MARGIN = 5.0  # seconds of slack around the coarse chunk
SNAP_TOLERANCE = 0.3  # seconds a cut may sit from silence before we warn


class RenderError(RuntimeError):
    pass


def ffmpeg_path() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise RenderError(
            "ffmpeg not found on PATH. Install it (https://ffmpeg.org/download.html) "
            "or use `clipforge plan` to get timestamps and cut in your editor.")
    return exe


def _run(cmd: list[str]) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        tail = (proc.stderr or "").strip().splitlines()[-3:]
        raise RenderError("ffmpeg failed: " + " | ".join(tail))
    return proc


# ------------------------------------------------------- silence cross-check

_SILENCE_START = re.compile(r"silence_start:\s*([\d.]+)")
_SILENCE_END = re.compile(r"silence_end:\s*([\d.]+)")


def detect_silences(video: str | Path, *, noise_db: float = -35.0,
                    min_seconds: float = 0.3) -> list[tuple[float, float]]:
    """Silence intervals [(start, end)] from ffmpeg silencedetect.

    Returns [] when detection is impossible (no audio stream, ffmpeg
    trouble) — the cross-check then simply stays silent instead of
    failing the render."""
    try:
        exe = ffmpeg_path()
    except RenderError:
        return []
    proc = subprocess.run(
        [exe, "-hide_banner", "-i", str(video), "-vn",
         "-af", f"silencedetect=noise={noise_db}dB:d={min_seconds}",
         "-f", "null", "-"],
        capture_output=True, text=True)
    if proc.returncode != 0:
        return []
    starts = [float(m) for m in _SILENCE_START.findall(proc.stderr)]
    ends = [float(m) for m in _SILENCE_END.findall(proc.stderr)]
    intervals: list[tuple[float, float]] = []
    for i, s in enumerate(starts):
        e = ends[i] if i < len(ends) else s + min_seconds
        intervals.append((s, max(e, s)))
    return intervals


def _distance_to_silence(t: float, intervals: list[tuple[float, float]]) -> float:
    """0 when t sits inside a silence interval, else seconds to the nearest edge."""
    best = float("inf")
    for s, e in intervals:
        if s <= t <= e:
            return 0.0
        best = min(best, abs(t - s), abs(t - e))
    return best


def check_cut_points(video: str | Path, clips: list[Clip], *,
                     tolerance: float = SNAP_TOLERANCE) -> list[str]:
    """Warn for every clip boundary that lands inside speech.

    A boundary is fine when it sits in a silence interval or within
    ``tolerance`` seconds of one (the snap pads are 0.15s/0.25s, so
    a healthy word-snapped cut is always close to silence). Beyond
    that, the cut probably slices a word — transcript drift or a
    segment-level boundary on word-timed input."""
    intervals = detect_silences(video)
    if not intervals:
        return []
    warnings: list[str] = []
    for clip in clips:
        for label, t in (("start", clip.start), ("end", clip.end)):
            dist = _distance_to_silence(t, intervals)
            if dist > tolerance:
                warnings.append(
                    f"clip {clip.rank} {label} at {t:.2f}s lands inside speech "
                    f"(nearest silence {dist:.2f}s away, tolerance {tolerance:.2f}s) "
                    f"— check transcript timing against the audio")
    return warnings


# ------------------------------------------------------------- two-pass cut

def _cut_two_pass(exe: str, video: Path, clip: Clip, target: Path) -> None:
    """Coarse copy-seek, then frame-accurate trim with re-encode."""
    duration = clip.end - clip.start
    coarse = max(0.0, clip.start - COARSE_MARGIN)
    span = duration + (clip.start - coarse) + COARSE_MARGIN
    tmp = target.with_suffix(".coarse.mp4")
    try:
        # Pass 1: keyframe seek + stream copy. -copyts keeps the
        # source timestamps so pass 2 can address absolute times.
        _run([exe, "-y", "-ss", f"{coarse:.3f}", "-i", str(video),
              "-t", f"{span:.3f}", "-c", "copy", "-copyts", str(tmp)])
        # Pass 2: decode from the coarse chunk and trim to the exact
        # frame. -ss after -i with re-encode discards frames until
        # the target timestamp, so the cut is frame-accurate.
        _run([exe, "-y", "-i", str(tmp), "-ss", f"{clip.start:.3f}",
              "-t", f"{duration:.3f}",
              "-c:v", "libx264", "-c:a", "aac", "-movflags", "+faststart",
              str(target)])
    finally:
        tmp.unlink(missing_ok=True)


def render_clips(video: str | Path, clips: list[Clip], out_dir: str | Path,
                 join: bool = False,
                 warnings: list[str] | None = None) -> list[Path]:
    """Cut each clip window out of `video` into out_dir/clip-NN.mp4.

    Two-pass precise cuts (see module docstring). With join=True
    the pieces are also concatenated into compilation.mp4. When
    ``warnings`` is a list, silencedetect cross-check warnings are
    appended to it (rendering proceeds either way)."""
    exe = ffmpeg_path()
    video = Path(video)
    if not video.exists():
        raise RenderError(f"video file not found: {video}")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    if warnings is not None:
        warnings.extend(check_cut_points(video, clips))
    pieces: list[Path] = []
    for clip in clips:
        target = out / f"clip-{clip.rank:02d}.mp4"
        _cut_two_pass(exe, video, clip, target)
        pieces.append(target)
    if join and pieces:
        listing = out / "concat-list.txt"
        listing.write_text("".join(f"file '{p.resolve()}'\n" for p in pieces),
                           encoding="utf-8")
        _run([exe, "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
              "-c", "copy", str(out / "compilation.mp4")])
        pieces.append(out / "compilation.mp4")
    return pieces
