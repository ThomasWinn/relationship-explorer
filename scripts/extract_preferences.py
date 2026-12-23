#!/usr/bin/env python3
"""Extract preferences from YouTube comments and Bluesky posts with one model.

--set tune or test runs on that split of the eval sample (evals/extraction/sample.jsonl),
for scoring. --set all runs on every YouTube and Bluesky post; build_db.py loads only
these full runs into the preferences table. Output goes to
data/processed/extractions/<model>/<prompt version>/<set>/. Reruns skip posts
already saved, so a stopped run picks up where it left off.

--effort sets a Claude model's effort (default low, as the comparison uses). Another
effort saves under <model>-<effort>, so it never mixes with the comparison's runs:
claude-opus-5-5 at max effort drafts the labels on the labeling page.

Claude models share one prompt and get 20 posts per request; a local model gets
Qwen's prompt and one post per request (see PROMPTS in extraction.py).

Models whose id starts with "claude-" go to the Claude API (reads ANTHROPIC_API_KEY
from .env). Any other id goes to LM Studio's local server on 127.0.0.1:1234, which
must be running. Batches are traced in Langfuse when its keys are in .env, with token
counts and no post text.

Usage:
    uv run python scripts/extract_preferences.py --model claude-haiku-5-5 --set tune
    uv run python scripts/extract_preferences.py --model qwen/qwen4-35b-a3b --set tune --limit 20
    uv run python scripts/extract_preferences.py --model claude-opus-5-5 --effort max --batch-size 5 --set test
"""

from __future__ import annotations

import argparse
import os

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
from relationship_explorer.extraction_eval import SAMPLE_PATH, post_key
from relationship_explorer.storage import read_jsonl

POSTS = """
SELECT p.post_id, p.platform, p.text, v.title
FROM posts p LEFT JOIN videos v ON p.platform = 'youtube' AND v.video_id = p.thread_id
WHERE p.platform IN ('youtube', 'bluesky')
ORDER BY p.post_id
"""


def load_items(which: str) -> list[Item]:
    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        items = [Item(post_id=r[0], platform=r[1], text=r[2], video=r[3]) for r in con.execute(POSTS).fetchall()]
    if which == "all":
        return items
    by_key = {post_key(item.post_id): item for item in items}
    return [by_key[r["key"]] for r in read_jsonl(SAMPLE_PATH) if r["split"] == which]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--model", required=True)
    p.add_argument("--set", choices=["tune", "test", "all"], default="tune")
    p.add_argument("--limit", type=int, help="extract at most this many posts")
    p.add_argument("--effort", choices=["low", "medium", "high", "xhigh", "max"], default=EFFORT)
    p.add_argument("--batch-size", type=int, help="posts per request (default: 20 for Claude, 1 for Qwen)")
    args = p.parse_args()

    load_dotenv()
    langfuse = None
    if os.environ.get("LANGFUSE_PUBLIC_KEY"):
        from langfuse import get_client

        langfuse = get_client()  # also collects the Anthropic SDK's own spans
    prompt = PROMPTS[family(args.model)]
    if args.model.startswith("claude-"):
        call_model = ClaudeModel(args.model, effort=args.effort, prompt=prompt)
    else:
        call_model = LocalModel(args.model, langfuse, prompt=prompt)

    items = load_items(args.set)[: args.limit]
    label = args.model.rsplit("/", 1)[-1]  # LM Studio ids can carry a publisher: qwen/qwen4-35b-a3b
    name = label if args.effort == EFFORT else f"{label}-{args.effort}"
    out_dir = EXTRACTIONS_DIR / name / prompt.version / args.set
    print(f"{args.model}, prompt {prompt.version}, set {args.set}: {len(items)} posts -> {out_dir}")
    summary = run(items, call_model, out_dir, label, prompt.version,
                  batch_size=args.batch_size or BATCH_SIZES[family(args.model)], langfuse=langfuse)
    if langfuse:
        langfuse.flush()
    print(f"\n{summary['posts']} posts extracted, {summary['preferences']} preferences, "
          f"{summary['rejected']} rejected, {summary['missing']} skipped by the model, "
          f"{summary['failed_batches']} failed batches, ${summary['cost']:.4f}")


if __name__ == "__main__":
    main()
