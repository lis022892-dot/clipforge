"""v0.5.0: Misevane storyboard import, publish pack, batch mode."""
import json

from clipforge.cli import main
from clipforge.core import parse_misevane_storyboard, parse_transcript, plan_clips
from clipforge.exporters import hashtags_for, publish_entries, to_publish_json

STORYBOARD = json.dumps({"title": "demo", "shots": [
    {"duration": 8, "dialogue": "Nobody tells you this trick saves 40 percent."},
    {"duration": 8, "voiceover": "The secret is batching every render overnight."},
    {"duration": 8, "visual_prompt": "close-up, hands on keyboard, neon light"},
    {"start": 24, "end": 34, "line": "Results doubled in seven days, here is proof."},
]})


def test_storyboard_parses_with_accumulated_timing():
    segs = parse_misevane_storyboard(STORYBOARD)
    assert [s.start for s in segs] == [0, 8, 16, 24]
    assert segs[1].text.startswith("The secret")
    assert segs[2].source == "misevane"  # prompt fallback beat kept


def test_parse_transcript_detects_storyboard():
    segs = parse_transcript(STORYBOARD)
    assert len(segs) == 4
    clips = plan_clips(segs, top=2, min_seconds=10, max_seconds=40)
    assert clips


def test_publish_pack_entries_and_hashtags():
    segs = parse_transcript(STORYBOARD)
    clips = plan_clips(segs, top=2, min_seconds=10, max_seconds=40)
    entries = publish_entries(clips)
    assert entries[0]["file"] == "clip-01.mp4"
    assert entries[0]["cover"] == "clip-01-cover.jpg"
    assert entries[0]["hashtags"]
    assert all(t.startswith("#") for t in entries[0]["hashtags"])
    data = json.loads(to_publish_json(clips, "storyboard.json"))
    assert data["clips"][0]["title"]


def test_hashtags_skip_stopwords():
    segs = parse_transcript(STORYBOARD)
    clips = plan_clips(segs, top=1, min_seconds=10, max_seconds=40)
    tags = hashtags_for(clips[0])
    assert "#the" not in tags and "#this" not in tags


def test_batch_skips_done_and_missing_transcript(tmp_path, capsys):
    (tmp_path / "a.mp4").write_bytes(b"x")
    (tmp_path / "b.mp4").write_bytes(b"x")  # no sidecar
    out = tmp_path / "clips"
    (out / "a").mkdir(parents=True)
    (out / "a" / "publish.json").write_text("{}", encoding="utf-8")
    rc = main(["batch", str(tmp_path), "--out", str(out)])
    assert rc == 0
    text = capsys.readouterr().out
    assert "0 done, 2 skipped, 0 failed" in text


def test_plan_publish_format(capsys, tmp_path):
    sb = tmp_path / "storyboard.json"
    sb.write_text(STORYBOARD, encoding="utf-8")
    rc = main(["plan", str(sb), "--format", "publish",
               "--min", "10", "--max", "40"])
    assert rc == 0
    assert "Publish pack" in capsys.readouterr().out
