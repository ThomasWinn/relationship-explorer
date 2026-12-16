"""Checks the committed clip-vs-creator labels, so a bad row fails CI before it skews a score."""

from relationship_explorer.clip_vs_creator import LABELS_PATH, load_labels
from relationship_explorer.storage import DATA_DIR, kept_videos


def test_labels_file_is_valid():
    load_labels(LABELS_PATH)  # raises on a bad time, role or overlap


def test_labeled_videos_are_kept_reaction_videos():
    labels = load_labels(LABELS_PATH)
    if not labels:
        return
    reaction = {row["video_id"] for row in kept_videos(DATA_DIR / "videos.csv") if row["kind"] == "reaction"}
    assert set(labels) <= reaction, f"not kept reaction videos: {sorted(set(labels) - reaction)}"
