"""The extraction eval set: which posts are in it, and how a model's preferences score against the labels.

Posts are named by a key, a hash of the post_id, because Bluesky post ids contain
the author's DID and this directory goes public.
"""

import hashlib
import random
import re
from collections import Counter, defaultdict
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path

import duckdb

from relationship_explorer.schema import ExtractedPreference
from relationship_explorer.storage import REPO_ROOT, read_jsonl, write_jsonl

EVAL_DIR = REPO_ROOT / "evals" / "extraction"
SAMPLE_PATH = EVAL_DIR / "sample.jsonl"
LABELS_PATH = EVAL_DIR / "labels.jsonl"
SEED = "week3-enriched"
REDDIT_SAMPLE_PATH = EVAL_DIR / "reddit_sample.jsonl"
REDDIT_LABELS_PATH = EVAL_DIR / "reddit_labels.jsonl"
# About using one dating app, more than about what people want in a partner.
SKIPPED_SUBREDDITS = ("Tinder", "hingeapp")
# The run whose rows open on the labeling page as drafts. It isn't one of the models
# compared, so the scorer leaves it out.
DRAFT_MODEL = "claude-opus-5-5-max"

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


def reddit_sample(con: duckdb.DuckDBPyConnection, years: Iterable[int] = range(2017, 2027), per_year: int = 750,
                  labeled_per_year: int = 5, seen: Iterable[str] = (), seed: str = "week4-reddit") -> list[dict]:
    """Draw the Reddit batch: the same number of posts each year, a few of them set aside to label by hand.

    Posts whose key is in seen can be drawn, but never to label: their rows have been read.
    Posts are ordered by a seeded hash of their id, as in sample().
    """
    by_year = defaultdict(list)
    for post_id, year in con.execute(
        "SELECT post_id, year(posted_at AT TIME ZONE 'UTC') FROM posts WHERE platform = 'reddit' "
        "AND posted_at IS NOT NULL AND url IS NOT NULL AND channel NOT IN (SELECT unnest(?::VARCHAR[]))",
        [list(SKIPPED_SUBREDDITS)],
    ).fetchall():
        by_year[year].append(post_id)
    seen, rows = set(seen), []
    for year in years:
        drawn = sorted(by_year[year], key=lambda pid: hashlib.sha256(f"{seed}:{pid}".encode()).hexdigest())[:per_year]
        keys = [post_key(post_id) for post_id in drawn]
        labeled = set([k for k in keys if k not in seen][:labeled_per_year])
        rows += [{"key": k, "platform": "reddit", "year": year,
                  "split": "reddit-labels" if k in labeled else "reddit", "weight": 1} for k in keys]
    # Posts to label first; within a split, mixed by key so years don't cluster.
    return sorted(rows, key=lambda r: (r["split"] != "reddit-labels", r["key"]))


def check_label(key: str, split: str, preferences: list[dict], text: str) -> dict:
    """A post's hand label as stored: each quote as offsets into the text, never the text itself.

    Raises ValueError for an unknown topic or stance, or offsets outside the post.
    """
    rows = []
    for p in preferences:
        start, end = int(p["start"]), int(p["end"])
        if not 0 <= start < end <= len(text):
            raise ValueError(f"quote offsets {start}-{end} fall outside the post")
        fields = {k: p.get(k) for k in ("topic", "stance", "dealbreaker", "speaker_gender", "speaker_age")}
        pref = ExtractedPreference.model_validate({**fields, "quote": text[start:end]}).model_dump(mode="json")
        del pref["quote"]
        rows.append({**pref, "start": start, "end": end})
    return {"key": key, "split": split, "preferences": rows, "labeled_at": datetime.now(UTC).isoformat()}


def save_label(row: dict, path: Path = LABELS_PATH, order: dict[str, int] | None = None) -> None:
    """Add or replace one post's label, keeping the file in sample order."""
    rows = {r["key"]: r for r in read_jsonl(path)} if path.exists() else {}
    rows[row["key"]] = row
    write_jsonl(path, sorted(rows.values(), key=lambda r: (order or {}).get(r["key"], len(rows))))


# A predicted quote counts as the labeled one when the two overlap by at least half
# of the characters either covers.
QUOTE_OVERLAP = 0.5


def _ratio(part: float, whole: float) -> float | None:
    return round(part / whole, 3) if whole else None


def _overlap(a: tuple[int, int], b: tuple[int, int]) -> float:
    shared = min(a[1], b[1]) - max(a[0], b[0])
    return max(0, shared) / (max(a[1], b[1]) - min(a[0], b[0]))


