"""Render a clip plan as Markdown / JSON / CSV / compilation SRT."""
from __future__ import annotations

import csv
import html
import io
import json

from .core import Clip
from .transcript import Word, regroup_cues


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
                  f"- **Why it works:** {', '.join(c.reasons) if c.reasons else 'solid self-contained segment'}"]
        if c.snapped:
            anchors = []
            if c.start_word:
                anchors.append(f"opens on “{c.start_word}” (−0.15s pad)")
            if c.end_word:
                anchors.append(f"closes on “{c.end_word}” (+0.25s pad)")
            lines.append("- **Cut points:** snapped to word boundaries — "
                         + "; ".join(anchors)
                         + f" (segments {_ts(c.segment_start)}–{_ts(c.segment_end)})")
        if c.low_confidence:
            lines.append("- **Confidence:** contains low-confidence transcription "
                         "(avg_logprob < −1.0; hook score already downweighted ×0.7)")
        lines += [f"- **Post caption:** {c.caption}",
                  "- **Transcript:** " + " ".join(s.text for s in c.segments)]
    return "\n".join(lines) + "\n"


def to_json(clips: list[Clip], source_name: str = "transcript") -> str:
    data = {"source": source_name, "clips": [
        {"rank": c.rank, "start": round(c.start, 2), "end": round(c.end, 2),
         "seconds": c.seconds, "score": c.score, "hook": c.hook, "title": c.title,
         "caption": c.caption, "reasons": c.reasons,
         "snapped": c.snapped, "start_word": c.start_word, "end_word": c.end_word,
         "segment_start": (round(c.segment_start, 2)
                           if c.segment_start is not None else None),
         "segment_end": (round(c.segment_end, 2)
                         if c.segment_end is not None else None),
         "low_confidence": c.low_confidence,
         "speakers": sorted({s.speaker for s in c.segments if s.speaker}),
         "transcript": " ".join(s.text for s in c.segments)} for c in clips]}
    return json.dumps(data, ensure_ascii=False, indent=2)


def to_csv(clips: list[Clip]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["rank", "start", "end", "seconds", "score", "title", "hook", "caption",
                "snapped", "start_word", "end_word", "low_confidence"])
    for c in clips:
        w.writerow([c.rank, _ts(c.start), _ts(c.end), c.seconds, c.score,
                    c.title, c.hook, c.caption,
                    "yes" if c.snapped else "no", c.start_word or "",
                    c.end_word or "", "yes" if c.low_confidence else "no"])
    return buf.getvalue()


def to_compilation_srt(clips: list[Clip], gap: float = 2.0,
                       speaker_prefix: bool = False) -> str:
    """All clips retimed back-to-back into one valid SRT (a compilation cut).

    Clips whose segments carry word timings get word-level cue
    regrouping (hard breaks on speaker change / sentence end /
    silence, soft limits on characters, duration and reading
    speed — the PromptForge subtitles rules); segment-only clips
    keep one cue per segment. ``speaker_prefix`` labels cues
    ``[SPEAKER_00] …`` when diarization data exists."""
    out, idx, offset = [], 1, 0.0
    for c in clips:
        words: list[Word] = [w for s in c.segments for w in s.words]
        if words:
            shifted = [Word(w.text, w.start - c.start, w.end - c.start,
                            score=w.score, speaker=w.speaker,
                            timing_source=w.timing_source) for w in words]
            for cue in regroup_cues(shifted):
                text = cue.text
                if speaker_prefix and cue.speaker:
                    text = f"[{cue.speaker}] {text}"
                out.append(f"{idx}\n{_srt_ts(offset + cue.start)} --> "
                           f"{_srt_ts(offset + cue.end)}\n{text}\n")
                idx += 1
        else:
            for s in c.segments:
                start = offset + (s.start - c.start)
                end = offset + (s.end - c.start)
                text = s.text
                if speaker_prefix and s.speaker:
                    text = f"[{s.speaker}] {text}"
                out.append(f"{idx}\n{_srt_ts(start)} --> {_srt_ts(end)}\n{text}\n")
                idx += 1
        offset += c.seconds + gap
    return "\n".join(out)


def to_html(clips: list[Clip], source_name: str = "transcript") -> str:
    """Standalone review page: one card per clip, no server needed.
    Open it, read the hook/title/caption, decide before rendering."""
    cards = []
    for c in clips:
        cards.append(
            f"<article><h2>Clip {c.rank} · {_ts(c.start)}–{_ts(c.end)}"
            f" · {c.seconds}s · score {c.score}</h2>"
            f"<p class=hook>{html.escape(c.hook)}</p>"
            f"<p><b>Title:</b> {html.escape(c.title)}</p>"
            f"<p><b>Caption:</b> {html.escape(c.caption)}</p>"
            f"<p class=why>{html.escape(', '.join(c.reasons))}</p>"
            f"<details><summary>Transcript</summary><p>"
            f"{html.escape(' '.join(s.text for s in c.segments))}</p></details></article>")
    return ("<!DOCTYPE html><html lang=\"en\"><head><meta charset=\"utf-8\">"
            f"<title>Clip plan — {html.escape(source_name)}</title><style>"
            "body{font-family:system-ui;max-width:760px;margin:24px auto;padding:0 16px;"
            "background:#0b1020;color:#e8ecf8}article{background:#151c33;border-radius:12px;"
            "padding:16px 20px;margin:14px 0}.hook{font-size:20px;font-weight:700}"
            ".why{color:#9fb0d8}summary{cursor:pointer;color:#9fb0d8}</style></head><body>"
            f"<h1>Clip plan — {html.escape(source_name)}</h1>"
            f"<p>{len(clips)} clips, ranked by hook score, no overlaps.</p>"
            + "".join(cards) + "</body></html>\n")
