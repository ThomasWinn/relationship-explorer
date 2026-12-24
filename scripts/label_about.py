#!/usr/bin/env python3
"""Hand-label who each claim in the extraction eval is about, correcting Opus 5.6's drafts.

Shows one claim at a time with its post and the draft tag. Press Enter to accept the draft,
or type a tag's letter and Enter to change it; b goes back one, q stops. Each answer is
saved at once to evals/extraction/about_labels.jsonl, which holds no post text, and the next
run starts at the first claim without a label. The rules are in evals/extraction/README.md.

Usage:
    uv run python scripts/label_about.py
"""

from __future__ import annotations

from relationship_explorer.about import (
    ABOUT_LABELS_PATH,
    PROMPT,
    labeled_claims,
    read_tags,
    save_about_label,
)
from relationship_explorer.build import ABOUT_DIR
from relationship_explorer.queries import open_db
from relationship_explorer.storage import read_jsonl

DRAFTS = ABOUT_DIR / "claude-opus-5-6-xhigh" / PROMPT.version / "labels"
KEYS = {"w": "women", "m": "men", "p": "people", "1": "one_person", "u": "unclear"}
BOLD, DIM, OFF = "\033[1m", "\033[2m", "\033[0m"


def main() -> None:
    with open_db() as con:
        claims = labeled_claims(con)
    drafts = read_tags(DRAFTS)
    labels = {r["claim_key"]: r["about"] for r in read_jsonl(ABOUT_LABELS_PATH)} if ABOUT_LABELS_PATH.exists() else {}
    i = next((n for n, c in enumerate(claims) if c.key not in labels), len(claims))
    while i < len(claims):
        claim = claims[i]
        suggested = labels.get(claim.key) or drafts.get(claim.key)
        post = claim.post.replace(claim.quote, f"{OFF}{BOLD}{claim.quote}{OFF}{DIM}", 1)
        print(f"\n{'─' * 80}\n{i + 1} of {len(claims)}   topic: {claim.topic}   video: {claim.video or 'none'}\n")
        print(f"{DIM}{post}{OFF}\n")
        print(f"Who is the bold part about?  {'  '.join(f'{k}={v}' for k, v in KEYS.items())}  b=back  q=quit")
        choice = input(f"[{suggested or 'no draft'}] ").strip().lower()
        if choice == "q":
            break
        if choice == "b":
            i = max(0, i - 1)
            continue
        about = KEYS.get(choice) if choice else suggested
        if about is None:
            print("Type one of the letters above.")
            continue
        save_about_label(claim.key, about)
        labels[claim.key] = about
        i += 1
    changed = sum(labels[k] != drafts.get(k) for k in labels)
    print(f"\n{len(labels)} of {len(claims)} labeled, {changed} changed from the draft.")


if __name__ == "__main__":
    main()
