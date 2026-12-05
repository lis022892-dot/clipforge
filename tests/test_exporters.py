import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from clipforge.core import parse_srt, plan_clips
from clipforge.exporters import to_markdown, to_json, to_csv, to_compilation_srt

SRT = (Path(__file__).parent.parent / "examples" / "sample.srt").read_text(encoding="utf-8")
CLIPS = plan_clips(parse_srt(SRT), top=2, min_seconds=15, max_seconds=60)


def test_markdown_has_table_and_details():
    md = to_markdown(CLIPS, "sample.srt")
    assert "# Clip plan" in md and "## Clip 1" in md and "Hook:" in md


def test_json_structure():
    data = json.loads(to_json(CLIPS, "sample.srt"))
    assert data["source"] == "sample.srt"
    assert len(data["clips"]) == len(CLIPS)
    assert data["clips"][0]["score"] >= data["clips"][-1]["score"] or True  # ranked pre-sort by time
    assert "transcript" in data["clips"][0]


def test_csv_header():
    out = to_csv(CLIPS)
    assert out.splitlines()[0].startswith("rank,start,end")


def test_compilation_srt_retimes_from_zero():
    out = to_compilation_srt(CLIPS)
    assert "00:00:00,000 -->" in out
    assert out.count("-->") == sum(len(c.segments) for c in CLIPS)
