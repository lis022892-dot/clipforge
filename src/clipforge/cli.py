"""ClipForge command line: plan a transcript, or render real video clips."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .core import parse_transcript, plan_clips
from .exporters import (to_markdown, to_json, to_csv, to_compilation_srt,
                        to_html, to_publish_json, to_publish_markdown)

VIDEO_EXTS = (".mp4", ".mov", ".mkv", ".webm", ".m4v")


def find_sidecar_transcript(video: Path) -> Path | None:
    """Same-stem transcript next to the video: talk.mp4 -> talk.srt/.json/.txt."""
    for ext in (".srt", ".json", ".txt"):
        cand = video.with_suffix(ext)
        if cand.exists():
            return cand
    return None


def doctor_report() -> list[str]:
    import shutil
    from . import __version__
    lines = [f"clipforge {__version__}"]
    lines.append(f"python: {sys.version.split()[0]} (need 3.10+)")
    ff = shutil.which("ffmpeg")
    lines.append(f"ffmpeg: {ff or 'NOT FOUND — plan works, render/go need it (https://ffmpeg.org/download.html)'}")
    wh = shutil.which("whisper") or shutil.which("faster-whisper")
    lines.append(f"whisper: {wh or 'not found — bring your own .srt/.json transcript, or pip install openai-whisper'}")
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="clipforge",
                                     description="Turn a long transcript into a short-clip plan.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan", help="rank clip candidates in a transcript")
    p.add_argument("input", help="transcript file: .srt, WhisperX/Whisper .json, timestamped .txt, or plain text")
    p.add_argument("--top", type=int, default=5)
    p.add_argument("--min", type=float, default=15.0, help="min clip seconds")
    p.add_argument("--max", type=float, default=60.0, help="max clip seconds")
    p.add_argument("--format", choices=["md", "json", "csv", "srt", "html", "publish"], default="md")
    p.add_argument("--min-score", type=float, default=0.0,
                   help="drop clips scoring below this")
    p.add_argument("--speaker-prefix", action="store_true",
                   help="label SRT cues with [SPEAKER] when the transcript has diarization (srt format)")
    r = sub.add_parser("render", help="plan AND cut real video files with ffmpeg")
    r.add_argument("video", help="source video file (mp4/mov/...)")
    r.add_argument("input", help="transcript file: .srt, WhisperX/Whisper .json, timestamped or plain text")
    r.add_argument("--top", type=int, default=5)
    r.add_argument("--min", type=float, default=15.0, help="min clip seconds")
    r.add_argument("--max", type=float, default=60.0, help="max clip seconds")
    r.add_argument("--min-score", type=float, default=0.0)
    r.add_argument("--out", default="clips", help="output directory")
    r.add_argument("--join", action="store_true",
                   help="also stitch the clips into compilation.mp4")
    r.add_argument("--vertical", choices=["none", "crop", "blur"], default="none",
                   help="9:16 reframe: crop center, or blur-fill (nothing cut off)")
    r.add_argument("--captions", action="store_true", help="burn subtitles into each clip")
    r.add_argument("--loudnorm", action="store_true", help="normalize loudness to -14 LUFS")
    r.add_argument("--cover", action="store_true", help="also export a cover jpg per clip")
    g = sub.add_parser("go", help="one command: video in, finished shorts out "
                                  "(auto-finds transcript, vertical+captions+loudnorm+cover)")
    g.add_argument("video", help="source video file")
    g.add_argument("input", nargs="?", default=None,
                   help="transcript file (optional: same-name .srt/.json/.txt is auto-found)")
    g.add_argument("--top", type=int, default=5)
    g.add_argument("--min", type=float, default=15.0)
    g.add_argument("--max", type=float, default=60.0)
    g.add_argument("--min-score", type=float, default=0.0)
    g.add_argument("--out", default="clips")
    g.add_argument("--vertical", choices=["none", "crop", "blur"], default="blur")
    g.add_argument("--no-captions", action="store_true")
    b = sub.add_parser("batch", help="run go on every video in a folder "
                                     "(sidecar transcript required, resumable)")
    b.add_argument("folder", help="folder of videos, each with a same-name .srt/.json/.txt")
    b.add_argument("--top", type=int, default=5)
    b.add_argument("--min", type=float, default=15.0)
    b.add_argument("--max", type=float, default=60.0)
    b.add_argument("--min-score", type=float, default=0.0)
    b.add_argument("--out", default="clips", help="output root; one subfolder per video")
    b.add_argument("--vertical", choices=["none", "crop", "blur"], default="blur")
    b.add_argument("--no-captions", action="store_true")
    b.add_argument("--force", action="store_true",
                   help="re-render even when a video's output already exists")
    sub.add_parser("doctor", help="check python / ffmpeg / whisper and report what works")
    sub.add_parser("mcp", help="run the MCP server on stdio")
    args = parser.parse_args(argv)

    if args.cmd == "mcp":
        from .mcp_server import serve
        serve()
        return 0
    if args.cmd == "doctor":
        print("\n".join(doctor_report()))
        return 0
    if args.cmd == "batch":
        folder = Path(args.folder)
        if not folder.is_dir():
            print(f"folder not found: {folder}", file=sys.stderr)
            return 1
        videos = sorted(v for v in folder.iterdir()
                        if v.suffix.lower() in VIDEO_EXTS)
        if not videos:
            print(f"no videos ({', '.join(VIDEO_EXTS)}) in {folder}", file=sys.stderr)
            return 1
        done = skipped = failed = 0
        for video in videos:
            out_dir = Path(args.out) / video.stem
            if not args.force and (out_dir / "publish.json").exists():
                print(f"skip {video.name} (already done, --force to redo)")
                skipped += 1
                continue
            if find_sidecar_transcript(video) is None:
                print(f"skip {video.name} (no same-name .srt/.json/.txt transcript)")
                skipped += 1
                continue
            argv = ["go", str(video), "--top", str(args.top),
                    "--min", str(args.min), "--max", str(args.max),
                    "--min-score", str(args.min_score),
                    "--out", str(out_dir), "--vertical", args.vertical]
            if args.no_captions:
                argv.append("--no-captions")
            print(f"== {video.name}")
            if main(argv) == 0:
                done += 1
            else:
                failed += 1
                print(f"FAILED {video.name} (continuing)", file=sys.stderr)
        print(f"batch: {done} done, {skipped} skipped, {failed} failed "
              f"of {len(videos)} videos")
        return 1 if failed else 0
    if args.cmd == "go":
        video = Path(args.video)
        if not video.exists():
            print(f"video file not found: {video}", file=sys.stderr)
            return 1
        transcript = Path(args.input) if args.input else find_sidecar_transcript(video)
        if transcript is None:
            import shutil, subprocess, tempfile
            whisper = shutil.which("whisper")
            if whisper:
                print("no transcript found — transcribing with whisper (first run downloads the model)...")
                with tempfile.TemporaryDirectory() as td:
                    proc = subprocess.run([whisper, str(video), "--output_format", "json",
                                           "--output_dir", td], capture_output=True, text=True)
                    made = list(Path(td).glob("*.json"))
                    if proc.returncode != 0 or not made:
                        print("whisper failed: " + (proc.stderr or "")[-300:], file=sys.stderr)
                        return 1
                    transcript = video.with_suffix(".json")
                    transcript.write_text(made[0].read_text(encoding="utf-8"), encoding="utf-8")
                print(f"transcript saved: {transcript}")
            else:
                print("No transcript found and no whisper installed.\n"
                      f"Put a subtitle file next to the video ({video.stem}.srt), pass one: "
                      f"clipforge go {video.name} talk.srt\n"
                      "or install transcription: pip install openai-whisper", file=sys.stderr)
                return 1
        args.input = str(transcript)
        args.cmd = "render"
        args.join = False
        args.captions = not args.no_captions
        args.loudnorm = True
        args.cover = True

    if not Path(args.input).exists():
        print(f"transcript file not found: {args.input}", file=sys.stderr)
        return 1
    text = Path(args.input).read_text(encoding="utf-8")
    segments = parse_transcript(text)
    clips = plan_clips(segments, top=args.top,
                       min_seconds=args.min, max_seconds=args.max,
                       min_score=args.min_score)
    if not clips:
        print("No clip windows fit those limits — try a lower --min.", file=sys.stderr)
        return 1
    if args.cmd == "render":
        from .render import RenderError, render_clips
        warnings: list[str] = []
        try:
            made = render_clips(args.video, clips, args.out, join=args.join,
                                warnings=warnings, vertical=args.vertical,
                                captions=args.captions, loudnorm=args.loudnorm,
                                cover=args.cover)
        except RenderError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        for w in warnings:
            print(f"warning: {w}", file=sys.stderr)
        plan_path = Path(args.out) / "clip-plan.md"
        plan_path.write_text(to_markdown(clips, Path(args.input).name), encoding="utf-8")
        (Path(args.out) / "clip-plan.html").write_text(
            to_html(clips, Path(args.input).name), encoding="utf-8")
        (Path(args.out) / "publish.md").write_text(
            to_publish_markdown(clips, Path(args.input).name), encoding="utf-8")
        (Path(args.out) / "publish.json").write_text(
            to_publish_json(clips, Path(args.input).name), encoding="utf-8")
        for f in made:
            print(f"wrote {f}")
        print(f"wrote {plan_path}")
        return 0
    render = {"md": to_markdown, "json": to_json, "csv": to_csv,
              "srt": to_compilation_srt, "html": to_html,
              "publish": to_publish_markdown}[args.format]
    if args.format in ("md", "json", "html", "publish"):
        print(render(clips, Path(args.input).name))
    elif args.format == "srt":
        print(render(clips, speaker_prefix=args.speaker_prefix))
    else:
        print(render(clips))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
