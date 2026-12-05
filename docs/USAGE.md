# ClipForge usage

## Plan clips from subtitles
```bash
clipforge plan examples/sample.srt --top 5
clipforge plan examples/sample.srt --format json
clipforge plan examples/sample.srt --format srt   # compilation cut, retimed
clipforge plan examples/sample.srt --format csv
```

## Plan clips from plain text (no timestamps)
Timing is estimated from speaking rate (EN ~2.5 words/s, Chinese ~4 chars/s):
```bash
clipforge plan script.txt --min 20 --max 45 --top 3
```

## How scoring works
Every sentence is scored on hook signals: hard numbers, questions,
superlatives, contrast turns ("but actually…"), how-to / lesson words,
value & saving, emotional charge, and direct viewer address. Windows of
`--min`..`--max` seconds are ranked by total score, with bonuses for a
self-contained opening and a clean sentence ending. Top windows are picked
greedily with no overlaps.

## MCP server
```bash
clipforge mcp
```
Tools: `plan_clips`, `clips_compilation_srt`. See README for client config.
