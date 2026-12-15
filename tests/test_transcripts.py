import pytest
from pydantic import ValidationError

from relationship_explorer.transcripts import (
    GeminiSegment,
    GeminiTranscript,
    Segment,
    TranscriptError,
    build_prompt,
    parse_time,
    to_segments,
)


@pytest.mark.parametrize("text, seconds", [("00:00", 0), ("01:15", 75), ("29:59", 1799), ("75:10", 4510), ("1:02:03", 3723)])
def test_parse_time(text, seconds):
    assert parse_time(text) == seconds


@pytest.mark.parametrize("text", ["1:75", "abc", "", "12", "-01:00"])
def test_parse_time_rejects(text):
    with pytest.raises(ValueError):
        parse_time(text)


def gemini(*segments):
    return GeminiTranscript(segments=[GeminiSegment(**s) for s in segments])


def seg(start, end, role="creator", speaker="host", text="Hello."):
    return {"start": start, "end": end, "role": role, "speaker": speaker, "text": text}


def test_to_segments_converts_and_sorts():
    out = to_segments(gemini(seg("00:10", "00:20", "clip", "woman"), seg("00:00", "00:10")), duration_s=60)
    assert [(s.start_s, s.end_s, s.role) for s in out] == [(0, 10, "creator"), (10, 20, "clip")]


def test_to_segments_rejects_times_past_the_end():
    with pytest.raises(TranscriptError):
        to_segments(gemini(seg("05:00", "05:10")), duration_s=60)


def test_to_segments_rejects_bad_time_text():
    with pytest.raises(TranscriptError):
        to_segments(gemini(seg("five", "00:10")), duration_s=60)


def test_segment_end_before_start_fails():
    with pytest.raises(ValidationError):
        Segment(start_s=20, end_s=10, role="clip", speaker="x", text="hi")


def test_to_segments_drops_empty_text():
    out = to_segments(gemini(seg("00:00", "00:05", text="  "), seg("00:05", "00:09")), duration_s=60)
    assert len(out) == 1


def test_prompt_names_the_channel():
    prompt = build_prompt(channel="Hec Speaks", title="She ignored every red flag")
    assert "Hec Speaks" in prompt
    assert "creator" in prompt and "clip" in prompt
