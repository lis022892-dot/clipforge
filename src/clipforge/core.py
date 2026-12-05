"""Transcript parsing + clip scoring — deterministic, offline, zero dependencies.

Input: SRT subtitles, timestamped text ([mm:ss] / mm:ss lines), or plain text
(timing estimated from speaking rate). Output: ranked, non-overlapping clip
candidates with hook lines, titles and posting captions.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

# ---------------------------------------------------------------- parsing

_TS = re.compile(r"(\d{1,2}):(\d{2})(?::(\d{2}))?(?:[.,](\d{1,3}))?")


def _ts_to_seconds(m: re.Match) -> float:
    a, b, c, ms = m.group(1), m.group(2), m.group(3), m.group(4)
    if c is not None:
        sec = int(a) * 3600 + int(b) * 60 + int(c)
    else:
        sec = int(a) * 60 + int(b)
    return sec + (int((ms or "0").ljust(3, "0")) / 1000.0)


@dataclass
class Segment:
    start: float
    end: float
    text: str

    @property
    def seconds(self) -> float:
        return max(0.0, self.end - self.start)


_SRT_BLOCK = re.compile(
    r"(\d{1,2}:\d{2}:\d{2}[.,]\d{1,3})\s*-->\s*(\d{1,2}:\d{2}:\d{2}[.,]\d{1,3})"
)


def parse_srt(text: str) -> list[Segment]:
    segs: list[Segment] = []
    blocks = re.split(r"\n\s*\n", text.strip())
    for block in blocks:
        m = _SRT_BLOCK.search(block)
        if not m:
            continue
        start = _ts_to_seconds(_TS.search(m.group(1)))
        end = _ts_to_seconds(_TS.search(m.group(2)))
        lines = [ln.strip() for ln in block.splitlines()
                 if ln.strip() and not ln.strip().isdigit() and "-->" not in ln]
        if lines:
            segs.append(Segment(start, end, " ".join(lines)))
    return segs


_TS_LINE = re.compile(r"^\s*\[?(\d{1,2}:\d{2}(?::\d{2})?)\]?\s+(.+)$")


def parse_timestamped(text: str) -> list[Segment]:
    raw: list[tuple[float, str]] = []
    for line in text.splitlines():
        m = _TS_LINE.match(line)
        if m:
            raw.append((_ts_to_seconds(_TS.search(m.group(1))), m.group(2).strip()))
    segs: list[Segment] = []
    for i, (start, txt) in enumerate(raw):
        end = raw[i + 1][0] if i + 1 < len(raw) else start + estimate_seconds(txt)
        segs.append(Segment(start, max(end, start + 0.5), txt))
    return segs


def estimate_seconds(text: str) -> float:
    """Speaking-rate estimate: EN ~2.5 words/s, CJK ~4 chars/s."""
    cjk = len(re.findall(r"[一-鿿]", text))
    words = len(re.findall(r"[A-Za-z0-9']+", text))
    return max(1.0, cjk / 4.0 + words / 2.5)


_SENT_SPLIT = re.compile(r"(?<=[.!?。！？])\s+")


def parse_plain(text: str) -> list[Segment]:
    parts = [p.strip() for p in _SENT_SPLIT.split(" ".join(text.split())) if p.strip()]
    segs, t = [], 0.0
    for p in parts:
        d = estimate_seconds(p)
        segs.append(Segment(t, t + d, p))
        t += d
    return segs


def parse_whisper_json(text: str) -> list[Segment]:
    """Parse faster-whisper / whisper.cpp JSON: {"segments": [{start, end, text}]}."""
    data = json.loads(text)
    segs = []
    for item in data.get("segments", []):
        t = str(item.get("text", "")).strip()
        if t:
            segs.append(Segment(float(item["start"]), float(item["end"]), t))
    return segs


def parse_transcript(text: str) -> list[Segment]:
    stripped = text.lstrip()
    if stripped.startswith("{"):
        try:
            return parse_whisper_json(stripped)
        except (ValueError, KeyError, TypeError):
            pass
    if "-->" in text:
        return parse_srt(text)
    if any(_TS_LINE.match(ln) for ln in text.splitlines() if ln.strip()):
        return parse_timestamped(text)
    return parse_plain(text)


# ---------------------------------------------------------------- scoring

_SIGNALS: list[tuple[re.Pattern, float, str]] = [
    (re.compile(r"\d"), 3.0, "hard number"),
    (re.compile(r"[?？]"), 2.0, "question hook"),
    (re.compile(r"\b(best|worst|first|never|always|biggest|fastest)\b|最|第一|绝不|永远", re.I), 2.0, "superlative"),
    (re.compile(r"\b(but|however|actually|instead)\b|但是|其实|反而|却", re.I), 2.0, "contrast turn"),
    (re.compile(r"\b(how|step|ways|tips|mistake)\b|方法|步骤|技巧|错误|办法", re.I), 2.0, "how-to / lesson"),
    (re.compile(r"\b(free|save|cheap)\b|\$|免费|省钱|白送|送", re.I), 2.0, "value / saving"),
    (re.compile(r"\b(amazing|shocking|secret|crazy)\b|震惊|秘密|惊人|后悔", re.I), 1.5, "emotional charge"),
    (re.compile(r"\b(you|your)\b|你", re.I), 1.0, "talks to viewer"),
]

_STARTS_WEAK = re.compile(
    r"^(and|but|so|or|it|this|that|they|he|she)\b|^(而且|所以|但是|它|他|她)", re.I
)


def score_segment(text: str) -> tuple[float, list[str]]:
    score, why = 0.0, []
    for pat, weight, label in _SIGNALS:
        if pat.search(text):
            score += weight
            why.append(label)
    if len(text.split()) <= 3 and not re.search(r"[一-鿿]", text):
        score -= 2.0
    return score, why


# ---------------------------------------------------------------- planning

@dataclass
class Clip:
    rank: int
    start: float
    end: float
    score: float
    hook: str
    title: str
    caption: str
    reasons: list[str] = field(default_factory=list)
    segments: list[Segment] = field(default_factory=list)

    @property
    def seconds(self) -> float:
        return round(self.end - self.start, 1)


def _fmt_ts(sec: float) -> str:
    sec = int(round(sec))
    return f"{sec // 60:02d}:{sec % 60:02d}"


def _title_from(text: str) -> str:
    t = text.strip().rstrip(".。")
    return (t[:77] + "…") if len(t) > 78 else t


def plan_clips(segments: list[Segment], top: int = 5,
               min_seconds: float = 15.0, max_seconds: float = 60.0,
               min_score: float = 0.0) -> list[Clip]:
    if not segments:
        return []
    scored = [score_segment(s.text) for s in segments]
    candidates: list[tuple[float, int, int, list[str]]] = []
    for i in range(len(segments)):
        total, reasons = 0.0, []
        for j in range(i, len(segments)):
            total += scored[j][0]
            reasons.extend(scored[j][1])
            dur = segments[j].end - segments[i].start
            if dur > max_seconds:
                break
            if dur >= min_seconds:
                bonus = 0.0
                if not _STARTS_WEAK.match(segments[i].text):
                    bonus += 1.5  # self-contained opening
                if re.search(r"[.!?。！？]$", segments[j].text.strip()):
                    bonus += 1.0  # clean ending
                candidates.append((total + bonus, i, j, reasons.copy()))
    candidates.sort(key=lambda c: -c[0])
    chosen: list[tuple[float, int, int, list[str]]] = []
    used: list[tuple[float, float]] = []
    for score, i, j, reasons in candidates:
        if score < min_score:
            continue
        s, e = segments[i].start, segments[j].end
        overlap = any(min(e, ue) - max(s, us) > 2.0 for us, ue in used)
        if overlap:
            continue
        chosen.append((score, i, j, reasons))
        used.append((s, e))
        if len(chosen) >= top:
            break
    chosen.sort(key=lambda c: segments[c[1]].start)
    clips: list[Clip] = []
    for rank, (score, i, j, reasons) in enumerate(chosen, 1):
        window = segments[i:j + 1]
        hook_seg = max(window, key=lambda s: score_segment(s.text)[0])
        hook = hook_seg.text.strip()
        title = _title_from(hook)
        caption = (f"{title} — full breakdown in the long video. "
                   f"Clip {rank} · {_fmt_ts(window[0].start)}–{_fmt_ts(window[-1].end)} "
                   f"#AI #Shorts #ClipForge")
        clips.append(Clip(rank=rank, start=window[0].start, end=window[-1].end,
                          score=round(score, 1), hook=hook, title=title,
                          caption=caption,
                          reasons=sorted(set(reasons)),
                          segments=list(window)))
    return clips
