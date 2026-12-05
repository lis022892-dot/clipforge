"""ClipForge command line: clipforge plan <transcript> [--top N] [--format ...]"""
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
    p.add_argument("input", help="transcript file: .srt, timestamped .txt, or plain text")
    p.add_argument("--top", type=int, default=5)
    p.add_argument("--min", type=float, default=15.0, help="min clip seconds")
    p.add_argument("--max", type=float, default=60.0, help="max clip seconds")
    p.add_argument("--format", choices=["md", "json", "csv", "srt"], default="md")
    sub.add_parser("mcp", help="run the MCP server on stdio")
    args = parser.parse_args(argv)

    if args.cmd == "mcp":
        from .mcp_server import serve
        serve()
        return 0

    text = Path(args.input).read_text(encoding="utf-8")
    segments = parse_transcript(text)
    clips = plan_clips(segments, top=args.top,
                       min_seconds=args.min, max_seconds=args.max)
    if not clips:
        print("No clip windows fit those limits — try a lower --min.", file=sys.stderr)
        return 1
    render = {"md": to_markdown, "json": to_json, "csv": to_csv,
              "srt": to_compilation_srt}[args.format]
    if args.format in ("md", "json"):
        print(render(clips, Path(args.input).name))
    else:
        print(render(clips))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
