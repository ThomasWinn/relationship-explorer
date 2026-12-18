#!/usr/bin/env python3
"""Score each model's transcripts against the clip-vs-creator hand labels.

For every model folder under data/private/transcripts/, prints the share of
labeled seconds given the right role (creator or clip) and the median distance
between labeled and predicted role changes, per video and overall. Only videos
that model has transcribed are scored; the count shows how many that is.

Usage:
    uv run python scripts/score_clip_vs_creator.py
"""

from __future__ import annotations

import json
import statistics
import sys

from relationship_explorer.clip_vs_creator import Span, load_labels, score_video
from relationship_explorer.storage import PRIVATE_DIR


def main() -> None:
    labels = load_labels()
    if not labels:
        sys.exit("No labels yet: see evals/clip_vs_creator/README.md.")
    model_dirs = sorted(d for d in (PRIVATE_DIR / "transcripts").glob("*") if d.is_dir())
    if not model_dirs:
        sys.exit("No transcripts yet: run scripts/transcribe_videos.py first.")

    for model_dir in model_dirs:
        scores = {}
        for video_id, video_labels in labels.items():
            path = model_dir / f"{video_id}.json"
            if path.exists():
                segments = json.loads(path.read_text())["segments"]
                predicted = [Span(s["start_s"], s["end_s"], s["role"]) for s in segments]
                scores[video_id] = score_video(video_labels, predicted)

        print(f"\n{model_dir.name}: {len(scores)} of {len(labels)} labeled videos transcribed")
        for video_id, score in scores.items():
            offset = "-" if score.median_split_offset_s is None else f"{score.median_split_offset_s:.0f}s"
            print(f"  {video_id}  {score.correct_share:6.1%} right  {score.transcribed_correct_share:6.1%} when transcribed  "
                  f"{score.untranscribed_s / score.labeled_s:5.1%} untranscribed  split offset {offset:>4}  "
                  f"({score.labeled_s}s labeled)")
        if scores:
            labeled = sum(s.labeled_s for s in scores.values())
            correct = sum(s.correct_s for s in scores.values())
            untranscribed = sum(s.untranscribed_s for s in scores.values())
            offsets = [s.median_split_offset_s for s in scores.values() if s.median_split_offset_s is not None]
            median = f"{statistics.median(offsets):.0f}s" if offsets else "-"
            print(f"  overall      {correct / labeled:6.1%} right  {correct / (labeled - untranscribed):6.1%} when transcribed  "
                  f"{untranscribed / labeled:5.1%} untranscribed  split offset {median:>4}  ({labeled}s labeled)")


if __name__ == "__main__":
    main()
