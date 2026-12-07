import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from clipforge.core import (parse_srt, parse_timestamped, parse_plain,
                            parse_transcript, score_segment, plan_clips)

SRT = (Path(__file__).parent.parent / "examples" / "sample.srt").read_text(encoding="utf-8")


def test_parse_srt_segments():
    segs = parse_srt(SRT)
    assert len(segs) == 12
    assert segs[0].start == 0.0 and segs[0].end == 6.0
    assert "tiny model" in segs[0].text


def test_parse_timestamped():
    segs = parse_timestamped("[00:00] hello there friend\n[00:10] second line here now\n")
    assert len(segs) == 2
    assert segs[0].end == 10.0


def test_parse_plain_estimates_time():
    segs = parse_plain("One sentence here. Another sentence follows it now.")
    assert len(segs) == 2
    assert segs[1].start > 0


def test_parse_transcript_autodetects_srt():
    assert len(parse_transcript(SRT)) == 12


def test_number_segment_scores_high():
    strong, why = score_segment("The shocking number: 149 beats 127, and it is free.")
    weak, _ = score_segment("So yeah, um, anyway.")
    assert strong > weak
    assert "hard number" in why


def test_spelled_numbers_score_like_digits():
    # Transcripts often spell numbers out; "forty seconds" must hook
    # as hard as "40 seconds" (community feedback, 2026-12-06).
    spelled, why = score_segment("It renders forty seconds of video in one pass.")
    assert "spelled number" in why
    digits, _ = score_segment("It renders 40 seconds of video in one pass.")
    assert spelled == digits
    zh, zh_why = score_segment("三百块就能跑，省了两小时。")
    assert "spelled number" in zh_why
    # Bare "one" is too common to count as a number hook.
    bare, bare_why = score_segment("One of the things I noticed was the light.")
    assert "spelled number" not in bare_why


def test_validate_cuts_rejects_mid_word_boundaries():
    from clipforge.core import Clip, Segment, Word, validate_cuts
    seg = Segment(start=0.0, end=4.0, text="hello brave world",
                  words=[Word("hello", 0.0, 0.8), Word("brave", 1.0, 2.0),
                         Word("world", 2.2, 3.5)])
    mid = Clip(rank=1, start=1.5, end=3.5, score=1.0, hook="h",
               title="t", caption="c", segments=[seg], end_word="world")
    problems = validate_cuts([mid], [seg])
    assert any("inside word 'brave'" in p for p in problems)
    clean = Clip(rank=1, start=0.0, end=3.75, score=1.0, hook="h",
                 title="t", caption="c", segments=[seg], end_word="world")
    assert validate_cuts([clean], [seg]) == []
    unanchored = Clip(rank=2, start=0.0, end=4.0, score=1.0, hook="h",
                      title="t", caption="c", segments=[seg])
    assert any("not anchored" in p for p in validate_cuts([unanchored], [seg]))


def test_plan_returns_ranked_non_overlapping():
    clips = plan_clips(parse_srt(SRT), top=3, min_seconds=15, max_seconds=60)
    assert 1 <= len(clips) <= 3
    windows = sorted((c.start, c.end) for c in clips)
    for (s1, e1), (s2, e2) in zip(windows, windows[1:]):
        assert s2 >= e1 - 0.01
    for c in clips:
        assert 15 <= c.seconds <= 60
        assert c.title and c.caption and c.hook


def test_plan_empty_input():
    assert plan_clips([], top=3) == []
