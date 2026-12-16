from datetime import UTC, date, datetime

import httpx

from relationship_explorer.bluesky import (
    Bluesky,
    half_years,
    is_adult,
    post_url,
    signed_in_only,
    strip_author,
    to_post,
)

FETCHED = datetime(2026, 12, 15, 9, 0, tzinfo=UTC)
DID = "did:plc:abc123"

POST = {
    "uri": f"at://{DID}/app.bsky.feed.post/3kxyz",
    "cid": "bafy",
    "author": {"did": DID, "handle": "someone.bsky.social", "displayName": "Some One", "avatar": "https://x"},
    "record": {
        "$type": "app.bsky.feed.post",
        "text": "Dating apps feel like a second job.",
        "createdAt": "2025-08-01T20:15:00.000Z",
        "langs": ["en"],
    },
    "likeCount": 4,
    "indexedAt": "2025-08-01T20:15:01.000Z",
}


def test_post_url_uses_did_not_handle():
    assert post_url(POST["uri"]) == f"https://bsky.app/profile/{DID}/post/3kxyz"


def test_strip_author_keeps_only_did():
    clean = strip_author(POST)
    assert clean["author"] == {"did": DID}
    assert POST["author"]["handle"] == "someone.bsky.social"  # input untouched


def test_to_post_top_level():
    post = to_post(strip_author(POST), fetched_at=FETCHED)
    assert post.post_id == f"bluesky:{POST['uri']}"
    assert post.platform == "bluesky"
    assert post.thread_id == POST["uri"]
    assert post.channel is None
    assert str(post.url) == f"https://bsky.app/profile/{DID}/post/3kxyz"
    assert post.text == "Dating apps feel like a second job."
    assert post.posted_at == datetime(2025, 8, 1, 20, 15, tzinfo=UTC)


def test_to_post_reply_points_to_thread_root():
    root = "at://did:plc:root/app.bsky.feed.post/3kroot"
    reply = {**POST, "record": {**POST["record"], "reply": {"root": {"uri": root}, "parent": {"uri": root}}}}
    assert to_post(reply, fetched_at=FETCHED).thread_id == root


def test_to_post_skips_image_only_post():
    empty = {**POST, "record": {**POST["record"], "text": ""}}
    assert to_post(empty, fetched_at=FETCHED) is None


def test_is_adult_reads_moderation_labels():
    assert is_adult({**POST, "labels": [{"val": "porn"}]})
    assert not is_adult({**POST, "labels": []})
    assert not is_adult(POST)


def test_signed_in_only_authors_are_detected():
    hidden = {**POST, "author": {**POST["author"], "labels": [{"val": "!no-unauthenticated"}]}}
    assert signed_in_only(hidden)
    assert not signed_in_only(POST)


def test_half_years():
    assert half_years(date(2023, 7, 1), date(2024, 3, 10)) == [
        (date(2023, 7, 1), date(2024, 1, 1)),
        (date(2024, 1, 1), date(2024, 3, 10)),
    ]


def test_search_passes_date_window():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if request.url.path.endswith("createSession"):
            return httpx.Response(200, json={"accessJwt": "jwt", "did": DID})
        return httpx.Response(200, json={"posts": [POST]})

    bsky = Bluesky("me.bsky.social", "app-pass", httpx.Client(transport=httpx.MockTransport(handler)))
    list(bsky.search("dating", max_posts=5, since="2024-01-01", until="2024-07-01"))
    assert calls[1].url.params["since"] == "2024-01-01T00:00:00Z"
    assert calls[1].url.params["until"] == "2024-07-01T00:00:00Z"


def test_search_retries_a_server_error():
    replies = iter([(502, {}), (200, {"posts": [POST]})])

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("createSession"):
            return httpx.Response(200, json={"accessJwt": "jwt", "did": DID})
        status, body = next(replies)
        return httpx.Response(status, json=body)

    bsky = Bluesky("me.bsky.social", "app-pass", httpx.Client(transport=httpx.MockTransport(handler)))
    bsky.backoff_s = 0
    assert len(list(bsky.search("dating", max_posts=1))) == 1


def test_search_signs_in_then_pages_until_limit():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if request.url.path.endswith("createSession"):
            return httpx.Response(200, json={"accessJwt": "jwt", "did": DID})
        return httpx.Response(200, json={"posts": [POST] * 100, "cursor": "100"})

    bsky = Bluesky("me.bsky.social", "app-pass", httpx.Client(transport=httpx.MockTransport(handler)))
    posts = list(bsky.search("dating", max_posts=150))
    assert len(posts) == 150
    search_calls = calls[1:]
    assert len(search_calls) == 2
    assert search_calls[0].headers["Authorization"] == "Bearer jwt"
    assert search_calls[0].url.params["lang"] == "en"
    assert search_calls[1].url.params["cursor"] == "100"
