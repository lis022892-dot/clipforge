import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from clipforge.cli import doctor_report, find_sidecar_transcript
from clipforge.core import Clip, Segment, parse_transcript, plan_clips
from clipforge.exporters import to_html
from clipforge.render import build_video_filter, clip_srt


def _clip():
    return Clip(rank=1, start=10.0, end=25.0, score=9.0, hook="h",
                title="t", caption="c", reasons=["question hook"],
                segments=[Segment(10.0, 15.0, "hello world"),
                          Segment(15.0, 25.0, "second line")])


def test_clip_srt_retimed_to_zero():
    srt = clip_srt(_clip())
    assert "00:00:00,000 --> 00:00:05,000" in srt
    assert "hello world" in srt


def test_vertical_filters():
    vf, complex_ = build_video_filter("crop")
    assert "1080:1920" in vf and not complex_
    fc, complex_ = build_video_filter("blur")
    assert complex_ and "boxblur" in fc and "[vout]" in fc
    vf, complex_ = build_video_filter("none")
    assert vf == "" and not complex_


def test_html_review_page():
    page = to_html([_clip()], "talk.srt")
    assert "<article>" in page and "Clip 1" in page and "hello world" in page


def test_sidecar_and_doctor(tmp_path=None):
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        video = Path(td) / "talk.mp4"; video.touch()
        assert find_sidecar_transcript(video) is None
        (Path(td) / "talk.srt").touch()
        assert find_sidecar_transcript(video).name == "talk.srt"
    assert any("clipforge" in line for line in doctor_report())


def test_version_consistent():
    import clipforge
    assert clipforge.__version__ == "0.4.0"
