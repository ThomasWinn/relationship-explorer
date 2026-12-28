from datetime import UTC, date, datetime

import httpx
import pytest

from relationship_explorer.reddit import ArcticShift, half_months, is_kept, to_post

FETCHED = datetime(2026, 12, 16, 9, 0, tzinfo=UTC)

POST = {
    "id": "1l7abcd",
    "subreddit": "dating",
    "title": "Is 5'9 too short?",
    "selftext": "Every match asks my height first.",
    "created_utc": 1749513600,  # 2025-06-10 00:00 UTC
    "over_18": False,
    "distinguished": None,
    "score": 12,
    "num_comments": 30,
}


def test_to_post():
    post = to_post(POST, fetched_at=FETCHED)
    assert post.post_id == "reddit:t3_1l7abcd"  # same id form as the Webis submissions
    assert post.platform == "reddit"
    assert post.channel == "dating"
    assert str(post.url) == "https://www.reddit.com/r/dating/comments/1l7abcd/"
    assert post.text == "Is 5'9 too short?\n\nEvery match asks my height first."
    assert post.posted_at == datetime(2025, 6, 10, tzinfo=UTC)


def test_to_post_title_only():
    assert to_post({**POST, "selftext": ""}, fetched_at=FETCHED).text == "Is 5'9 too short?"


@pytest.mark.parametrize("change", [
    {"selftext": "[removed]"},
    {"selftext": "[deleted]"},
    {"title": "[deleted by user]"},
    {"over_18": True},
    {"distinguished": "moderator"},  # mod announcements and rules posts
])
def test_is_kept_drops(change):
    assert not is_kept({**POST, **change})


def test_is_kept_keeps_normal_and_title_only_posts():
    assert is_kept(POST)
    assert is_kept({**POST, "selftext": ""})


def test_nsfw_posts_are_kept_only_when_asked_for_and_never_with_a_minor():
    post = {**POST, "over_18": True, "title": "How often do you two do it?", "selftext": "We're both 34."}
    assert not is_kept(post) and is_kept(post, nsfw=True)
    assert not is_kept({**post, "selftext": "I was 16 years old."}, nsfw=True) and not is_kept({**post, "selftext": "[removed]"}, nsfw=True)


def test_only_nsfw_posts_are_asked_for():
    asked = []

    def handler(request):
        asked.append(request.url.params.get("over_18"))
        return httpx.Response(200, json={"data": []})

    arctic = ArcticShift(http=httpx.Client(transport=httpx.MockTransport(handler)))
    arctic.posts("dating", date(2025, 6, 1), date(2025, 6, 15), nsfw=True)
    arctic.posts("dating", date(2025, 6, 1), date(2025, 6, 15))
    assert asked == ["true", None]


def test_half_months():
    assert half_months(date(2025, 12, 1), date(2026, 2, 1)) == [
        (date(2025, 12, 1), date(2025, 12, 15)), (date(2025, 12, 15), date(2026, 1, 1)),
        (date(2026, 1, 1), date(2026, 1, 15)), (date(2026, 1, 15), date(2026, 2, 1)),
    ]


def test_posts_never_asks_for_author_and_retries_timeouts():
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:  # Arctic Shift's "slow down" answer
            return httpx.Response(422, json={"data": None, "error": "Timeout. Maybe slow down a bit"})
        return httpx.Response(200, json={"data": [POST]})

    arctic = ArcticShift(http=httpx.Client(transport=httpx.MockTransport(handler)))
    arctic.backoff_s = 0
    assert arctic.posts("dating", date(2025, 6, 1), date(2025, 6, 15)) == [POST]
    params = calls[-1].url.params
    assert params["subreddit"] == "dating" and params["sort"] == "asc" and params["limit"] == "100"
    assert params["after"] == "2025-06-01" and params["before"] == "2025-06-15"
    assert "author" not in params["fields"]
    assert len(calls) == 2


def test_posts_gives_up_after_repeated_errors():
    arctic = ArcticShift(http=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(503))))
    arctic.backoff_s = 0
    with pytest.raises(httpx.HTTPStatusError):
        arctic.posts("dating", date(2025, 6, 1), date(2025, 6, 15))
