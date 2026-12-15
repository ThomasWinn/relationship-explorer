from datetime import UTC, datetime

import httpx
import pytest

from relationship_explorer.youtube import (
    YouTube,
    YouTubeError,
    parse_duration,
    strip_author,
    to_post,
    to_video,
)

FETCHED = datetime(2026, 12, 15, 9, 0, tzinfo=UTC)

THREAD = {
    "kind": "youtube#commentThread",
    "id": "UgxTHREAD",
    "snippet": {
        "videoId": "vid123",
        "topLevelComment": {
            "kind": "youtube#comment",
            "id": "UgxTHREAD",
            "snippet": {
                "videoId": "vid123",
                "textDisplay": "Six foot or nothing, apparently.",
                "authorDisplayName": "@someone",
                "authorProfileImageUrl": "https://yt3.ggpht.com/x",
                "authorChannelUrl": "http://www.youtube.com/@someone",
                "authorChannelId": {"value": "UCabc"},
                "likeCount": 12,
                "publishedAt": "2025-06-01T10:00:00Z",
                "updatedAt": "2025-06-01T10:00:00Z",
            },
        },
        "totalReplyCount": 3,
    },
}

VIDEO = {
    "id": "vid123",
    "snippet": {
        "publishedAt": "2025-05-30T18:00:00Z",
        "channelId": "UCchan",
        "channelTitle": "Hec Speaks",
        "title": "Reacting to dating standards",
        "description": "Today we look at...",
    },
    "contentDetails": {"duration": "PT21M3S"},
    "statistics": {"viewCount": "1000", "commentCount": "50"},
}


@pytest.mark.parametrize(
    "iso, seconds",
    [("PT21M3S", 1263), ("PT1H2M3S", 3723), ("PT45S", 45), ("PT2H", 7200), ("P0D", 0), ("P1DT1S", 86401)],
)
def test_parse_duration(iso, seconds):
    assert parse_duration(iso) == seconds


def test_strip_author_drops_names_and_leaves_input_alone():
    clean = strip_author(THREAD)
    snippet = clean["snippet"]["topLevelComment"]["snippet"]
    assert not any(key.startswith("author") for key in snippet)
    assert snippet["textDisplay"] == "Six foot or nothing, apparently."
    assert "authorDisplayName" in THREAD["snippet"]["topLevelComment"]["snippet"]


def test_to_post():
    post = to_post(THREAD, channel="Hec Speaks", fetched_at=FETCHED)
    assert post.post_id == "youtube:UgxTHREAD"
    assert post.platform == "youtube"
    assert post.thread_id == "vid123"
    assert post.channel == "Hec Speaks"
    assert str(post.url) == "https://www.youtube.com/watch?v=vid123&lc=UgxTHREAD"
    assert post.text == "Six foot or nothing, apparently."
    assert post.posted_at == datetime(2025, 6, 1, 10, 0, tzinfo=UTC)
    assert post.fetched_at == FETCHED


def test_to_post_skips_empty_comment():
    empty = strip_author(THREAD)
    empty["snippet"]["topLevelComment"]["snippet"]["textDisplay"] = "  "
    assert to_post(empty, channel="Hec Speaks", fetched_at=FETCHED) is None


def test_to_video():
    video = to_video(VIDEO, kind="reaction", fetched_at=FETCHED)
    assert video.video_id == "vid123"
    assert video.channel == "Hec Speaks"
    assert video.kind == "reaction"
    assert video.duration_s == 1263
    assert str(video.url) == "https://www.youtube.com/watch?v=vid123"


def client_returning(pages):
    """A YouTube client whose HTTP calls return the given JSON pages in order."""
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        status, body = pages[len(calls) - 1]
        return httpx.Response(status, json=body)

    return YouTube("test-key", httpx.Client(transport=httpx.MockTransport(handler))), calls


def test_comment_threads_follows_pages_and_stops_at_max():
    page = {"items": [THREAD] * 100, "nextPageToken": "next"}
    yt, calls = client_returning([(200, page), (200, page), (200, page)])
    threads = list(yt.comment_threads("vid123", max_comments=150))
    assert len(threads) == 150
    assert len(calls) == 2
    assert calls[1].url.params["pageToken"] == "next"
    assert calls[0].url.params["order"] == "relevance"
    assert yt.units == 2


def test_api_error_carries_reason():
    body = {"error": {"code": 403, "message": "disabled", "errors": [{"reason": "commentsDisabled"}]}}
    yt, _ = client_returning([(403, body)])
    with pytest.raises(YouTubeError) as err:
        list(yt.comment_threads("vid123", max_comments=10))
    assert err.value.reason == "commentsDisabled"
