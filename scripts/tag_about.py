#!/usr/bin/env python3
"""Tag who each claim is about: women, men, people, one person, or unclear.

--set labels tags the claims in the extraction eval's hand labels, and scores them against
evals/extraction/about_labels.jsonl once those exist (see label_about_server.py). --set all tags
every claim in the preferences table; build_db.py loads only these full runs. Output goes to
data/processed/about/<model>/<prompt version>/<set>/. Reruns skip claims already tagged.

An effort other than low saves under <model>-<effort>. claude-opus-5-6 at xhigh drafts the
hand labels, so label_about_server.py opens on its tags. Reads ANTHROPIC_API_KEY from .env.

Usage:
    uv run python scripts/tag_about.py --model claude-opus-5-6 --effort xhigh --set labels
    uv run python scripts/tag_about.py --model claude-sonnet-5-6 --set labels
    uv run python scripts/tag_about.py --model claude-sonnet-5-6 --set all
"""

from __future__ import annotations

import argparse
import os

from dotenv import load_dotenv

from relationship_explorer.about import (
    ABOUT_LABELS_PATH,
    PROMPT,
    AboutResult,
    labeled_claims,
    read_tags,
    saved_claims,
    score_about,
    tag,
)
from relationship_explorer.build import ABOUT_DIR
from relationship_explorer.extraction import EFFORT, ClaudeModel
from relationship_explorer.queries import open_db
from relationship_explorer.storage import read_jsonl


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--model", required=True)
    p.add_argument("--set", choices=["labels", "all"], default="labels")
    p.add_argument("--effort", choices=["low", "medium", "high", "xhigh", "max"], default=EFFORT)
    args = p.parse_args()

    load_dotenv()
    langfuse = None
    if os.environ.get("LANGFUSE_PUBLIC_KEY"):
        from langfuse import get_client

        langfuse = get_client()  # collects the Anthropic SDK's own spans: token counts, no post text
    with open_db() as con:
        claims = labeled_claims(con) if args.set == "labels" else saved_claims(con)
    name = args.model if args.effort == EFFORT else f"{args.model}-{args.effort}"
    out_dir = ABOUT_DIR / name / PROMPT.version / args.set
    print(f"{args.model} at {args.effort}, prompt {PROMPT.version}: {len(claims)} claims -> {out_dir}")
    call_model = ClaudeModel(args.model, effort=args.effort, prompt=PROMPT, output_format=AboutResult)
    s = tag(claims, call_model, out_dir, args.model, PROMPT.version)
    if langfuse:
        langfuse.flush()
    print(f"\n{s['tagged']} tagged, {s['rejected']} rejected, {s['missing']} skipped, "
          f"{s['failed_batches']} failed batches, ${s['cost']:.4f}")

    if args.set == "labels" and ABOUT_LABELS_PATH.exists():
        labels = {r["claim_key"]: r["about"] for r in read_jsonl(ABOUT_LABELS_PATH)}
        tags, by_key = read_tags(out_dir), {c.key: c for c in claims}
        result = score_about(labels, tags)
        print(f"\n{result['right']} of {result['claims']} labeled claims right ({result['right'] / result['claims']:.0%})")
        for key in result["wrong"]:
            print(f"  tagged {tags.get(key)}, labeled {labels[key]}: {by_key[key].quote[:100]!r}")


if __name__ == "__main__":
    main()
