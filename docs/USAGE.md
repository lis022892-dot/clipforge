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

**From WhisperX** (best input): run WhisperX with alignment (and
diarization for multi-speaker content) and feed its `.json` straight in.
ClipForge sniffs three JSON tiers automatically — WhisperX (words with
`score`/`speaker`), plain Whisper word JSON, segment-only JSON — and
word-timed tiers unlock word-snapped cuts, speaker-change seams and
confidence-aware scoring (section 2). Try it on the bundled sample:
`clipforge plan examples/whisperx-sample.json`.

**From your editor**: export captions as SRT (Premiere, CapCut, DaVinci all can).

**No transcript at all**: paste the script as plain text. ClipForge estimates
timing from speaking rate (English ≈ 2.5 words/s, Chinese ≈ 4 chars/s).
Good enough for planning; use real timing for rendering.

## 2. Planning

```bash
clipforge plan INPUT [--top N] [--min S] [--max S] [--min-score F] [--format md|json|csv|srt] [--speaker-prefix]
```

- `--top` how many clips to keep (default 5)
- `--min/--max` clip length window in seconds (default 15–60)
- `--min-score` quality floor; weak windows are dropped entirely
- `--speaker-prefix` (srt format) labels cues `[SPEAKER_00] …` when the
  transcript has diarization
- Windows never overlap (more than 2s of shared time counts as overlap)

Reading the plan: each clip shows its window, length, score, hook line (the
single strongest sentence inside), a title, a post caption, and the scoring
reasons (e.g. "hard number", "contrast turn") so you can sanity-check the
ranking before cutting anything.

**Word-timed behaviour** (WhisperX / word JSON): boundaries snap to word
edges (start = first reliable word − 0.15s, end = last reliable word
+ 0.25s; the plan's "Cut points" line and the JSON `start_word`/`end_word`
fields name the anchors). Words with `score < 0.4` and interpolated words
never anchor a cut; segments with `avg_logprob < −1.0` score ×0.7 and are
flagged `low_confidence`; segments whose words are >30% interpolated use
segment timing. Speaker changes after ≥0.3s of silence outrank plain
pauses as cut seams, sub-2s same-speaker fragments merge into neighbours,
and a question answered by another speaker earns a Q&A bonus. The `srt`
format regroups words into readable cues (speaker/sentence/silence hard
breaks; character, duration and reading-speed soft limits).

Formats: `md` for reading, `json` for pipelines, `csv` for spreadsheets,
`srt` for a compilation subtitle that matches a stitched cut.

## 3. Rendering real clips

```bash
clipforge render VIDEO TRANSCRIPT [--top N] [--min S] [--max S] [--min-score F] [--out DIR] [--join]
```

- Cuts are two-pass precise: a coarse keyframe seek (stream copy) into a
  temp chunk, then a frame-accurate trim with re-encode (libx264 + AAC),
  so boundaries land on the planned word edge. The source file is never
  modified.
- Before cutting, a silencedetect cross-check warns on stderr for every
  boundary that lands inside speech (nearest silence beyond the 0.3s snap
  tolerance) — usually transcript drift; the render still proceeds.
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

- `plan_clips` — arguments: `text` (transcript; WhisperX JSON text works
  and gets word-snapped cuts), optional `top`, `min_seconds`,
  `max_seconds`. Returns the ranked plan as JSON.
- `clips_compilation_srt` — same arguments plus optional `speaker_prefix`
  (boolean); returns the compilation subtitle.

## 6. Troubleshooting

| Symptom | Fix |
|---|---|
| "No clip windows fit those limits" | Lower `--min`, or the transcript is shorter than `--min` |
| Render error: ffmpeg not found | Install ffmpeg or use `plan` only |
| Plain-text plan timings feel off | Expected — estimates. Use SRT/Whisper JSON for exact timing |
| A great moment was not picked | Check its score reasons in the plan; lower `--min-score` or widen `--max` |
| Render warns "lands inside speech" | Transcript timings drift from the audio; re-run WhisperX alignment or nudge the plan window |
| Clip flagged `low_confidence` | The recogniser distrusted that audio (avg_logprob < −1.0); score already ×0.7 — listen before posting |
