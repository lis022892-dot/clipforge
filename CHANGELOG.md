# Changelog

## 0.1.0 — 2026-12-05
- Transcript parsing: SRT, timestamped text, plain text (speaking-rate timing).
- Hook scoring (bilingual EN/中文 signals: hard numbers, questions, superlatives,
  contrast turns, how-to, value/saving, emotional charge, viewer address).
- Ranked non-overlapping clip windows (15–60s by default) with hook line,
  title, post caption and "why it works" reasons.
- Exporters: Markdown plan, JSON, CSV, compilation SRT (clips retimed back-to-back).
- MCP server (stdio JSON-RPC) with `plan_clips` and `clips_compilation_srt`.
- Zero dependencies; Python 3.10+ standard library only.
