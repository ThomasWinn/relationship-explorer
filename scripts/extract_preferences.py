#!/usr/bin/env python3
"""Extract preferences from YouTube comments, Bluesky posts and Reddit posts with one model.

--set tune or test runs on that split of the eval sample (evals/extraction/sample.jsonl),
for scoring. --set fresh runs on 200 random posts outside the eval sample, drawn with a
fixed seed: nothing labels them, so their rows are read by hand to check precision on
posts like the whole corpus. --set all runs on every YouTube and Bluesky post;
--set reddit runs on the 7,500 Reddit posts in evals/extraction/reddit_sample.jsonl, and
--set reddit-labels on the 50 of them labeled by hand, for scoring. build_db.py loads
only the all and reddit runs into the preferences table. Output goes to
data/processed/extractions/<model>/<prompt version>/<set>/. Reruns skip posts
already saved, so a stopped run picks up where it left off.

--effort sets a Claude model's effort (default low, as the comparison uses). Another
effort saves under <model>-<effort>, so it never mixes with the comparison's runs:
claude-opus-5-5 at max effort drafts the labels on the labeling page.

Claude models share one prompt and get 20 posts per request; a local model gets
Qwen's prompt and one post per request (see PROMPTS in extraction.py). --thinking lets
a local model think before answering, with Qwen's thinking prompt, and saves under
<model>-thinking.

Models whose id starts with "claude-" go to the Claude API (reads ANTHROPIC_API_KEY
from .env). Any other id goes to LM Studio's local server on 127.0.0.1:1234, which
must be running. Batches are traced in Langfuse when its keys are in .env, with token
counts and no post text.

--shard K/N takes every Nth post starting from the Kth, so N processes can share one
run's folder: each batch file is created exclusively, so no two write the same one.

Usage:
    uv run python scripts/extract_preferences.py --model claude-haiku-5-5 --set tune
    uv run python scripts/extract_preferences.py --model qwen/qwen4-35b-a3b --set tune --limit 20
    uv run python scripts/extract_preferences.py --model claude-opus-5-5 --effort max --batch-size 5 --set test
"""

from __future__ import annotations

import argparse
import os
import random

import duckdb
from dotenv import load_dotenv

from relationship_explorer.build import DB_PATH, EXTRACTIONS_DIR
from relationship_explorer.extraction import (
    BATCH_SIZES,
    EFFORT,
    PROMPTS,
    ClaudeModel,
    Item,
    LocalModel,
    family,
    run,
)
from relationship_explorer.extraction_eval import (
    REDDIT_SAMPLE_PATH,
    SAMPLE_PATH,
    post_key,
)
from relationship_explorer.storage import read_jsonl

FRESH_SIZE, FRESH_SEED = 200, 7

POSTS = """
SELECT p.post_id, p.platform, p.text, v.title
FROM posts p LEFT JOIN videos v ON p.platform = 'youtube' AND v.video_id = p.thread_id
WHERE p.platform IN (SELECT unnest(?::VARCHAR[]))
ORDER BY p.post_id
"""


def load_items(which: str) -> list[Item]:
    reddit = which.startswith("reddit")
    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        rows = con.execute(POSTS, [["reddit"] if reddit else ["youtube", "bluesky"]]).fetchall()
    items = [Item(post_id=r[0], platform=r[1], text=r[2], video=r[3]) for r in rows]
    if which == "all":
        return items
    if which == "fresh":
        sampled = {r["key"] for r in read_jsonl(SAMPLE_PATH)}
        return random.Random(FRESH_SEED).sample([i for i in items if post_key(i.post_id) not in sampled], FRESH_SIZE)
    by_key = {post_key(item.post_id): item for item in items}
    if reddit:  # the batch covers the labeled posts too
        return [by_key[r["key"]] for r in read_jsonl(REDDIT_SAMPLE_PATH) if which in ("reddit", r["split"])]
    return [by_key[r["key"]] for r in read_jsonl(SAMPLE_PATH) if r["split"] == which]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--model", required=True)
    p.add_argument("--set", choices=["tune", "test", "fresh", "all", "reddit-labels", "reddit"], default="tune")
    p.add_argument("--limit", type=int, help="extract at most this many posts")
    p.add_argument("--shard", metavar="K/N", help="take every Nth post from the Kth, to run N processes at once")
    p.add_argument("--effort", choices=["low", "medium", "high", "xhigh", "max"], default=EFFORT)
    p.add_argument("--thinking", action="store_true", help="let a local model think before it answers (slower)")
    p.add_argument("--batch-size", type=int, help="posts per request (default: 20 for Claude, 1 for Qwen)")
    args = p.parse_args()

    load_dotenv()
    langfuse = None
    if os.environ.get("LANGFUSE_PUBLIC_KEY"):
        from langfuse import get_client

        langfuse = get_client()  # also collects the Anthropic SDK's own spans
    label = args.model.rsplit("/", 1)[-1]  # LM Studio ids can carry a publisher: qwen/qwen4-35b-a3b
    if args.thinking:
        label += "-thinking"
    prompt = PROMPTS[family(label)]
    if args.model.startswith("claude-"):
        call_model = ClaudeModel(args.model, effort=args.effort, prompt=prompt)
    else:
        call_model = LocalModel(args.model, langfuse, prompt=prompt, thinking=args.thinking)

    items = load_items(args.set)[: args.limit]
    if args.shard:
        k, n = map(int, args.shard.split("/"))
        items = items[k - 1::n]
    name = label if args.effort == EFFORT else f"{label}-{args.effort}"
    out_dir = EXTRACTIONS_DIR / name / prompt.version / args.set
    print(f"{args.model}, prompt {prompt.version}, set {args.set}: {len(items)} posts -> {out_dir}")
    summary = run(items, call_model, out_dir, label, prompt.version,
                  batch_size=args.batch_size or BATCH_SIZES[family(args.model)] if not args.thinking else 1, langfuse=langfuse)
    if langfuse:
        langfuse.flush()
    print(f"\n{summary['posts']} posts extracted, {summary['preferences']} preferences, "
          f"{summary['rejected']} rejected, {summary['missing']} skipped by the model, "
          f"{summary['failed_batches']} failed batches, ${summary['cost']:.4f}")


if __name__ == "__main__":
    main()
