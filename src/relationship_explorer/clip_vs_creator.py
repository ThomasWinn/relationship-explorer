"""The clip-vs-creator eval: does a transcript give each stretch of a reaction video the right speaker?

Hand labels live in evals/clip_vs_creator/labels.csv as video_id,start,end,role
with MM:SS times. A transcript is scored second by second over the labeled time
only: a second counts as correct when the transcript segment covering it has the
labeled role, and as wrong when no segment covers it.
"""

import csv
import itertools
import statistics
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from relationship_explorer.schema import Role
from relationship_explorer.storage import REPO_ROOT
from relationship_explorer.transcripts import parse_time

LABELS_PATH = REPO_ROOT / "evals" / "clip_vs_creator" / "labels.csv"


@dataclass(frozen=True)
class Span:
    start_s: int
    end_s: int
    role: str


@dataclass(frozen=True)
class VideoScore:
    labeled_s: int
    correct_s: int
    untranscribed_s: int  # labeled seconds no transcript segment covers, mostly pauses
    median_split_offset_s: float | None  # how far predicted role changes sit from labeled ones

    @property
    def correct_share(self) -> float:
        return self.correct_s / self.labeled_s if self.labeled_s else 0.0

    @property
    def transcribed_correct_share(self) -> float:
        """Right role among the seconds the transcript covers: speaker mix-ups only, pauses aside."""
        transcribed = self.labeled_s - self.untranscribed_s
        return self.correct_s / transcribed if transcribed else 0.0


def load_labels(path: Path = LABELS_PATH) -> dict[str, list[Span]]:
    """Labels by video id, checked: known roles, end after start, no overlaps within a video."""
    by_video: dict[str, list[Span]] = defaultdict(list)
    with path.open(newline="") as f:
        for line, row in enumerate(csv.DictReader(f), start=2):
            span = Span(parse_time(row["start"]), parse_time(row["end"]), row["role"].strip())
            if span.role not in set(Role):
                raise ValueError(f"line {line}: role must be one of {[r.value for r in Role]}, not {span.role!r}")
            if span.end_s <= span.start_s:
                raise ValueError(f"line {line}: end must come after start")
            by_video[row["video_id"].strip()].append(span)
    for video_id, spans in by_video.items():
        spans.sort(key=lambda s: s.start_s)
        for before, after in itertools.pairwise(spans):
            if after.start_s < before.end_s:
                raise ValueError(f"{video_id}: labels overlap at {after.start_s}s")
    return dict(by_video)


def _role_at(spans: list[Span], second: int) -> str | None:
    for span in spans:
        # A zero-length segment still covers the second it starts in.
        if span.start_s <= second < max(span.end_s, span.start_s + 1):
            return span.role
    return None


def _splits(spans: list[Span]) -> list[int]:
    ordered = sorted(spans, key=lambda s: s.start_s)
    return [b.start_s for a, b in itertools.pairwise(ordered) if a.role != b.role]


def score_video(labels: list[Span], predicted: list[Span]) -> VideoScore:
    labeled = correct = untranscribed = 0
    for span in labels:
        for second in range(span.start_s, span.end_s):
            role = _role_at(predicted, second)
            labeled += 1
            correct += role == span.role
            untranscribed += role is None
    label_splits, predicted_splits = _splits(labels), _splits(predicted)
    offset = None
    if label_splits and predicted_splits:
        offset = statistics.median(min(abs(s - p) for p in predicted_splits) for s in label_splits)
    return VideoScore(labeled_s=labeled, correct_s=correct, untranscribed_s=untranscribed,
                      median_split_offset_s=offset)
