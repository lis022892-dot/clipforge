# Changelog

## 0.5.0 — 2026-12-27

Forge-series handoff release:

- **Misevane storyboard import.** `plan`/`render`/`go` now accept a
  Misevane `storyboard.json` directly: shot dialogue/voiceover becomes
  timed segments (start/end when present, duration-accumulated
  otherwise, visual prompt as fallback beat). Storyboard in, ranked
  highlight clips out.
- **Publish pack.** Every render writes `publish.md` + `publish.json`
  next to the clips: copy-paste title, hook, description and keyword
  hashtags per clip, with clip/cover filenames. `plan --format publish`
  prints the same pack without rendering.
- **`clipforge batch <folder>`** — run `go` on every video with a
  sidecar transcript, one output subfolder per video, resumable
  (finished videos are skipped unless `--force`), one bad video does
  not stop the batch, summary line at the end.
- **Bug fix:** `--join` compilation list included cover jpgs when
  `--cover` was on; concat now takes mp4 pieces only.
- README Forge-series link updated PromptForge -> Misevane.
- 56 tests (6 new).

## 0.4.2 — 2026-12-18

Scoring-quality fix, from the same EP02 real-video test that caught
the 0.4.1 caption bug:

- **Outro/CTA lines no longer win.** "Tell me in the comments…",
  "linked at the end", 评论区告诉我 and friends are full of
  hook-shaped words, so the outro outscored every real passage and
  `clipforge go --top 1` cut the outro. CTA segments now take a
  −6 penalty (labelled in the plan's reasons), EN + ZH patterns.
- **Rank 1 is the best clip.** Plans claimed "ranked by hook score"
  but were ordered chronologically, so clip-01 was merely the
  earliest. Clips now sort by score, as documented.
- **Hooks read as whole sentences.** Subtitle cues split sentences
  and hyphenated words across segments; the hook/title now rejoins
  the split cues ("…prefer AI-generated creator content, down from
  sixty percent in 2023.") instead of showing a lowercase fragment,
  and titles truncate on a word boundary instead of mid-word
  ("…the man who made th…").
- 50 tests (4 new regression tests).

## 0.4.1 — 2026-12-16

- Fix burned captions burying the frame: the ASS `force_style` numbers
  are in PlayRes units and scale with output height, so `FontSize=22`
  rendered as roughly 150px glyphs on a 1080x1920 vertical and covered
  the picture. Caught by cutting a real long video, not the synthetic
  test clip. Now `FontSize=10, MarginV=28`, readable bottom captions on
  vertical and horizontal output, with a regression test.

## 0.4.0 — 2026-12-16

Product upgrade: from planner to finished-shorts pipeline.

- **`clipforge go talk.mp4`** — one command: auto-finds the same-name
  transcript (or transcribes with whisper when installed), plans, and
  renders finished shorts: 9:16 blur-fill vertical, burned captions,
  -14 LUFS loudnorm, cover jpg per clip, Markdown + HTML review plan.
- **Render finishing options** — `--vertical crop|blur`, `--captions`,
  `--loudnorm`, `--cover` on `render`.
- **HTML review page** — `plan --format html`, and `clip-plan.html`
  next to every render: read hooks/titles/captions before posting.
- **`clipforge doctor`** — checks python/ffmpeg/whisper and says
  exactly what works and what to install.
- **Bug fix: late clips rendered empty.** The old two-pass copyts cut
  produced empty files for clips starting late in the source.
  Replaced with single-pass frame-accurate input seeking.
- **Duration guard** — clips past the source end are clamped/skipped
  with a warning instead of producing broken files.
- Version strings unified (`__version__` was stale at 0.3.0). 45 tests.

## 0.3.2 — 2026-12-07

Community-feedback fix #2, from X comments on the v0.3.0 post:

- **`validate_cuts` guard** — every planned cut is checked against
  every word span; a boundary landing inside a spoken word is
  reported, and ends that fell back to the raw segment end (no
  reliable word anchor — word ends before a pause are the shakier
  side) are flagged for a look. Snapping should prevent both;
  this is the belt-and-suspenders check. 40 tests green.

## 0.3.1 — 2026-12-07

Community-feedback fix, from X comments on the v0.3.0 post:

- **Spelled-out numbers now score** — "forty seconds" and "三百块"
  carry the same hook weight as digits. Transcripts often spell
  numbers out, so digit-only scoring missed real hooks. Bare "one"
  stays excluded (too common to mean a number). 39 tests green.

## 0.3.0 — 2026-12-06

The WhisperX contract release: word-level timings now drive where
clips actually cut. Built from the sgwer73 eight-repository study
(WhisperX's data contract; parsing/interpolation/regrouping adapted
from PromptForge's `transcript.py`, same author, MIT). WhisperX
itself stays an external upstream — ClipForge consumes its JSON,
imports nothing.

- **Three-tier JSON sniffing** — WhisperX (words with `score` /
  `speaker`), plain Whisper word JSON, segment-only JSON. Internal
  segments gain `words[]` (word/start/end/score/speaker/interpolated
  flag), `speaker` and `avg_logprob`. Unalignable words are linearly
  interpolated and flagged. SRT / timestamped / plain inputs are
  unchanged.
- **Cut points snap to word boundaries** — start = first reliable
  word − 0.15s (clamped ≥ 0), end = last reliable word + 0.25s
  (clamped before the next segment); never mid-word. Plans record
  the anchoring words (`start_word` / `end_word`, a "Cut points"
  line in Markdown, extra CSV columns).
- **Speaker-change cut signals** — speaker change + ≥0.3s silence
  outranks a plain pause as a seam; sub-2s same-speaker fragments
  merge into neighbours; a question answered by another speaker
  earns a Q&A hook bonus.
- **Confidence downweighting** — words with `score < 0.4` never
  anchor cuts; segments with `avg_logprob < −1.0` score ×0.7 and
  are flagged `low_confidence` (never dropped); segments whose
  words are >30% interpolated fall back to segment timing.
- **Word-regrouped compilation SRT** — hard breaks on speaker /
  sentence / silence, soft limits on characters, duration and
  reading speed; `--speaker-prefix` labels cues `[SPEAKER_00] …`
  (CLI + MCP).
- **`render` two-pass precise cut** — coarse keyframe seek (stream
  copy, timestamps preserved) then a frame-accurate trim; plus a
  silencedetect cross-check that warns when a planned boundary
  lands inside speech beyond the snap tolerance.
- MCP `serverInfo` now reports the real package version.
- 38 tests (18 → 38), including a real-ffmpeg two-pass render +
  silence cross-check round-trip. Demo input:
  `examples/whisperx-sample.json`.

## 0.2.0 — 2026-12-05

- **New: `clipforge render`** — plan and cut real video files with ffmpeg:
  one MP4 per clip, optional stitched `compilation.mp4`, plan saved alongside.
- **New input: Whisper JSON** — faster-whisper / whisper.cpp segment JSON is
  auto-detected and parsed, alongside SRT, timestamped text and plain text.
- **New: `--min-score`** quality floor for `plan` and `render`.
- Full operation guide (`docs/USAGE.md`) and a workflow-first README.
- 18 tests, including a real ffmpeg render round-trip.

## 0.1.0 — 2026-12-05

- Initial release: transcript parsing (SRT / timestamped / plain text with
  speaking-rate estimates), bilingual hook scoring, ranked non-overlapping
  clip windows, Markdown/JSON/CSV/compilation-SRT exports, MCP server
  (`plan_clips`, `clips_compilation_srt`).
