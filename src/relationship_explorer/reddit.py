"""Recent Reddit posts from the Arctic Shift archive: a small client, and pure functions that turn posts into rows.

Arctic Shift (https://github.com/ArthurHeitmann/arctic_shift) archives public
Reddit posts. Only the fields in FIELDS are requested, so author names never
reach this machine.
"""

import time
from datetime import UTC, date, datetime

import httpx

from relationship_explorer.rules import mentions_minor
from relationship_explorer.schema import Platform, Post

API = "https://arctic-shift.photon-reddit.com/api"
FIELDS = "id,subreddit,title,selftext,created_utc,over_18,distinguished,score,num_comments"
GONE = {"[removed]", "[deleted]", "[deleted by user]"}


class ArcticShift:
    backoff_s = 5.0

    def __init__(self, http: httpx.Client | None = None):
        self._http = http or httpx.Client(timeout=60)

    def posts(self, subreddit: str, after: date, before: date, tries: int = 5, nsfw: bool = False) -> list[dict]:
        """Up to 100 posts from [after, before), oldest first, or only those marked NSFW. Retries the archive's
        "slow down" (422), rate limits (429) and server errors, waiting longer each time."""
        params = {"subreddit": subreddit, "after": after.isoformat(), "before": before.isoformat(),
                  "sort": "asc", "limit": 100, "fields": FIELDS, **({"over_18": "true"} if nsfw else {})}
        for attempt in range(tries):
            resp = self._http.get(f"{API}/posts/search", params=params)
            if resp.status_code not in (422, 429) and resp.status_code < 500:
                break
            if attempt < tries - 1:
                time.sleep(self.backoff_s * 2**attempt)
        resp.raise_for_status()
        return resp.json()["data"]


def half_months(start: date, end: date) -> list[tuple[date, date]]:
    """[start, end) cut at each 1st and 15th: two windows a month to sample from."""
    windows, lo = [], start
    while lo < end:
        if lo.day < 15:
            hi = lo.replace(day=15)
        else:
            hi = date(lo.year + lo.month // 12, lo.month % 12 + 1, 1)
        windows.append((lo, min(hi, end)))
        lo = hi
    return windows


def is_kept(post: dict, nsfw: bool = False) -> bool:
    """False for posts removed or deleted (their text is gone) and moderator posts. NSFW posts are kept only when
    asked for, and never one that mentions anyone under 18."""
    if nsfw and mentions_minor(f"{post.get('title', '')}\n{post.get('selftext', '')}"):
        return False
    return not (
        post.get("selftext", "").strip() in GONE
        or post.get("title", "").strip() in GONE
        or (post.get("over_18") and not nsfw)
        or post.get("distinguished")
    )


def post_url(subreddit: str, post_id: str) -> str:
    return f"https://www.reddit.com/r/{subreddit}/comments/{post_id}/"


def to_post(post: dict, fetched_at: datetime | str) -> Post | None:
    """Title and body as one text, like the Webis posts; None when both are empty."""
    text = "\n\n".join(part for part in (post.get("title", "").strip(), post.get("selftext", "").strip()) if part)
    if not text:
        return None
    return Post(
        post_id=f"{Platform.REDDIT}:t3_{post['id']}",
        platform=Platform.REDDIT,
        channel=post["subreddit"],
        url=post_url(post["subreddit"], post["id"]),
        text=text,
        posted_at=datetime.fromtimestamp(post["created_utc"], UTC),
        fetched_at=fetched_at,
    )
