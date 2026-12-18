"""The extraction eval set: which posts are in it, and how a model's preferences score against the labels.

Posts are named by a key, a hash of the post_id, because Bluesky post ids contain
the author's DID and this directory goes public.
"""

import hashlib
import re
from collections import defaultdict

import duckdb

from relationship_explorer.storage import REPO_ROOT

EVAL_DIR = REPO_ROOT / "evals" / "extraction"
SAMPLE_PATH = EVAL_DIR / "sample.jsonl"
SEED = "week3-enriched"

# Words that make a post likely to state a preference. Only about 1 random post in 8
# states one, so the eval set draws 70% of its posts from flagged ones (22% of all
# posts) to have enough preferences to score. Each post's weight undoes the tilt.
FLAG_PATTERN = re.compile(
    r"\b(deal ?-?breakers?|(not )?my type|i (want|need|like|prefer|love) (a|an|someone|men|women|guys|girls)"
    r"|looking for (a|someone)|(won'?t|wouldn'?t|would never|will never|i'?d never|i only|never) date"
    r"|attracted to|turn ?-?offs?|red flags?|non-?negotiable|standards|preferences?|(must|has to|needs to) (be|have)"
    r"|tall|short (guys|men|man|kings?)|height|\d'\d|6 ?ft|six (feet|foot)|age gap|(older|younger) (men|women|guys?|man|woman)"
    r"|income|salary|six figures|6 figures|broke|provider|provide|pay for|50/50|split the bill"
    r"|gym|in shape|overweight|chubby|religio\w*|christian|church|god-fearing|politic\w*|conservative|liberal"
    r"|feminis\w*|kids|children|single (mom|mother|dad)|body count|virgin|cook\w*|chores|cheat\w*|loyal\w*"
    r"|faithful|marri\w+|(wife|husband) material|high value|hot (guys|men|women|girls))\b",
    re.IGNORECASE,
)
FLAGGED_SHARE = 0.7


def post_key(post_id: str) -> str:
    return hashlib.sha256(post_id.encode()).hexdigest()[:16]


def flagged(text: str) -> bool:
    return FLAG_PATTERN.search(text) is not None


def sample(con: duckdb.DuckDBPyConnection, n: int = 150, n_tune: int = 50, seed: str = SEED) -> list[dict]:
    """Draw n YouTube and Bluesky posts, split tune / test.

    Each split follows the corpus's platform mix, and within a platform takes 70%
    flagged posts. A post's weight is how many posts of its kind (platform and
    flagged or not) it stands for in its split, so weighted counts describe every
    post. Posts are ordered by a seeded hash of their id: a seed draws the same
    posts every run.
    """
    strata = defaultdict(list)
    for post_id, platform, text in con.execute(
        "SELECT post_id, platform, text FROM posts WHERE platform IN ('youtube', 'bluesky')"
    ).fetchall():
        strata[(platform, flagged(text))].append(post_id)
    youtube = sum(len(ids) for (platform, _), ids in strata.items() if platform == "youtube")
    youtube_share = youtube / sum(len(ids) for ids in strata.values())

    def per_stratum(size: int) -> dict:
        by_platform = {"youtube": round(size * youtube_share), "bluesky": size - round(size * youtube_share)}
        counts = {}
        for platform, k in by_platform.items():
            counts[(platform, True)] = round(k * FLAGGED_SHARE)
            counts[(platform, False)] = k - counts[(platform, True)]
        return counts

    tune, test = per_stratum(n_tune), per_stratum(n - n_tune)
    rows = []
    for stratum in sorted(strata):
        platform, is_flagged = stratum
        drawn = sorted(strata[stratum], key=lambda pid: hashlib.sha256(f"{seed}:{pid}".encode()).hexdigest())
        for split, start, k in (("tune", 0, tune[stratum]), ("test", tune[stratum], test[stratum])):
            for post_id in drawn[start:start + k]:
                rows.append({"key": post_key(post_id), "platform": platform, "flagged": is_flagged,
                             "split": split, "weight": round(len(strata[stratum]) / k, 2)})
    # Tune posts first, since they're labeled first; within a split, mixed by key so groups don't cluster.
    return sorted(rows, key=lambda r: (r["split"] != "tune", r["key"]))
