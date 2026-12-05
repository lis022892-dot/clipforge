import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from clipforge.mcp_server import handle

SRT = (Path(__file__).parent.parent / "examples" / "sample.srt").read_text(encoding="utf-8")


def test_tools_list():
    resp = handle({"method": "tools/list", "id": 1})
    names = [t["name"] for t in resp["result"]["tools"]]
    assert names == ["plan_clips", "clips_compilation_srt"]


def test_plan_clips_call():
    resp = handle({"method": "tools/call", "id": 2,
                   "params": {"name": "plan_clips",
                              "arguments": {"text": SRT, "top": 2}}})
    text = resp["result"]["content"][0]["text"]
    assert "# Clip plan" in text


def test_unknown_tool_errors():
    resp = handle({"method": "tools/call", "id": 3,
                   "params": {"name": "nope", "arguments": {}}})
    assert resp["error"]["code"] == -32601
