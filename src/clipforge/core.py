"""Transcript parsing + clip scoring — deterministic, offline, zero dependencies.

Input: SRT subtitles, WhisperX / Whisper JSON (word-level timings,
speakers and confidence when present), timestamped text
([mm:ss] / mm:ss lines), or plain text (timing estimated from
speaking rate). Output: ranked, non-overlapping clip candidates
with hook lines, titles and posting captions. When word timings
exist, clip boundaries snap to word edges — never mid-word — and
speaker changes become first-class cut signals.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from .transcript import (
    INTERPOLATED_FALLBACK_RATIO,
    LOW_LOGPROB,
    Word,
    interpolated_ratio,
    parse_segment_words,
    sniff_source,
)

# Snap pads: a clip opens a breath before its first word and
# closes a breath after its last word.
SNAP_START_PAD = 0.15
SNAP_END_PAD = 0.25
SPEAKER_CHANGE_MIN_GAP = 0.3
FRAGMENT_MAX_SECONDS = 2.0
LOW_CONFIDENCE_FACTOR = 0.7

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
    words: list[Word] = field(default_factory=list)
    speaker: str | None = None
    avg_logprob: float | None = None
    source: str = "text"  # whisperx | whisper-words | segment | text

    @property
    def seconds(self) -> float:
        return max(0.0, self.end - self.start)

    @property
    def low_confidence(self) -> bool:
        """Transcription the recogniser itself distrusted: hook
        score is downweighted, the segment is flagged, never dropped."""
        return self.avg_logprob is not None and self.avg_logprob < LOW_LOGPROB

    @property
    def word_timing_trusted(self) -> bool:
        """May cut points snap on this segment's word timings?
        No words, or too many interpolated ones, means segment-level
        timing is the honest fallback."""
        return bool(self.words) and interpolated_ratio(self.words) <= INTERPOLATED_FALLBACK_RATIO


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
    """Parse Whisper-family JSON in three sniffed tiers:

    WhisperX (words with score/speaker) → plain Whisper word JSON →
    segment-only JSON (faster-whisper / whisper.cpp). Word timings
    are interpolated where missing; segment text, speaker and
    avg_logprob ride along for scoring and cut snapping."""
    data = json.loads(text)
    if not isinstance(data, dict) or not isinstance(data.get("segments"), list):
        raise ValueError("expected an object with a 'segments' list")
    source = sniff_source(data)
    segs: list[Segment] = []
    for item in data["segments"]:
        t = str(item.get("text", "")).strip()
        words = parse_segment_words(item, source) if source != "segment" else []
        if not t and words:
            t = " ".join(w.text for w in words)
        if not t:
            continue
        speaker = item.get("speaker") or (words[0].speaker if words else None)
        logprob = item.get("avg_logprob")
        segs.append(Segment(
            float(item["start"]), float(item["end"]), t,
            words=words, speaker=speaker,
            avg_logprob=float(logprob) if logprob is not None else None,
            source=source))
    return segs


def parse_misevane_storyboard(text: str) -> list[Segment]:
    """Parse a Misevane storyboard.json into timed segments.

    Accepts {"shots": [{...}, ...]} where each shot may carry
    start/end seconds, or a duration (timing then accumulates from
    0), and dialogue under dialogue/voiceover/line/text. Shots with
    no dialogue fall back to their visual prompt so highlight
    selection still sees the beat. This is the Misevane -> ClipForge
    handoff: plan/render/go accept storyboard.json directly."""
    data = json.loads(text)
    shots = data.get("shots") if isinstance(data, dict) else None
    if not isinstance(shots, list) or not shots:
        raise ValueError("expected an object with a non-empty 'shots' list")
    segs: list[Segment] = []
    cursor = 0.0
    for shot in shots:
        if not isinstance(shot, dict):
            continue
        dur = shot.get("duration", shot.get("seconds", 5.0))
        start = float(shot.get("start", cursor))
        end = float(shot.get("end", start + float(dur)))
        if end <= start:
            end = start + float(dur)
        cursor = end
        line = ""
        for key in ("dialogue", "voiceover", "line", "text", "caption"):
            if shot.get(key):
                line = str(shot[key]).strip()
                break
        if not line:
            for key in ("visual_prompt", "prompt", "description", "action"):
                if shot.get(key):
                    line = str(shot[key]).strip()
                    break
        if line:
            segs.append(Segment(start, end, line, source="misevane"))
    if not segs:
        raise ValueError("storyboard shots carry no dialogue or prompt text")
    return segs


def parse_transcript(text: str) -> list[Segment]:
    stripped = text.lstrip()
    if stripped.startswith("{"):
        try:
            return parse_misevane_storyboard(stripped)
        except (ValueError, KeyError, TypeError):
            pass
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
    # Spelled-out numbers ("forty seconds", "三百块") carry the same
    # hook weight as digits; transcripts often spell numbers out.
    # Bare "one" is excluded (too common); it counts with a unit.
    (re.compile(
        r"\b(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)"
        r"(?:[- ](?:one|two|three|four|five|six|seven|eight|nine))?\b"
        r"|\b(?:two|three|four|five|six|seven|eight|nine|ten|eleven|"
        r"twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|"
        r"nineteen|hundred|thousand|million|billion|dozen)\b"
        r"|\b(?:one|two|three|four|five|six|seven|eight|nine|ten)\s+"
        r"(?:percent|dollars?|seconds?|minutes?|hours?|days?|times|fps|"
        r"frames?|points?)\b"
        r"|[零一二三四五六七八九十百千万亿两]+"
        r"(?:个|秒|分钟|小时|元|块|倍|人|次|天|年|月|帧|%|％)",
        re.I), 3.0, "spelled number"),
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

# Outro / call-to-action lines ("tell me in the comments", "linked at
# the end", 评论区告诉我…) are full of hook-shaped words — questions,
# superlatives, "you" — so raw signal scoring ranked a real video's
# outro as its best clip (EP02 real-video test, 2026-12-16). A CTA
# makes a terrible standalone short: penalize it hard enough that a
# window built on CTAs cannot beat a window built on substance.
_CTA = re.compile(
    r"\b(subscribe|unsubscribe|smash (?:that )?like|hit (?:the )?bell"
    r"|tell me in the comments|comments below|leave a comment"
    r"|thanks for watching|thank you for watching"
    r"|see you (?:in )?(?:the )?next|next (?:video|episode)"
    r"|linked at the end|link(?:ed)? in the description"
    r"|if you missed|follow me|check out the (?:video|one) linked)\b"
    r"|评论区|点赞关注|一键三连|感谢(?:观看|收看)|下期见|下个视频"
    r"|记得关注|关注我|点个关注",
    re.I,
)
CTA_PENALTY = 6.0


def score_segment(text: str) -> tuple[float, list[str]]:
    score, why = 0.0, []
    for pat, weight, label in _SIGNALS:
        if pat.search(text):
            score += weight
            why.append(label)
    if _CTA.search(text):
        score -= CTA_PENALTY
        why.append("outro / CTA (penalized)")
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
    # Word-snapping record: which words anchor the boundaries
    # (None when the input had no trusted word timings).
    snapped: bool = False
    start_word: str | None = None
    end_word: str | None = None
    segment_start: float | None = None  # pre-snap segment boundaries
    segment_end: float | None = None
    low_confidence: bool = False

    @property
    def seconds(self) -> float:
        return round(self.end - self.start, 1)


def _fmt_ts(sec: float) -> str:
    sec = int(round(sec))
    return f"{sec // 60:02d}:{sec % 60:02d}"


def _title_from(text: str) -> str:
    t = text.strip().rstrip(".。")
    if len(t) <= 78:
        return t
    # Cut on a word boundary: a hard character cut produced titles
    # ending mid-word ("…the man who made th…", EP02 test).
    cut = t[:77].rsplit(" ", 1)[0].rstrip(" ,;:—-")
    return (cut or t[:77]) + "…"


def _hook_score(text: str) -> float:
    """Score a segment as the clip's display hook. Beyond raw signal
    score, a hook must read as a complete line: fragments split across
    subtitle cues (ending "thirty-", starting lowercase mid-sentence)
    make broken titles even when their words score well."""
    value = score_segment(text)[0]
    t = text.strip()
    if t.endswith(("-", "—")):
        value -= 4.0  # hyphenated word continues in the next cue
    elif not re.search(r"[.!?。！？]$", t):
        value -= 1.5  # no sentence ending: likely a fragment
    if t[:1].islower():
        value -= 2.0  # starts mid-sentence
    return value


def _hook_text(window: list[Segment], idx: int) -> str:
    """Rebuild the full sentence a cue belongs to. Subtitle cues split
    sentences (and hyphenated words) across segments, so the raw cue
    "generated creator content, down from sixty percent in 2023."
    only reads correctly rejoined with its neighbours. Expand left
    while the previous cue ends hyphenated or this one starts
    lowercase; expand right while this cue ends hyphenated or the
    next starts lowercase. Capped so a run-on cannot swallow a clip."""
    lo = hi = idx
    while lo > 0 and (window[lo - 1].text.strip().endswith(("-", "—"))
                      or window[lo].text.strip()[:1].islower()):
        lo -= 1
    while hi + 1 < len(window) and (
            window[hi].text.strip().endswith(("-", "—"))
            or window[hi + 1].text.strip()[:1].islower()):
        hi += 1
    text = window[lo].text.strip()
    for seg in window[lo + 1:hi + 1]:
        nxt = seg.text.strip()
        text = text + nxt if text.endswith(("-", "—")) else f"{text} {nxt}"
    return text if len(text) <= 200 else window[idx].text.strip()


def _merge_fragments(segments: list[Segment]) -> list[Segment]:
    """Same-speaker fragments under 2s merge into their neighbours.

    A diarized "yeah" or half-sentence should not become its own
    planning unit: it joins the previous segment when the speaker
    matches, else the next one when that matches. Fragments whose
    neighbours are both other speakers (a real interjection) stay.
    Segments without speaker info pass through untouched."""
    if not any(s.speaker for s in segments):
        return segments
    merged: list[Segment] = []
    pending: Segment | None = None  # fragment waiting for a same-speaker next

    def absorb(dst: Segment, src: Segment, *, prepend: bool = False) -> Segment:
        words = (src.words + dst.words) if prepend else (dst.words + src.words)
        text = f"{src.text} {dst.text}" if prepend else f"{dst.text} {src.text}"
        logprob = dst.avg_logprob
        if dst.avg_logprob is not None and src.avg_logprob is not None:
            total = dst.seconds + src.seconds
            logprob = ((dst.avg_logprob * dst.seconds + src.avg_logprob * src.seconds)
                       / total if total else dst.avg_logprob)
        elif src.avg_logprob is not None:
            logprob = src.avg_logprob
        return Segment(min(dst.start, src.start), max(dst.end, src.end), text,
                       words=words, speaker=dst.speaker,
                       avg_logprob=logprob, source=dst.source)

    for seg in segments:
        if pending is not None:
            if seg.speaker == pending.speaker:
                seg = absorb(seg, pending, prepend=True)
            else:
                merged.append(pending)
            pending = None
        is_fragment = (seg.speaker is not None
                       and seg.seconds < FRAGMENT_MAX_SECONDS)
        if is_fragment and merged and merged[-1].speaker == seg.speaker:
            merged[-1] = absorb(merged[-1], seg)
        elif is_fragment:
            pending = seg
        else:
            merged.append(seg)
    if pending is not None:
        merged.append(pending)
    return merged


def _boundary_gap(prev: Segment, nxt: Segment) -> float:
    """Silence between two segments, word-precise when possible."""
    if prev.words and nxt.words:
        return nxt.words[0].start - prev.words[-1].end
    return nxt.start - prev.end


def _is_speaker_change(prev: Segment, nxt: Segment) -> bool:
    return (prev.speaker is not None and nxt.speaker is not None
            and prev.speaker != nxt.speaker
            and _boundary_gap(prev, nxt) >= SPEAKER_CHANGE_MIN_GAP)


def _snap_boundaries(segments: list[Segment], i: int, j: int
                     ) -> tuple[float, float, str | None, str | None]:
    """Snap a window's boundaries to word edges.

    Start = first reliable word's start − 0.15s (clamped ≥ 0 and
    never into the previous segment); end = last reliable word's
    end + 0.25s (clamped before the next segment starts). Words
    with score < 0.4 or interpolated timings never anchor a cut,
    and a boundary segment whose words are >30% interpolated
    falls back to its segment timing. Returns
    (start, end, start_word, end_word); words are None when the
    boundary stayed segment-level."""
    first, last = segments[i], segments[j]
    start, start_word = first.start, None
    if first.word_timing_trusted:
        anchor = next((w for w in first.words if w.reliable), None)
        if anchor is not None:
            start = max(0.0, anchor.start - SNAP_START_PAD)
            if i > 0:
                start = max(start, min(segments[i - 1].end, anchor.start))
            start_word = anchor.text
    end, end_word = last.end, None
    if last.word_timing_trusted:
        anchor = next((w for w in reversed(last.words) if w.reliable), None)
        if anchor is not None:
            end = anchor.end + SNAP_END_PAD
            if j + 1 < len(segments):
                end = min(end, max(anchor.end, segments[j + 1].start))
            end_word = anchor.text
    if end <= start:  # pathological overlap in source timings
        start, end = first.start, last.end
        start_word = end_word = None
    return round(start, 3), round(end, 3), start_word, end_word


def plan_clips(segments: list[Segment], top: int = 5,
               min_seconds: float = 15.0, max_seconds: float = 60.0,
               min_score: float = 0.0) -> list[Clip]:
    if not segments:
        return []
    segments = _merge_fragments(segments)
    scored: list[tuple[float, list[str]]] = []
    for s in segments:
        value, why = score_segment(s.text)
        if s.low_confidence:
            value *= LOW_CONFIDENCE_FACTOR
            why = why + ["low-confidence transcript (score ×0.7)"]
        scored.append((value, why))
    # Cut-signal maps: speaker-change seams outweigh plain pauses,
    # and a question answered by another speaker is a hook shape.
    change_at = {k for k in range(1, len(segments))
                 if _is_speaker_change(segments[k - 1], segments[k])}
    pause_at = {k for k in range(1, len(segments))
                if k not in change_at
                and _boundary_gap(segments[k - 1], segments[k]) >= SPEAKER_CHANGE_MIN_GAP}
    qa_at = {k for k in range(len(segments) - 1)
             if segments[k].text.strip().endswith(("?", "？"))
             and segments[k].speaker is not None
             and segments[k + 1].speaker is not None
             and segments[k].speaker != segments[k + 1].speaker}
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
                window_reasons = list(reasons)
                if not _STARTS_WEAK.match(segments[i].text):
                    bonus += 1.5  # self-contained opening
                if re.search(r"[.!?。！？]$", segments[j].text.strip()):
                    bonus += 1.0  # clean ending
                if i in change_at:
                    bonus += 2.0
                    window_reasons.append("opens at a speaker change")
                elif i in pause_at:
                    bonus += 0.75
                    window_reasons.append("opens after a pause")
                if j + 1 in change_at:
                    bonus += 1.0
                    window_reasons.append("ends at a speaker change")
                if any(k in qa_at for k in range(i, j)):
                    bonus += 2.5
                    window_reasons.append("Q&A exchange")
                candidates.append((total + bonus, i, j, window_reasons))
    candidates.sort(key=lambda c: -c[0])
    chosen: list[tuple[float, int, int, list[str], tuple]] = []
    used: list[tuple[float, float]] = []
    for score, i, j, reasons in candidates:
        if score < min_score:
            continue
        snapped = _snap_boundaries(segments, i, j)
        s, e = snapped[0], snapped[1]
        overlap = any(min(e, ue) - max(s, us) > 2.0 for us, ue in used)
        if overlap:
            continue
        chosen.append((score, i, j, reasons, snapped))
        used.append((s, e))
        if len(chosen) >= top:
            break
    # Rank 1 is the best clip, as every exporter/README already
    # claimed ("ranked by hook score"); chronological order made
    # clip-01 merely the earliest, not the most postable.
    chosen.sort(key=lambda c: -c[0])
    clips: list[Clip] = []
    for rank, (score, i, j, reasons, snapped) in enumerate(chosen, 1):
        window = segments[i:j + 1]
        hook = max((_hook_text(window, k) for k in range(len(window))),
                   key=_hook_score)
        title = _title_from(hook)
        start, end, start_word, end_word = snapped
        caption = (f"{title} — full breakdown in the long video. "
                   f"Clip {rank} · {_fmt_ts(start)}–{_fmt_ts(end)} "
                   f"#AI #Shorts #ClipForge")
        clips.append(Clip(rank=rank, start=start, end=end,
                          score=round(score, 1), hook=hook, title=title,
                          caption=caption,
                          reasons=sorted(set(reasons)),
                          segments=list(window),
                          snapped=start_word is not None or end_word is not None,
                          start_word=start_word, end_word=end_word,
                          segment_start=window[0].start,
                          segment_end=window[-1].end,
                          low_confidence=any(s.low_confidence for s in window)))
    return clips


def validate_cuts(clips: list[Clip], segments: list[Segment],
                  eps: float = 0.02) -> list[str]:
    """Reject cuts that land inside a spoken word.

    Snapping should make this impossible when word timings are
    trusted, but plans built from untrusted or word-less input fall
    back to segment boundaries, and pathological source timings can
    still put a boundary mid-word. This is the belt-and-suspenders
    check: every clip start/end is tested against every word span,
    and any boundary strictly inside a word (beyond `eps`) is
    reported. Clips whose end fell back to the raw segment end
    while words exist are also flagged — word ends before a pause
    are the shakier side, so an unanchored end deserves a look.
    Returns human-readable violations; empty means clean."""
    words = [w for s in segments for w in s.words]
    problems: list[str] = []
    for clip in clips:
        for label, t in (("start", clip.start), ("end", clip.end)):
            for w in words:
                if w.start + eps < t < w.end - eps:
                    problems.append(
                        f"clip #{clip.rank} {label} {t:.3f}s lands inside "
                        f"word {w.text!r} ({w.start:.3f}–{w.end:.3f}s)")
                    break
        if words and clip.end_word is None and clip.segments:
            problems.append(
                f"clip #{clip.rank} end {clip.end:.3f}s is not anchored "
                "to a reliable word (fell back to segment end)")
    return problems
