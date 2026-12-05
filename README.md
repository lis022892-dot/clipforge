# ClipForge 🔪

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
| Whisper / faster-whisper / whisper.cpp | its `.json` output (segments with start/end/text) |
| Your editor's caption export | `.srt` |
| A text file with `[00:12]` or `00:12` line starts | timestamped text |
| A plain script with no timing at all | plain text — timing is estimated from speaking rate (EN ≈ 2.5 words/s, CJK ≈ 4 chars/s) |

## Step 2 — plan the clips

```bash
clipforge plan talk.srt                      # ranked Markdown plan
clipforge plan talk.srt --top 3              # keep only the best 3
clipforge plan talk.srt --min 20 --max 45    # custom window length
clipforge plan talk.srt --min-score 20       # drop weak clips
clipforge plan talk.srt --format json        # md | json | csv | srt
```

The `srt` format is a *compilation subtitle*: all chosen clips retimed
back-to-back, ready to import into Premiere / CapCut / DaVinci next to a
stitched cut.

## Step 3 — cut the real video

```bash
clipforge render talk.mp4 talk.srt --top 3 --out clips/
clipforge render talk.mp4 talk.srt --top 3 --out clips/ --join
```

Produces in `clips/`:

- `clip-01.mp4`, `clip-02.mp4`, … — one file per planned clip, cut at the
  exact planned timestamps (re-encoded, so cuts are frame-accurate)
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
`clips_compilation_srt` (→ compilation subtitle). Works with Claude Code,
Cursor and other MCP clients.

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
