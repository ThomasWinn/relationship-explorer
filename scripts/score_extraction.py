#!/usr/bin/env python3
"""Score each model's extraction run against the hand labels.

Reads evals/extraction/labels.jsonl (reddit_labels.jsonl for --set reddit-labels) and every run saved under
data/processed/extractions/<model>/<prompt version>/<set>/, each model at its own
prompt's current version (Claude models share one, Qwen has its own) unless
--prompt-version names one for all, and prints a row per model. "F1 (w)" counts each post as the posts it stands for in the corpus; the other
columns count each eval post once. Below the table, each F1 gets a 95% range from
resampling the posts, with each model's gap to the best on the same resamples.

--diff MODEL lists, for each post the model got wrong, the rows it missed and
the rows it added, with their quotes, for prompt work. It refuses the test set: test
posts are scored, never read.

Usage:
    uv run python scripts/score_extraction.py --set tune
    uv run python scripts/score_extraction.py --set tune --diff claude-haiku-5-5
    uv run python scripts/score_extraction.py --set test
"""

from __future__ import annotations

import argparse
import sys

import duckdb

from relationship_explorer.build import DB_PATH, EXTRACTIONS_DIR
from relationship_explorer.extraction import PROMPTS, family
from relationship_explorer.extraction_eval import (
    DRAFT_MODEL,
    LABELS_PATH,
    REDDIT_LABELS_PATH,
    REDDIT_SAMPLE_PATH,
    SAMPLE_PATH,
    bootstrap_f1,
    interval,
    post_key,
    run_costs,
    score,
)
from relationship_explorer.storage import read_jsonl

COLUMNS = [("prompt", 9), ("answered", 9), ("F1", 5), ("F1 (w)", 6), ("prec", 5), ("recall", 6), ("topic F1", 8),
           ("none ok", 7), ("dealbr.", 7), ("quote", 5), ("rejected", 8), ("$/1k posts", 10), ("s/batch", 7)]


def show(value: float | None) -> str:
    return "—" if value is None else f"{value:g}"


def predictions(run) -> dict[str, list[dict]]:
    return {post_key(r["post_id"]): r["preferences"]
            for path in sorted(run.glob("batch-*.jsonl")) for r in read_jsonl(path)}


def diff(labels: dict, predicted: dict, texts: dict) -> None:
    for key, labeled in labels.items():
        gold = {(r["topic"], r["stance"]): r for r in labeled}
        pred = {(r["topic"], r["stance"]): r for r in predicted.get(key, [])}
        missed, extra = gold.keys() - pred.keys(), pred.keys() - gold.keys()
        dealbreakers = [pair for pair in gold.keys() & pred.keys()
                        if gold[pair]["dealbreaker"] is not None and gold[pair]["dealbreaker"] != pred[pair]["dealbreaker"]]
        if not (missed or extra or dealbreakers):
            continue
        text = texts[key]
        print(f"\n{key}" + ("" if key in predicted else "  (not answered)"))
        for pair in sorted(missed):
            print(f"  missed  {pair[0]}/{pair[1]}: “{text[gold[pair]['start']:gold[pair]['end']]}”")
        for pair in sorted(extra):
            print(f"  extra   {pair[0]}/{pair[1]}: “{pred[pair]['quote']}”")
        for pair in dealbreakers:
            print(f"  dealbreaker {pair[0]}/{pair[1]}: labeled {gold[pair]['dealbreaker']}, "
                  f"model {pred[pair]['dealbreaker']}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--set", choices=["tune", "test", "reddit-labels"], default="tune")
    parser.add_argument("--prompt-version", help="score this version for every model")
    parser.add_argument("--diff", metavar="MODEL", help="list one model's mistakes (not on the test posts)")
    args = parser.parse_args()
    if args.diff and args.set == "test":
        sys.exit("--diff refuses the test set: test posts are scored, never read.")

    reddit = args.set == "reddit-labels"
    sample_path, labels_path = (REDDIT_SAMPLE_PATH, REDDIT_LABELS_PATH) if reddit else (SAMPLE_PATH, LABELS_PATH)
    sample = {r["key"]: r for r in read_jsonl(sample_path)}
    labels = ({r["key"]: r["preferences"] for r in read_jsonl(labels_path) if r["split"] == args.set}
              if labels_path.exists() else {})
    if not labels:
        sys.exit(f"No {args.set} posts are labeled yet.")
    con = duckdb.connect(str(DB_PATH), read_only=True)
    texts = {key: text for post_id, text in con.execute(
                 "SELECT post_id, text FROM posts WHERE (platform = 'reddit') = ?", [reddit]).fetchall()
             if (key := post_key(post_id)) in labels}
    con.close()
    weights = {key: sample[key]["weight"] for key in labels}
    # The draft run is left out: the labels started from it, so it would score itself.
    runs = {d.name: run for d in sorted(EXTRACTIONS_DIR.iterdir()) if d.is_dir() and d.name != DRAFT_MODEL
            if (run := d / (args.prompt_version or PROMPTS[family(d.name)].version) / args.set).is_dir()}

    if args.diff:
        if args.diff not in runs:
            sys.exit(f"No {args.set} run for {args.diff} with its current prompt.")
        diff(labels, predictions(runs[args.diff]), texts)
        return

    total = sum(r["split"] == args.set for r in sample.values())
    rows = sum(len(p) for p in labels.values())
    print(f"{args.set} set: {len(labels)} of {total} posts labeled, {rows} preferences\n")
    if not runs:
        sys.exit("No runs with these prompts yet.")
    width = max(len(m) for m in runs)
    print(f"{'model':{width}}  " + "  ".join(f"{name:>{w}}" for name, w in COLUMNS))
    f1s, predicted_by = {}, {}
    for model, run in runs.items():
        predicted = predicted_by[model] = predictions(run)
        plain, weighted = score(labels, predicted, texts), score(labels, predicted, texts, weights)
        f1s[model] = plain["f1"]
        usage = run_costs(list(read_jsonl(run / "usage.jsonl"))) if (run / "usage.jsonl").exists() else {}
        values = [run.parts[-2], f"{len(predicted.keys() & labels.keys())}/{len(labels)}", show(plain["f1"]), show(weighted["f1"]),
                  show(plain["precision"]), show(plain["recall"]), show(plain["topic_f1"]),
                  show(plain["no_preference_right"]), show(plain["dealbreaker_agreement"]),
                  show(plain["quote_overlap"]), show(usage.get("rejected_rate")),
                  show(usage.get("cost_per_1000_posts")), show(usage.get("seconds_per_batch"))]
        print(f"{model:{width}}  " + "  ".join(f"{v:>{w}}" for v, (_, w) in zip(values, COLUMNS, strict=True)))

    if len(runs) > 1 and None not in f1s.values():
        draws = bootstrap_f1(labels, predicted_by, texts)
        best = max(f1s, key=f1s.get)
        print(f"\nF1 with its 95% range over {len(draws[best]):,} resamples of these posts, and the gap to the best "
              "F1 on the same resamples. A gap whose range stays below zero is clearly behind.")
        for model in runs:
            low, high = interval(draws[model])
            line = f"{model:{width}}  {f1s[model]:.3f} [{low:.2f}, {high:.2f}]"
            if model != best:
                gap_low, gap_high = interval([a - b for a, b in zip(draws[model], draws[best], strict=True)])
                line += (f"   gap {f1s[model] - f1s[best]:+.3f} [{gap_low:+.2f}, {gap_high:+.2f}]"
                         + ("  clearly behind" if gap_high < 0 else ""))
            print(line)


if __name__ == "__main__":
    main()
