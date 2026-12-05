# Changelog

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
