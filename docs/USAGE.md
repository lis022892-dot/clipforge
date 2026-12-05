# ClipForge — full operation guide

## 0. What you need

- Python 3.10+
- (Optional) ffmpeg on PATH — only for `clipforge render`
- A transcript of your long video (see step 1) and, for rendering, the video file itself

## 1. Getting a transcript

**From YouTube**: Studio → Videos → select video → Subtitles → ⋮ → Download → `.srt`.

**From Whisper** (local, free): `whisper talk.mp4 --output_format json` or
faster-whisper / whisper.cpp equivalents. Feed the `.json` file straight to
ClipForge — no conversion needed.

**From your editor**: export captions as SRT (Premiere, CapCut, DaVinci all can).

**No transcript at all**: paste the script as plain text. ClipForge estimates
timing from speaking rate (English ≈ 2.5 words/s, Chinese ≈ 4 chars/s).
Good enough for planning; use real timing for rendering.

## 2. Planning

```bash
clipforge plan INPUT [--top N] [--min S] [--max S] [--min-score F] [--format md|json|csv|srt]
```

- `--top` how many clips to keep (default 5)
- `--min/--max` clip length window in seconds (default 15–60)
- `--min-score` quality floor; weak windows are dropped entirely
- Windows never overlap (more than 2s of shared time counts as overlap)

Reading the plan: each clip shows its window, length, score, hook line (the
single strongest sentence inside), a title, a post caption, and the scoring
reasons (e.g. "hard number", "contrast turn") so you can sanity-check the
ranking before cutting anything.

Formats: `md` for reading, `json` for pipelines, `csv` for spreadsheets,
`srt` for a compilation subtitle that matches a stitched cut.

## 3. Rendering real clips

```bash
clipforge render VIDEO TRANSCRIPT [--top N] [--min S] [--max S] [--min-score F] [--out DIR] [--join]
```

- Cuts are re-encoded (libx264 + AAC) so start/end land exactly on the
  planned timestamps; the source file is never modified.
- Output: `clip-NN.mp4` per clip, `clip-plan.md`, and `compilation.mp4`
  when `--join` is passed.
- If ffmpeg is missing you get a clear error and can fall back to `plan`
  plus manual cutting in your editor using the same timestamps.

## 4. Posting checklist

1. Take `clip-NN.mp4` (or `compilation.mp4`).
2. Title and caption: copy from `clip-plan.md` — hashtags included.
3. If your platform wants subtitles, import the compilation SRT from
   `clipforge plan ... --format srt`, or burn captions in your editor.

## 5. MCP usage

Run `clipforge mcp` and connect any MCP client. Tools:

- `plan_clips` — arguments: `text` (transcript), optional `top`, `min_seconds`,
  `max_seconds`. Returns the ranked plan as JSON.
- `clips_compilation_srt` — same arguments; returns the compilation subtitle.

## 6. Troubleshooting

| Symptom | Fix |
|---|---|
| "No clip windows fit those limits" | Lower `--min`, or the transcript is shorter than `--min` |
| Render error: ffmpeg not found | Install ffmpeg or use `plan` only |
| Plain-text plan timings feel off | Expected — estimates. Use SRT/Whisper JSON for exact timing |
| A great moment was not picked | Check its score reasons in the plan; lower `--min-score` or widen `--max` |
