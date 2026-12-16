"""Bluesky (AT Protocol) post search: a small client, and pure functions that turn posts into rows."""

import time
from collections.abc import Iterator
from datetime import date, datetime

import httpx

from relationship_explorer.schema import Platform, Post

PDS = "https://bsky.social/xrpc"


class Bluesky:
    """Signs in with an app password; search goes through the PDS to the Bluesky AppView."""

    backoff_s = 2.0

    def __init__(self, handle: str, app_password: str, http: httpx.Client | None = None):
        self._http = http or httpx.Client(timeout=30)
        resp = self._http.post(
            f"{PDS}/com.atproto.server.createSession",
            json={"identifier": handle, "password": app_password},
        )
        resp.raise_for_status()
        self._auth = {"Authorization": f"Bearer {resp.json()['accessJwt']}"}

    def _get(self, method: str, params: dict, tries: int = 4) -> dict:
        """GET with a short backoff on rate limits and server errors, which Bluesky returns now and then."""
        for attempt in range(tries):
            resp = self._http.get(f"{PDS}/{method}", params=params, headers=self._auth)
            if resp.status_code != 429 and resp.status_code < 500:
                break
            if attempt < tries - 1:
                time.sleep(self.backoff_s * 2**attempt)
        resp.raise_for_status()
        return resp.json()

    def search(
        self, query: str, max_posts: int, sort: str = "top", since: str | None = None, until: str | None = None
    ) -> Iterator[dict]:
        """Posts matching query; since and until (YYYY-MM-DD, until exclusive) bound the post date."""
        cursor, n = None, 0
        while n < max_posts:
            params = {"q": query, "sort": sort, "lang": "en", "limit": min(100, max_posts - n)}
            if since:
                params["since"] = f"{since}T00:00:00Z"
            if until:
                params["until"] = f"{until}T00:00:00Z"
            if cursor:
                params["cursor"] = cursor
            data = self._get("app.bsky.feed.searchPosts", params)
            for post in data.get("posts", []):
                if n == max_posts:
                    return
                yield post
                n += 1
            cursor = data.get("cursor")
            if not cursor or not data.get("posts"):
                return


ADULT_LABELS = {"porn", "sexual", "nudity", "graphic-media", "sexual-figurative"}


def is_adult(post: dict) -> bool:
    """True when Bluesky's moderation has labeled the post as adult or graphic."""
    return any(label.get("val") in ADULT_LABELS for label in post.get("labels", []))


def signed_in_only(post: dict) -> bool:
    """True when the author asked Bluesky to hide their posts from logged-out viewers."""
    return any(label.get("val") == "!no-unauthenticated" for label in post["author"].get("labels", []))


def half_years(start: date, end: date) -> list[tuple[date, date]]:
    """[start, end) cut at each Jan 1 and Jul 1, so a search can spread across time."""
    windows, lo = [], start
    while lo < end:
        hi = date(lo.year, 7, 1) if lo.month < 7 else date(lo.year + 1, 1, 1)
        windows.append((lo, min(hi, end)))
        lo = hi
    return windows


def post_url(uri: str) -> str:
    """at://<did>/app.bsky.feed.post/<rkey> to its bsky.app link, by DID rather than handle."""
    did, _, rkey = uri.removeprefix("at://").split("/")
    return f"https://bsky.app/profile/{did}/post/{rkey}"


def strip_author(post: dict) -> dict:
    """A copy of a post view with the author reduced to its DID: no handle, name or avatar."""
    return {**post, "author": {"did": post["author"]["did"]}}


def to_post(post: dict, fetched_at: datetime | str) -> Post | None:
    record = post["record"]
    text = record.get("text", "").strip()
    if not text:
        return None
    root = record.get("reply", {}).get("root", {}).get("uri")
    return Post(
        post_id=f"{Platform.BLUESKY}:{post['uri']}",
        platform=Platform.BLUESKY,
        thread_id=root or post["uri"],
        url=post_url(post["uri"]),
        text=text,
        posted_at=record["createdAt"],
        fetched_at=fetched_at,
    )