def score(labels: dict[str, list[dict]], predictions: dict[str, list[dict]], texts: dict[str, str],
          weights: dict[str, float] | None = None) -> dict:
    """Score one model's preferences against the hand labels, post by post.

    A predicted row matches a labeled one when topic and stance are the same; a post
    has at most one row per pair. F1, precision and recall count matched rows. Topic
    F1 ignores stance. On matched rows, dealbreaker agreement compares wants and
    avoids the labels gave a dealbreaker, and quote overlap is the share whose quotes
    overlap by at least half. A labeled post the model never answered counts as
    predicting nothing. With weights, each post counts as the posts it stands for.
    """
    c = Counter()
    for key, labeled in labels.items():
        w = weights[key] if weights else 1
        gold = {(r["topic"], r["stance"]): r for r in labeled}
        pred = {(r["topic"], r["stance"]): r for r in predictions.get(key, [])}
        matched = gold.keys() & pred.keys()
        c["tp"] += w * len(matched)
        c["fp"] += w * len(pred.keys() - gold.keys())
        c["fn"] += w * len(gold.keys() - pred.keys())
        gold_topics, pred_topics = {t for t, _ in gold}, {t for t, _ in pred}
        c["topic_tp"] += w * len(gold_topics & pred_topics)
        c["topic_wrong"] += w * len(gold_topics ^ pred_topics)
        if not gold:
            c["none"] += w
            c["none_right"] += w * (not pred)
        for pair in matched:
            g, p = gold[pair], pred[pair]
            if g["stance"] in ("wants", "avoids") and g["dealbreaker"] is not None:
                c["dealbreakers"] += w
                c["dealbreakers_same"] += w * (p["dealbreaker"] == g["dealbreaker"])
            start = texts[key].find(p["quote"])
            close = start >= 0 and _overlap((start, start + len(p["quote"])), (g["start"], g["end"])) >= QUOTE_OVERLAP
            c["quotes_close"] += w * close
    return {
        "f1": _ratio(2 * c["tp"], 2 * c["tp"] + c["fp"] + c["fn"]),
        "precision": _ratio(c["tp"], c["tp"] + c["fp"]),
        "recall": _ratio(c["tp"], c["tp"] + c["fn"]),
        "topic_f1": _ratio(2 * c["topic_tp"], 2 * c["topic_tp"] + c["topic_wrong"]),
        "no_preference_right": _ratio(c["none_right"], c["none"]),
        "dealbreaker_agreement": _ratio(c["dealbreakers_same"], c["dealbreakers"]),
        "quote_overlap": _ratio(c["quotes_close"], c["tp"]),
    }


def bootstrap_f1(labels: dict[str, list[dict]], runs: dict[str, dict[str, list[dict]]], texts: dict[str, str],
                 draws: int = 2000, seed: int = 0) -> dict[str, list[float]]:
    """Each run's F1 on resamples of the labeled posts, the same resample for every run in each draw.

    Drawing the same posts for every run makes the draws paired, so the gap between
    two runs has its own range. A draw with no labeled rows at all is skipped.
    """
    keys = sorted(labels)
    rng = random.Random(seed)
    out = {name: [] for name in runs}
    for _ in range(draws):
        counts = Counter(rng.choices(keys, k=len(keys)))
        weights = {key: counts.get(key, 0) for key in keys}
        f1s = {name: score(labels, predicted, texts, weights)["f1"] for name, predicted in runs.items()}
        if None not in f1s.values():
            for name, f1 in f1s.items():
                out[name].append(f1)
    return out


def interval(values: list[float], level: float = 0.95) -> tuple[float, float]:
    ordered = sorted(values)
    cut = (1 - level) / 2
    return ordered[int(cut * (len(ordered) - 1))], ordered[round((1 - cut) * (len(ordered) - 1))]


def run_costs(usage: list[dict]) -> dict:
    """Cost, speed and rejects of one run, from its usage.jsonl. Failed batches count toward cost and time."""
    answered = sum(u["answered"] for u in usage)
    kept = sum(u["preferences"] for u in usage)
    rejected = sum(sum(u["rejected"].values()) for u in usage)
    return {
        "cost_per_1000_posts": round(1000 * sum(u["cost"] for u in usage) / answered, 4) if answered else None,
        "seconds_per_batch": round(sum(u["seconds"] for u in usage) / len(usage), 1) if usage else None,
        "rejected_rate": _ratio(rejected, kept + rejected),
        "failed_batches": sum(u["batch"] is None for u in usage),
    }
