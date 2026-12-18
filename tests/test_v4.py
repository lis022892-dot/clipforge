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
    assert clipforge.__version__ == "0.4.2"


def test_caption_style_not_frame_burying():
    # Regression (real-video test 2026-12-16): FontSize=22 in ASS
    # PlayRes units scaled to ~150px on 1080x1920 and covered the
    # whole frame. Captions must stay bottom-sized.
    from pathlib import Path as _P
    vf, _ = build_video_filter("blur", _P("clip.srt"))
    assert "FontSize=10" in vf and "MarginV=28" in vf
    assert "FontSize=22" not in vf


def test_cta_outro_penalized():
    # Regression (EP02 real-video test): outro CTA lines are full of
    # hook-shaped words and outscored the substance, so `go --top 1`
    # cut the outro. CTAs must score below a plain content line.
    from clipforge.core import score_segment
    cta, why = score_segment(
        "Tell me in the comments: what is the best answer you have?")
    assert "outro / CTA (penalized)" in why
    content, _ = score_segment(
        "One hundred and four of the first five hundred were AI-made.")
    assert cta < content
    zh, zh_why = score_segment("评论区告诉我，你觉得怎么样？记得点赞关注！")
    assert "outro / CTA (penalized)" in zh_why


def test_title_cuts_on_word_boundary():
    from clipforge.core import _title_from
    t = _title_from("And if you missed the first one, it is linked at "
                    "the end: the man who made thirty-one thousand dollars")
    assert t.endswith("…") and not t[:-1].endswith(("th", "thirty-"))
    assert t[:-1].rstrip() == t[:-1]  # no dangling space before ellipsis


def test_hook_rejoins_split_cues():
    # Cues split sentences/hyphenated words; the hook must read as the
    # full sentence, not a lowercase fragment.
    segs = parse_transcript(
        "1\n00:00:00,000 --> 00:00:08,000\n"
        "A report found that only twenty-six percent of consumers prefer AI-\n\n"
        "2\n00:00:08,000 --> 00:00:16,000\n"
        "generated creator content, down from sixty percent in 2023.\n\n"
        "3\n00:00:16,000 --> 00:00:24,000\n"
        "That is a huge drop in just three years of AI slop everywhere.\n")
    clips = plan_clips(segs, top=1)
    assert clips and "AI-generated creator content" in clips[0].hook
    assert not clips[0].hook[:1].islower()


def test_rank_one_is_highest_score():
    segs = parse_transcript(
        "1\n00:00:00,000 --> 00:00:10,000\n"
        "We talked about the weather and other ordinary things today.\n\n"
        "2\n00:00:10,000 --> 00:00:20,000\n"
        "Nothing much happened after that for a while at all really.\n\n"
        "3\n00:00:20,000 --> 00:00:30,000\n"
        "Then 104 of the first 500 videos were fully AI-generated!\n\n"
        "4\n00:00:30,000 --> 00:00:40,000\n"
        "Why is nobody asking how this happened so fast in 2026?\n")
    clips = plan_clips(segs, top=2)
    assert clips[0].rank == 1
    assert clips[0].score >= clips[-1].score
