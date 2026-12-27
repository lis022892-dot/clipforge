"""Cut real video files into clips with ffmpeg.

ClipForge core stays zero-dependency; rendering shells out to the system
ffmpeg binary only when the user explicitly asks for rendered files.

Cuts are frame-accurate: input seeking with re-encode discards
frames until the planned word edge, not the nearest keyframe. Before cutting, a silencedetect cross-check warns when a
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

def _srt_ts(sec: float) -> str:
    ms = int(round(max(0.0, sec) * 1000))
    h, ms = divmod(ms, 3_600_000); m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def clip_srt(clip: Clip) -> str:
    """Per-clip subtitle file, retimed to start at zero."""
    lines = []
    for i, seg in enumerate(clip.segments, 1):
        lines += [str(i),
                  f"{_srt_ts(seg.start - clip.start)} --> {_srt_ts(seg.end - clip.start)}",
                  seg.text, ""]
    return "\n".join(lines)


def _escape_filter_path(path: Path) -> str:
    return str(path.resolve()).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


def build_video_filter(vertical: str = "none",
                       subtitle_path: Path | None = None) -> tuple[str, bool]:
    """Return (filter, is_filter_complex) for the finishing pass.

    vertical: none | crop (center-crop 9:16) | blur (blurred-fill 9:16,
    the safe default for talking-head footage — nothing is cut off).
    Captions are burned last so they sit on the final frame."""
    sub = ""
    if subtitle_path is not None:
        # ASS styles are in PlayRes units (default 288 tall), so these
        # numbers scale with output height: FontSize=22 rendered as
        # ~150px glyphs on a 1080x1920 frame and buried the picture
        # (caught on a real-video test, 2026-12-16). 10/28 lands at
        # readable bottom captions on both vertical and horizontal.
        sub = (f"subtitles='{_escape_filter_path(subtitle_path)}'"
               ":force_style='FontSize=10,PrimaryColour=&HFFFFFF,"
               "OutlineColour=&H80000000,BorderStyle=1,Outline=1,"
               "Alignment=2,MarginV=28'")
    if vertical == "crop":
        vf = "crop='min(iw,ih*9/16)':ih,scale=1080:1920"
        return (vf + ("," + sub if sub else "")), False
    if vertical == "blur":
        fc = ("[0:v]split[a][b];"
              "[a]scale=270:480:force_original_aspect_ratio=increase,"
              "crop=270:480,boxblur=8:3,scale=1080:1920[bg];"
              "[b]scale=1080:-2[fg];"
              "[bg][fg]overlay=(W-w)/2:(H-h)/2"
              + ("," + sub if sub else "") + "[vout]")
        return fc, True
    if vertical != "none":
        raise RenderError(f"unknown vertical mode: {vertical} (use none|crop|blur)")
    return sub, False


def _cut_two_pass(exe: str, video: Path, clip: Clip, target: Path,
                  vertical: str = "none", captions: bool = False,
                  loudnorm: bool = False) -> None:
    """Frame-accurate cut in one pass.

    Input seeking (-ss before -i) with re-encode discards frames until
    the exact target timestamp. The old two-pass copyts scheme broke
    for clips starting late in the source (empty outputs), so it was
    replaced in v0.4.0; accuracy is identical, code is simpler."""
    duration = clip.end - clip.start
    sub_path = None
    if captions and clip.segments:
        sub_path = target.with_suffix(".srt")
        sub_path.write_text(clip_srt(clip), encoding="utf-8")
    vf, is_complex = build_video_filter(vertical, sub_path)
    cmd = [exe, "-y", "-ss", f"{clip.start:.3f}", "-i", str(video),
           "-t", f"{duration:.3f}"]
    if vf and is_complex:
        cmd += ["-filter_complex", vf, "-map", "[vout]", "-map", "0:a?"]
    elif vf:
        cmd += ["-vf", vf]
    if loudnorm:
        cmd += ["-af", "loudnorm=I=-14:TP=-1.5:LRA=11"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-c:a", "aac",
            "-movflags", "+faststart", str(target)]
    try:
        _run(cmd)
    finally:
        if sub_path is not None:
            sub_path.unlink(missing_ok=True)


def probe_duration(video: str | Path) -> float | None:
    """Source duration via ffprobe; None when unavailable."""
    import subprocess as sp
    exe = shutil.which("ffprobe")
    if not exe:
        return None
    proc = sp.run([exe, "-v", "error", "-show_entries", "format=duration",
                   "-of", "csv=p=0", str(video)], capture_output=True, text=True)
    try:
        return float(proc.stdout.strip())
    except ValueError:
        return None


def render_clips(video: str | Path, clips: list[Clip], out_dir: str | Path,
                 join: bool = False,
                 warnings: list[str] | None = None,
                 vertical: str = "none", captions: bool = False,
                 loudnorm: bool = False, cover: bool = False) -> list[Path]:
    """Cut each clip window out of `video` into out_dir/clip-NN.mp4.

    Frame-accurate cuts (see module docstring). With join=True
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
    duration = probe_duration(video)
    pieces: list[Path] = []
    for clip in clips:
        if duration is not None:
            if clip.start >= duration:
                if warnings is not None:
                    warnings.append(f"clip {clip.rank} starts at {clip.start:.1f}s, "
                                    f"past the {duration:.1f}s source — skipped "
                                    f"(transcript longer than video?)")
                continue
            if clip.end > duration:
                if warnings is not None:
                    warnings.append(f"clip {clip.rank} end {clip.end:.1f}s past the "
                                    f"{duration:.1f}s source — clamped")
                clip.end = duration
        target = out / f"clip-{clip.rank:02d}.mp4"
        _cut_two_pass(exe, video, clip, target, vertical=vertical,
                      captions=captions, loudnorm=loudnorm)
        pieces.append(target)
        if cover:
            poster = out / f"clip-{clip.rank:02d}-cover.jpg"
            _run([exe, "-y", "-ss", "0.5", "-i", str(target),
                  "-frames:v", "1", "-q:v", "3", str(poster)])
            pieces.append(poster)
    if join and pieces:
        listing = out / "concat-list.txt"
        listing.write_text("".join(f"file '{p.resolve()}'\n" for p in pieces
                                   if p.suffix == ".mp4"),
                           encoding="utf-8")
        _run([exe, "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
              "-c", "copy", str(out / "compilation.mp4")])
        pieces.append(out / "compilation.mp4")
    return pieces
