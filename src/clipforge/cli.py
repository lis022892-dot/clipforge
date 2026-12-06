"""ClipForge command line: plan a transcript, or render real video clips."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .core import parse_transcript, plan_clips
from .exporters import to_markdown, to_json, to_csv, to_compilation_srt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="clipforge",
                                     description="Turn a long transcript into a short-clip plan.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan", help="rank clip candidates in a transcript")
    p.add_argument("input", help="transcript file: .srt, WhisperX/Whisper .json, timestamped .txt, or plain text")
    p.add_argument("--top", type=int, default=5)
    p.add_argument("--min", type=float, default=15.0, help="min clip seconds")
    p.add_argument("--max", type=float, default=60.0, help="max clip seconds")
    p.add_argument("--format", choices=["md", "json", "csv", "srt"], default="md")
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
    sub.add_parser("mcp", help="run the MCP server on stdio")
    args = parser.parse_args(argv)

    if args.cmd == "mcp":
        from .mcp_server import serve
        serve()
        return 0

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
                                warnings=warnings)
        except RenderError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        for w in warnings:
            print(f"warning: {w}", file=sys.stderr)
        plan_path = Path(args.out) / "clip-plan.md"
        plan_path.write_text(to_markdown(clips, Path(args.input).name), encoding="utf-8")
        for f in made:
            print(f"wrote {f}")
        print(f"wrote {plan_path}")
        return 0
    render = {"md": to_markdown, "json": to_json, "csv": to_csv,
              "srt": to_compilation_srt}[args.format]
    if args.format in ("md", "json"):
        print(render(clips, Path(args.input).name))
    elif args.format == "srt":
        print(render(clips, speaker_prefix=args.speaker_prefix))
    else:
        print(render(clips))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
