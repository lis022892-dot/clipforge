"""Render a clip plan as Markdown / JSON / CSV / compilation SRT."""
from __future__ import annotations

import csv
import io
import json

from .core import Clip


def _ts(sec: float) -> str:
    sec = int(round(sec))
    return f"{sec // 60:02d}:{sec % 60:02d}"


def _srt_ts(sec: float) -> str:
    ms = int(round(sec * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def to_markdown(clips: list[Clip], source_name: str = "transcript") -> str:
    lines = [f"# Clip plan — {source_name}", "",
             f"{len(clips)} clips, ranked by hook score, no overlaps.", "",
             "| # | Window | Seconds | Score | Title |",
             "|---|--------|---------|-------|-------|"]
    for c in clips:
        lines.append(f"| {c.rank} | {_ts(c.start)}–{_ts(c.end)} | {c.seconds} | "
                     f"{c.score} | {c.title} |")
    for c in clips:
        lines += ["", f"## Clip {c.rank} · {_ts(c.start)}–{_ts(c.end)} · {c.seconds}s · score {c.score}",
                  f"- **Hook:** {c.hook}",
                  f"- **Why it works:** {', '.join(c.reasons) if c.reasons else 'solid self-contained segment'}",
                  f"- **Post caption:** {c.caption}",
                  "- **Transcript:** " + " ".join(s.text for s in c.segments)]
    return "\n".join(lines) + "\n"


def to_json(clips: list[Clip], source_name: str = "transcript") -> str:
    data = {"source": source_name, "clips": [
        {"rank": c.rank, "start": round(c.start, 2), "end": round(c.end, 2),
         "seconds": c.seconds, "score": c.score, "hook": c.hook, "title": c.title,
         "caption": c.caption, "reasons": c.reasons,
         "transcript": " ".join(s.text for s in c.segments)} for c in clips]}
    return json.dumps(data, ensure_ascii=False, indent=2)


def to_csv(clips: list[Clip]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["rank", "start", "end", "seconds", "score", "title", "hook", "caption"])
    for c in clips:
        w.writerow([c.rank, _ts(c.start), _ts(c.end), c.seconds, c.score,
                    c.title, c.hook, c.caption])
    return buf.getvalue()


def to_compilation_srt(clips: list[Clip], gap: float = 2.0) -> str:
    """All clips retimed back-to-back into one valid SRT (a compilation cut)."""
    out, idx, offset = [], 1, 0.0
    for c in clips:
        for s in c.segments:
            start = offset + (s.start - c.start)
            end = offset + (s.end - c.start)
            out.append(f"{idx}\n{_srt_ts(start)} --> {_srt_ts(end)}\n{s.text}\n")
            idx += 1
        offset += c.seconds + gap
    return "\n".join(out)
