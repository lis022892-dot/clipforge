"""ClipForge MCP server — stdio JSON-RPC 2.0, standard library only.

Tools:
  plan_clips            transcript text -> ranked clip plan (markdown)
  clips_compilation_srt transcript text -> all clips retimed into one SRT
"""
from __future__ import annotations

import json
import sys

from . import __version__
from .core import parse_transcript, plan_clips
from .exporters import to_markdown, to_compilation_srt

TOOLS = [
    {"name": "plan_clips",
     "description": "Rank short-clip candidates in a long transcript (SRT, WhisperX/Whisper JSON with word timings and speakers, timestamped or plain text). Word-timed input snaps cut points to word boundaries.",
     "inputSchema": {"type": "object", "properties": {
         "text": {"type": "string"},
         "top": {"type": "integer", "default": 5},
         "min_seconds": {"type": "number", "default": 15},
         "max_seconds": {"type": "number", "default": 60}},
      "required": ["text"]}},
    {"name": "clips_compilation_srt",
     "description": "Return the top clips retimed back-to-back as one compilation SRT. Word-timed input gets word-level cue regrouping; speaker_prefix labels cues with [SPEAKER] when diarization exists.",
     "inputSchema": {"type": "object", "properties": {
         "text": {"type": "string"},
         "top": {"type": "integer", "default": 5},
         "speaker_prefix": {"type": "boolean", "default": False}},
      "required": ["text"]}},
]


def _plan(text: str, top: int = 5, min_s: float = 15, max_s: float = 60):
    return plan_clips(parse_transcript(text), top=top,
                      min_seconds=min_s, max_seconds=max_s)


def handle(req: dict) -> dict | None:
    method, rid = req.get("method"), req.get("id")
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": rid, "result": {
            "protocolVersion": "2024-11-05",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "clipforge", "version": __version__}}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": rid, "result": {"tools": TOOLS}}
    if method == "tools/call":
        name = req["params"]["name"]
        a = req["params"].get("arguments", {})
        if name == "plan_clips":
            clips = _plan(a["text"], a.get("top", 5),
                          a.get("min_seconds", 15), a.get("max_seconds", 60))
            out = to_markdown(clips, "mcp-input")
        elif name == "clips_compilation_srt":
            out = to_compilation_srt(_plan(a["text"], a.get("top", 5)),
                                     speaker_prefix=bool(a.get("speaker_prefix", False)))
        else:
            return {"jsonrpc": "2.0", "id": rid,
                    "error": {"code": -32601, "message": f"unknown tool {name}"}}
        return {"jsonrpc": "2.0", "id": rid,
                "result": {"content": [{"type": "text", "text": out}]}}
    if rid is not None:
        return {"jsonrpc": "2.0", "id": rid,
                "error": {"code": -32601, "message": f"unknown method {method}"}}
    return None


def serve(stdin=None, stdout=None) -> None:
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            resp = handle(json.loads(line))
        except Exception as exc:  # keep the server alive on bad input
            resp = {"jsonrpc": "2.0", "id": None,
                    "error": {"code": -32700, "message": str(exc)}}
        if resp is not None:
            stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            stdout.flush()
