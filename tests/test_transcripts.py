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


def test_transcribe_sends_cheap_video_settings():
    from types import SimpleNamespace

    from relationship_explorer.transcripts import GeminiTranscript, transcribe

    sent = {}

    def generate_content(model, contents, config):
        sent.update(model=model, contents=contents, config=config)
        return SimpleNamespace(
            candidates=[SimpleNamespace(finish_reason="STOP")],
            usage_metadata=SimpleNamespace(prompt_token_count=100, candidates_token_count=20, thoughts_token_count=5),
            parsed=GeminiTranscript(segments=[]),
        )

    client = SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    _, usage, _ = transcribe(client, "gemini-4-hydrogen", "https://www.youtube.com/watch?v=x", "Hec Speaks", "A title")
    video = sent["contents"].parts[0]
    assert video.video_metadata.fps == 0.2  # one frame every 5 seconds
    assert sent["config"].thinking_config.thinking_level == "LOW"  # the SDK upper-cases it
    assert sent["config"].media_resolution == "MEDIA_RESOLUTION_LOW"
    assert usage == {"input": 100, "output": 25, "thoughts": 5}
    assert video.video_metadata.end_offset is None  # the whole video by default

    transcribe(client, "gemini-3.6-flash", "https://www.youtube.com/watch?v=x", "Hec Speaks", "A title", end_s=600)
    assert sent["contents"].parts[0].video_metadata.end_offset == "600s"
