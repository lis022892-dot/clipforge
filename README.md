# ClipForge 🔪

**English** | [中文版](README.zh.md) | [日本語版](README.ja.md)

[![CI](https://github.com/lis022892-dot/clipforge/actions/workflows/ci.yml/badge.svg)](https://github.com/lis022892-dot/clipforge/actions/workflows/ci.yml)

**Turn one long video into a week of shorts — plan them, then actually cut them.**

ClipForge reads a long video's transcript, scores every passage for short-form
hook potential (hard numbers, questions, contrast turns, how-tos, savings,
emotional charge), and produces a ranked, non-overlapping clip plan with a
hook line, title, post caption and "why it works" reasons for each clip.
With `render`, it goes further and **cuts the real video files for you**
(via your system ffmpeg). Local-first, zero Python dependencies, bilingual
(English + Chinese) out of the box.

> ClipForge works only on media and transcripts you provide. It downloads,
> scrapes and uploads nothing, and never modifies your source video.

> **Part of the Forge series** — before shooting, plan the storyboard with [PromptForge AI](https://github.com/lis022892-dot/promptforge-ai).

## The full workflow

```
1. Get a transcript      2. Plan            3. Review / export        4. Cut            5. Post
─────────────────────    ───────────────    ──────────────────────    ──────────────    ─────────────
YouTube Studio           clipforge plan     Markdown plan             clipforge render  title +
captions download,       ranks the best     JSON / CSV for            cuts clip-01.mp4  caption from
Whisper / faster-        15–60s windows     spreadsheets,             … per clip, plus  the plan,
whisper JSON, or         that never         compilation SRT           compilation.mp4 hashtags
your own SRT             overlap            for your editor           if you ask      included
```

## Install

```bash
pip install git+https://github.com/lis022892-dot/clipforge
# optional, only needed for `render`: install ffmpeg (https://ffmpeg.org/download.html)
```

Requires Python 3.10+. No third-party Python packages.

## Step 1 — get a transcript (any one of these)

| Source | Format ClipForge accepts |
|---|---|
| YouTube Studio → Subtitles → Download | `.srt` |
| WhisperX (alignment + diarization) | its `.json` output — **best input**: word timings, speakers and confidence drive word-snapped cuts (see below) |
| Whisper / faster-whisper / whisper.cpp | its `.json` output (word-level if present, else segments with start/end/text) |
| Your editor's caption export | `.srt` |
| A text file with `[00:12]` or `00:12` line starts | timestamped text |
| A plain script with no timing at all | plain text — timing is estimated from speaking rate (EN ≈ 2.5 words/s, CJK ≈ 4 chars/s) |

## Fastest path — one command

```bash
clipforge go talk.mp4            # transcript auto-found (talk.srt/.json/.txt)
clipforge go talk.mp4 talk.srt   # or pass it explicitly
clipforge doctor                 # check python / ffmpeg / whisper first
```

`go` plans and renders finished shorts into `clips/`: 9:16 blur-fill
vertical (nothing cut off), burned captions, -14 LUFS loudnorm, a
cover jpg per clip, plus `clip-plan.md` and a `clip-plan.html` review
page. No transcript and no whisper installed? It tells you exactly
what to add instead of failing cryptically.

## Step 2 — plan the clips

```bash
clipforge plan talk.srt                      # ranked Markdown plan
clipforge plan talk.srt --top 3              # keep only the best 3
clipforge plan talk.srt --min 20 --max 45    # custom window length
clipforge plan talk.srt --min-score 20       # drop weak clips
clipforge plan talk.srt --format json        # md | json | csv | srt
clipforge plan talk.json --format srt --speaker-prefix   # [SPEAKER_00] cue labels
```

### Word-timed input (WhisperX / Whisper JSON) cuts better

When the transcript carries word timings, ClipForge uses them:

- **Cuts snap to word boundaries** — a clip opens 0.15s before its first
  word and closes 0.25s after its last, so no word is ever sliced in
  half. The plan records which words anchor each boundary.
- **Speaker changes are cut signals** — a new speaker after a ≥0.3s
  pause is the strongest natural seam and outranks a plain pause;
  sub-2s same-speaker fragments merge into their neighbours, and a
  question answered by a different speaker earns a hook bonus.
- **Confidence is respected** — words scored < 0.4 (or interpolated
  because WhisperX could not align them) never anchor a cut; segments
  with `avg_logprob < −1.0` keep their place but score ×0.7 and are
  flagged `low_confidence`; a segment whose words are >30%
  interpolated falls back to segment timing.
- **Compilation SRT regroups words** into readable cues (hard breaks
  on speaker/sentence/silence, soft limits on length and reading
  speed) instead of one cue per segment.

The `srt` format is a *compilation subtitle*: all chosen clips retimed
back-to-back, ready to import into Premiere / CapCut / DaVinci next to a
stitched cut.

## Step 3 — cut the real video

```bash
clipforge render talk.mp4 talk.srt --top 3 --out clips/
clipforge render talk.mp4 talk.srt --top 3 --out clips/ --join
clipforge render talk.mp4 talk.srt --vertical blur --captions --loudnorm --cover
```

Produces in `clips/`:

- `clip-01.mp4`, `clip-02.mp4`, … — one file per planned clip. Cuts are
  frame-accurate (input seeking with re-encode), so boundaries land on
  the planned word edge, not the nearest keyframe.
  A silencedetect cross-check warns on stderr when a planned boundary
  lands inside speech — the tell-tale of transcript timing drift.
- `compilation.mp4` — with `--join`, all clips stitched in ranked order
- `clip-plan.md` — the plan that produced them (titles + captions inside)

## Step 4 — post

Each clip in the plan already carries a title and a ready-to-paste caption
with hashtags. Post the files from step 3 with the text from the plan.

## MCP server (for AI agents)

```bash
clipforge mcp    # stdio JSON-RPC
```

Tools: `plan_clips` (transcript text → ranked clip plan as JSON) and
`clips_compilation_srt` (→ compilation subtitle, optional
`speaker_prefix`). Both accept WhisperX JSON text and apply the same
word-snapping. Works with Claude Code, Cursor and other MCP clients.

## Honest limitations

- Hook scoring is transparent heuristics, not a neural model — it is fast,
  offline and explainable, and it will sometimes rank a merely-good line
  above a great one. The reasons column tells you *why* each clip scored,
  so you can overrule it in seconds.
- Plain-text timing is an estimate from average speaking rates.
- `render` needs a system ffmpeg; planning and MCP work without it.

## Development

```bash
pip install -e . pytest
python -m pytest tests/ -q
```

MIT licensed. See [docs/USAGE.md](docs/USAGE.md) for the full operation
guide and [CHANGELOG.md](CHANGELOG.md) for release notes.
