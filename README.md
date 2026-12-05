# ClipForge 🔪

**Local-first clip planner: turn a long video's transcript into ranked short-clip candidates — hook line, title, post caption and a ready-to-cut compilation SRT.**
No API key. No network. No model download. Pure Python standard library.

把长视频的字幕稿丢进来，它按“钩子强度”挑出最值得切成短视频的片段：起止时间、标题、发布文案一并给齐。

![CI](https://github.com/lis022892-dot/clipforge/actions/workflows/ci.yml/badge.svg)

## Why this, why now (Dec 2026)

AI video repurposing is one of the fastest-growing corners of GitHub — clip
tools gained ~57% in ten days in December 2026 — but the popular ones are
cloud services that want your footage and a subscription. ClipForge is the
local-first take: it never touches your video at all. It reads the
**transcript** (SRT, timestamped text, or plain script), scores every
sentence for hook strength, and hands you a cutting plan you can execute in
any editor in minutes.

## Features

- 🎬 **Clip planner** — ranked, non-overlapping windows (15–60s by default),
  each with start/end, duration and hook score
- 🪝 **Hook scoring, bilingual (EN / 中文)** — hard numbers, questions,
  superlatives, contrast turns, how-to signals, value/saving, emotional
  charge, direct viewer address; every clip lists *why* it scored
- ✍️ **Titles & post captions** generated per clip, ready to paste
- 🎞️ **Compilation SRT** — all clips retimed back-to-back into one valid
  SRT, so a compilation cut is a single import in your editor
- 📤 **Exports** — Markdown plan, JSON, CSV shot list, compilation SRT
- 🔌 **MCP server** — 2 tools (`plan_clips`, `clips_compilation_srt`) over
  stdio JSON-RPC, ready for any MCP client
- 📦 **Zero dependencies** — Python 3.10+ standard library only

## Quick start

```bash
pip install -e .

# 1) Plan clips from subtitles
clipforge plan examples/sample.srt --top 5

# 2) Other formats
clipforge plan examples/sample.srt --format srt
clipforge plan examples/sample.srt --format json

# 3) Plain script, custom window
clipforge plan script.txt --min 20 --max 45 --top 3

# 4) Run as an MCP server
clipforge mcp
```

Full guide: [docs/USAGE.md](docs/USAGE.md)

MCP client config:
```json
{
  "mcpServers": {
    "clipforge": { "command": "clipforge", "args": ["mcp"] }
  }
}
```

## Example output (abridged)

```text
| # | Window | Seconds | Score | Title |
|---|--------|---------|-------|-------|
| 1 | 00:14–00:48 | 34.0 | 18.5 | Here is the shocking number: the 3B active model scored 149… |
- Hook: Here is the shocking number: the 3B active model scored 149, while the giant scored 127.
- Why it works: hard number, emotional charge, contrast turn, how-to / lesson
```

## Safety & legality

- **Your content only**: ClipForge plans cuts of transcripts *you* provide.
  It downloads nothing, scrapes nothing, and uploads nothing.
- It does not repost, watermark-remove, or redistribute anyone's video —
  it outputs timestamps and text, not media.
- All sample content is original. MIT licensed — use it, fork it, ship it.

## Roadmap

- [ ] Word-level timing input (Whisper JSON) for frame-accurate windows
- [ ] Optional OpenAI-compatible endpoint for richer titles (bring your own key, off by default)
- [ ] HTML clip-plan preview page

## Contributing

Run the tests before you push:
```bash
python -m pytest tests/ -q
```

## Changelog

See [CHANGELOG.md](CHANGELOG.md). Current version: **0.1.0**.

## License

MIT © 2026 ClipForge Contributors
