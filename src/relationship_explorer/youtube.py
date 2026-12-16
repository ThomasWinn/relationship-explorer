"""YouTube Data API v3: a small client, and pure functions that turn its responses into rows."""

import copy
import re
from collections.abc import Iterator
from datetime import datetime

import httpx

from relationship_explorer.schema import Platform, Post, Video, VideoKind

API = "https://www.googleapis.com/youtube/v3"
# Quota units per call (search.list costs 100; the list calls used here cost 1).
SEARCH_COST, LIST_COST = 100, 1
AUTHOR_FIELDS = ("authorDisplayName", "authorProfileImageUrl", "authorChannelUrl", "authorChannelId")


class YouTubeError(RuntimeError):
    def __init__(self, status: int, reason: str, message: str):
        super().__init__(f"{status} {reason}: {message}")
        self.status, self.reason = status, reason


class YouTube:
    def __init__(self, api_key: str, http: httpx.Client | None = None):
        self._key = api_key
        self._http = http or httpx.Client(timeout=30)
        self.units = 0  # quota units spent by this client

    def _get(self, endpoint: str, cost: int, **params) -> dict:
        resp = self._http.get(f"{API}/{endpoint}", params={**params, "key": self._key})
        self.units += cost
        if resp.status_code != 200:
            error = resp.json().get("error", {})
            reason = (error.get("errors") or [{}])[0].get("reason", "")
            raise YouTubeError(resp.status_code, reason, error.get("message", resp.text))
        return resp.json()

    def channel(self, handle: str) -> dict:
        data = self._get("channels", LIST_COST, part="snippet,contentDetails", forHandle=handle)
        if not data.get("items"):
            raise YouTubeError(404, "channelNotFound", f"no channel with handle {handle}")
        return data["items"][0]

    def upload_ids(self, playlist_id: str, n: int) -> list[str]:
        """The n most recent video ids in a channel's uploads playlist."""
        ids: list[str] = []
        token = None
        while len(ids) < n:
            params = {"part": "contentDetails", "playlistId": playlist_id, "maxResults": 50}
            if token:
                params["pageToken"] = token
            data = self._get("playlistItems", LIST_COST, **params)
            ids += [item["contentDetails"]["videoId"] for item in data.get("items", [])]
            token = data.get("nextPageToken")
            if not token:
                break
        return ids[:n]

    def search_ids(self, query: str, n: int = 50) -> list[str]:
        data = self._get(
            "search", SEARCH_COST, part="snippet", q=query, type="video",
            maxResults=min(n, 50), relevanceLanguage="en",
        )
        return [item["id"]["videoId"] for item in data.get("items", [])]

    def videos(self, ids: list[str]) -> list[dict]:
        found = []
        for i in range(0, len(ids), 50):
            data = self._get(
                "videos", LIST_COST, part="snippet,contentDetails,statistics", id=",".join(ids[i : i + 50])
            )
            found += data.get("items", [])
        return found

    def comment_threads(self, video_id: str, max_comments: int) -> Iterator[dict]:
        """Top-level comment threads, most relevant first, at most max_comments."""
        token, n = None, 0
        while n < max_comments:
            params = {
                "part": "snippet", "videoId": video_id, "maxResults": 100,
                "order": "relevance", "textFormat": "plainText",
            }
            if token:
                params["pageToken"] = token
            data = self._get("commentThreads", LIST_COST, **params)
            for thread in data.get("items", []):
                if n == max_comments:
                    return
                yield thread
                n += 1
            token = data.get("nextPageToken")
            if not token:
                return


_DURATION = re.compile(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$")


def parse_duration(iso: str) -> int:
    """ISO 8601 duration as YouTube gives it (PT21M3S) to seconds."""
    match = _DURATION.match(iso)
    if not match:
        raise ValueError(f"not an ISO 8601 duration: {iso}")
    days, hours, minutes, seconds = (int(g or 0) for g in match.groups())
    return ((days * 24 + hours) * 60 + minutes) * 60 + seconds


def video_url(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"


def strip_author(thread: dict) -> dict:
    """A copy of a comment thread without the commenter's name, avatar or channel."""
    clean = copy.deepcopy(thread)
    snippet = clean["snippet"]["topLevelComment"]["snippet"]
    for field in AUTHOR_FIELDS:
        snippet.pop(field, None)
    return clean


def to_post(thread: dict, channel: str, fetched_at: datetime | str) -> Post | None:
    comment = thread["snippet"]["topLevelComment"]
    snippet = comment["snippet"]
    text = snippet.get("textDisplay", "").strip()
    if not text:
        return None
    video_id = snippet["videoId"]
    return Post(
        post_id=f"{Platform.YOUTUBE}:{comment['id']}",
        platform=Platform.YOUTUBE,
        thread_id=video_id,
        channel=channel,
        url=f"{video_url(video_id)}&lc={comment['id']}",
        text=text,
        posted_at=snippet["publishedAt"],
        fetched_at=fetched_at,
    )


def to_video(raw: dict, kind: VideoKind | str, fetched_at: datetime | str) -> Video:
    snippet = raw["snippet"]
    return Video(
        video_id=raw["id"],
        channel=snippet["channelTitle"],
        kind=kind,
        title=snippet["title"],
        description=snippet.get("description", ""),
        published_at=snippet["publishedAt"],
        duration_s=parse_duration(raw["contentDetails"]["duration"]),
        url=video_url(raw["id"]),
        fetched_at=fetched_at,
    )
