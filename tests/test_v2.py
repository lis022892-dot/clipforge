import json
import shutil
import subprocess

import pytest

from clipforge.core import parse_transcript, plan_clips
from clipforge.render import render_clips, RenderError

WHISPER = json.dumps({"segments": [
    {"start": 0.0, "end": 8.0, "text": "Most creators make 3 huge mistakes here."},
    {"start": 8.0, "end": 16.0, "text": "But the fix is free, so why wait?"},
    {"start": 16.0, "end": 24.0, "text": "Here is the best step, the secret step."},
]})


def test_parse_whisper_json():
    segs = parse_transcript(WHISPER)
    assert len(segs) == 3
    assert segs[1].start == 8.0 and "free" in segs[1].text


def test_min_score_filter():
    segs = parse_transcript(WHISPER)
    all_clips = plan_clips(segs, top=5, min_seconds=15, max_seconds=60)
    kept = plan_clips(segs, top=5, min_seconds=15, max_seconds=60, min_score=999)
    assert all_clips and kept == []


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_render_cuts_real_video(tmp_path):
    src = tmp_path / "src.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                    "-i", "testsrc=duration=30:size=320x240:rate=10",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=30",
                    "-c:v", "libx264", "-c:a", "aac", "-shortest", str(src)],
                   check=True)
    segs = parse_transcript(WHISPER)
    clips = plan_clips(segs, top=1, min_seconds=15, max_seconds=24)
    assert clips
    made = render_clips(src, clips, tmp_path / "out", join=True)
    names = sorted(p.name for p in made)
    assert "clip-01.mp4" in names and "compilation.mp4" in names
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                          "format=duration", "-of", "csv=p=0",
                          str(tmp_path / "out" / "clip-01.mp4")],
                         capture_output=True, text=True)
    assert 14.0 < float(out.stdout.strip()) < 25.0


def test_render_missing_video(tmp_path):
    with pytest.raises(RenderError):
        render_clips(tmp_path / "nope.mp4", [], tmp_path / "out")
