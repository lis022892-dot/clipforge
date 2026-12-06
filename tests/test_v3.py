"""v0.3.0: WhisperX word-level upgrade (B2 learning-round landing).

Covers the five B2 items: three-tier input sniffing, word-boundary
cut snapping, speaker-change cut signals (+ fragment merge, Q&A
bonus), confidence downweighting, word-regrouped SRT export, and
the two-pass render with silencedetect cross-check.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from clipforge.core import (Segment, _merge_fragments, _snap_boundaries,
                            parse_transcript, plan_clips)
from clipforge.exporters import to_compilation_srt, to_json, to_markdown
from clipforge.render import check_cut_points, render_clips
from clipforge.transcript import Word, regroup_cues, speaker_change_points

SAMPLE = (Path(__file__).parent.parent / "examples" / "whisperx-sample.json").read_text(encoding="utf-8")


def _words(text, start, end, speaker="SPEAKER_00", score=0.92, overrides=None):
    toks = text.split()
    step = (end - start) / len(toks)
    out = []
    for i, t in enumerate(toks):
        w = {"word": t, "start": round(start + step * i, 3),
             "end": round(start + step * (i + 1), 3), "score": score,
             "speaker": speaker}
        if overrides and t in overrides:
            w.update(overrides[t])
            if overrides[t].get("start") is None and "start" in overrides[t]:
                del w["start"]
                del w["end"]
        out.append(w)
    return out


def _seg(start, end, text, speaker="SPEAKER_00", logprob=-0.3, overrides=None, words=True):
    s = {"start": start, "end": end, "text": text, "speaker": speaker,
         "avg_logprob": logprob}
    if words:
        s["words"] = _words(text, start, end, speaker, overrides=overrides)
    return s


def _doc(*segs):
    return json.dumps({"language": "en", "segments": list(segs)})


# ---------------------------------------------------------- 1. sniffing tiers

def test_sniff_whisperx_tier():
    segs = parse_transcript(SAMPLE)
    assert len(segs) == 7
    assert all(s.source == "whisperx" for s in segs)
    assert segs[0].words and segs[0].words[0].text == "Most"
    assert segs[2].speaker == "SPEAKER_01"
    assert segs[5].avg_logprob == -1.4 and segs[5].low_confidence


def test_sniff_plain_whisper_word_tier():
    data = json.loads(SAMPLE)
    for s in data["segments"]:
        for w in s["words"]:
            w.pop("score", None)
    segs = parse_transcript(json.dumps(data))
    assert all(s.source == "whisper-words" for s in segs)
    assert segs[0].words[0].timing_source == "whisper"
    assert segs[0].words[0].reliable  # no score = trusted, not zero


def test_sniff_segment_only_tier():
    segs = parse_transcript(_doc(_seg(0, 8, "hello there friend", words=False),
                                  _seg(8, 16, "second segment here", words=False)))
    assert [s.source for s in segs] == ["segment", "segment"]
    assert segs[0].words == [] and not segs[0].word_timing_trusted


def test_unalignable_word_is_interpolated_and_flagged():
    segs = parse_transcript(SAMPLE)
    last = segs[-1]
    w2014 = next(w for w in last.words if w.text == "2014.")
    assert w2014.interpolated and not w2014.reliable
    assert last.words[0].start <= w2014.start < w2014.end <= last.end
    assert last.word_timing_trusted  # 1 of 10 interpolated <= 30%


def test_word_speaker_falls_back_to_segment_speaker():
    s = _seg(0, 4, "one two three four")
    for w in s["words"]:
        del w["speaker"]
    segs = parse_transcript(_doc(s))
    assert segs[0].speaker == "SPEAKER_00"
    assert all(w.speaker == "SPEAKER_00" for w in segs[0].words)


# ---------------------------------------------------------- 2. snapping

def test_snap_math_and_clamps():
    segs = parse_transcript(SAMPLE)
    # window seg3..seg4 (indices 2..3): first word "That" scores 0.25,
    # so the anchor must skip to "is" (12.6 + 0.74 = 13.34)
    start, end, sw, ew = _snap_boundaries(segs, 2, 3)
    assert sw == "is"
    assert start == pytest.approx(13.34 - 0.15, abs=0.01)
    assert ew == "half."
    assert end == pytest.approx(27.0 + 0.25, abs=0.01)
    # window from seg1: start clamps at 0.0, never negative
    start0, _, sw0, _ = _snap_boundaries(segs, 0, 1)
    assert start0 == 0.0 and sw0 == "Most"


def test_snap_end_clamps_before_next_segment():
    a = _seg(0.0, 10.0, "alpha beta gamma delta epsilon")
    b = _seg(10.1, 20.0, "zeta eta theta iota kappa")
    segs = parse_transcript(_doc(a, b))
    _, end, _, ew = _snap_boundaries(segs, 0, 0)
    assert ew == "epsilon"
    assert end == pytest.approx(10.1)  # +0.25 pad clamped to next start


def test_low_score_word_never_anchors():
    s = _seg(5.0, 10.0, "um hello world again now",
             overrides={"um": {"score": 0.2}, "hello": {"score": 0.3}})
    segs = parse_transcript(_doc(s))
    start, _, sw, _ = _snap_boundaries(segs, 0, 0)
    assert sw == "world"
    assert start == pytest.approx(7.0 - 0.15, abs=0.01)


def test_interpolated_heavy_segment_falls_back_to_segment_timing():
    text = "one 2014. two 2015. three 2016. four five"
    s = _seg(10.0, 18.0, text, overrides={
        "2014.": {"start": None}, "2015.": {"start": None}, "2016.": {"start": None}})
    segs = parse_transcript(_doc(s))
    assert not segs[0].word_timing_trusted  # 3 of 8 interpolated > 30%
    start, end, sw, ew = _snap_boundaries(segs, 0, 0)
    assert (start, end, sw, ew) == (10.0, 18.0, None, None)


def test_plan_records_snapped_boundaries():
    clips = plan_clips(parse_transcript(SAMPLE), top=3, min_seconds=15, max_seconds=30)
    assert clips
    data = json.loads(to_json(clips, "whisperx-sample.json"))
    snapped = [c for c in data["clips"] if c["snapped"]]
    assert snapped
    c = snapped[0]
    assert c["start_word"] and c["end_word"]
    assert c["segment_start"] is not None and c["segment_end"] is not None
    md = to_markdown(clips, "whisperx-sample.json")
    assert "snapped to word boundaries" in md


def test_segment_only_input_keeps_segment_boundaries():
    doc = _doc(_seg(0, 10, "Most creators make 3 huge mistakes here.", words=False),
               _seg(10, 20, "But the fix is free, so why wait?", words=False),
               _seg(20, 30, "Here is the best step, the secret step.", words=False))
    clips = plan_clips(parse_transcript(doc), top=1, min_seconds=15, max_seconds=30)
    assert clips and not clips[0].snapped
    assert clips[0].start == clips[0].segment_start


# ------------------------------------------------- 3. speaker cut signals

def test_speaker_change_points_contract():
    segs = parse_transcript(SAMPLE)
    words = [w for s in segs for w in s.words]
    points = speaker_change_points(words)
    assert any(p["from_speaker"] == "SPEAKER_00" and p["to_speaker"] == "SPEAKER_01"
               for p in points)
    assert all(p["gap"] >= 0.3 for p in points)


def test_fragment_merge_same_speaker():
    segs = parse_transcript(SAMPLE)
    merged = _merge_fragments(segs)
    assert len(merged) == 6  # "Every time." folded into its SPEAKER_01 neighbour
    host = next(s for s in merged if "Every time." in s.text)
    assert host.speaker == "SPEAKER_01" and host.end == pytest.approx(28.1)
    assert host.words[-1].text == "time."


def test_fragment_other_speaker_stays():
    segs = parse_transcript(_doc(
        _seg(0, 10, "a long opening statement from speaker zero here", "SPEAKER_00"),
        _seg(10.5, 11.2, "wow", "SPEAKER_01"),
        _seg(12, 22, "and the first speaker keeps talking for a while", "SPEAKER_00")))
    merged = _merge_fragments(segs)
    assert len(merged) == 3  # interjection by another speaker is not absorbed


def test_qa_and_speaker_change_bonuses():
    clips = plan_clips(parse_transcript(SAMPLE), top=3, min_seconds=15, max_seconds=30)
    reasons = {r for c in clips for r in c.reasons}
    assert "Q&A exchange" in reasons
    # a window opening at the SPEAKER_01 answer outranks the same span
    # without the speaker signal: compare against speaker-stripped input
    data = json.loads(SAMPLE)
    for s in data["segments"]:
        s.pop("speaker", None)
        for w in s["words"]:
            w.pop("speaker", None)
    plain = plan_clips(parse_transcript(json.dumps(data)), top=3,
                       min_seconds=15, max_seconds=30)
    assert max(c.score for c in clips) > max(c.score for c in plain)


# ------------------------------------------------- 4. confidence downweighting

def test_low_confidence_downweights_score_and_flags():
    good = _seg(0, 20, "The shocking number 149 is free and secret.", logprob=-0.2)
    bad = _seg(0, 20, "The shocking number 149 is free and secret.", logprob=-1.4)
    c_good = plan_clips(parse_transcript(_doc(good)), top=1, min_seconds=15)[0]
    c_bad = plan_clips(parse_transcript(_doc(bad)), top=1, min_seconds=15)[0]
    assert c_bad.low_confidence and not c_good.low_confidence
    assert c_bad.score < c_good.score
    data = json.loads(to_json([c_bad]))
    assert data["clips"][0]["low_confidence"] is True
    assert "low-confidence transcript" in to_markdown([c_bad])


# ------------------------------------------------- 5. SRT regroup + render

def test_srt_word_regrouping_and_speaker_prefix():
    clips = plan_clips(parse_transcript(SAMPLE), top=2, min_seconds=15, max_seconds=30)
    srt = to_compilation_srt(clips, speaker_prefix=True)
    assert "[SPEAKER_00]" in srt and "[SPEAKER_01]" in srt
    # word regrouping makes more, shorter cues than one-per-segment
    seg_count = sum(len(c.segments) for c in clips)
    assert srt.count("-->") > seg_count
    plain = to_compilation_srt(clips)
    assert "[SPEAKER" not in plain
    # first cue starts at the first word — the 0.15s snap pad sits before it
    assert plain.startswith("1\n00:00:00,150 -->")


def test_regroup_hard_breaks_on_speaker_and_sentence():
    words = [Word("Hello", 0.0, 0.4, speaker="SPEAKER_00"),
             Word("world.", 0.4, 0.9, speaker="SPEAKER_00"),
             Word("Hi", 1.0, 1.3, speaker="SPEAKER_01"),
             Word("there", 1.3, 1.8, speaker="SPEAKER_01")]
    cues = regroup_cues(words)
    assert [c.text for c in cues] == ["Hello world.", "Hi there"]
    assert cues[1].speaker == "SPEAKER_01"


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_render_two_pass_and_silence_crosscheck(tmp_path):
    # 30s video: tone 0-10s, silence 10-14s, tone 14-30s
    src = tmp_path / "src.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error",
                    "-f", "lavfi", "-i", "testsrc=duration=30:size=320x240:rate=10",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=10",
                    "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
                    "-f", "lavfi", "-i", "sine=frequency=660:duration=16",
                    "-filter_complex",
                    "[2]atrim=0:4[sil];[1][sil][3]concat=n=3:v=0:a=1[a]",
                    "-map", "0:v", "-map", "[a]",
                    "-c:v", "libx264", "-c:a", "aac", "-t", "30", str(src)],
                   check=True)
    # clip fully inside the tone region, boundaries in speech
    loud = Segment(2.0, 8.0, "inside the tone")
    # clip spanning the silence, boundaries in/near silence
    quiet = Segment(10.5, 13.5, "inside the silence")
    from clipforge.core import Clip
    mk = lambda r, s: Clip(rank=r, start=s.start, end=s.end, score=1.0,
                           hook=s.text, title=s.text, caption="", segments=[s])
    warnings = check_cut_points(src, [mk(1, loud), mk(2, quiet)])
    assert any("clip 1" in w and "inside speech" in w for w in warnings)
    assert not any("clip 2" in w for w in warnings)
    # two-pass render lands the planned duration frame-accurately
    made = render_clips(src, [mk(1, loud)], tmp_path / "out")
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                          "format=duration", "-of", "csv=p=0", str(made[0])],
                         capture_output=True, text=True)
    assert abs(float(out.stdout.strip()) - 6.0) < 0.5
    assert not list((tmp_path / "out").glob("*.coarse.mp4"))  # temp cleaned


def test_mcp_speaker_prefix_and_version():
    from clipforge import __version__
    from clipforge.mcp_server import handle
    resp = handle({"method": "initialize", "id": 1})
    assert resp["result"]["serverInfo"]["version"] == __version__ == "0.3.0"
    resp = handle({"method": "tools/call", "id": 2,
                   "params": {"name": "clips_compilation_srt",
                              "arguments": {"text": SAMPLE, "top": 1,
                                            "speaker_prefix": True}}})
    assert "[SPEAKER_" in resp["result"]["content"][0]["text"]
