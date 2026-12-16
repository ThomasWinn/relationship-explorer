"""Where data lives on disk, and the small file helpers the collectors share."""

import csv
import json
from collections.abc import Iterable, Iterator
from datetime import UTC, datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = REPO_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"  # API responses as fetched, gitignored
PROCESSED_DIR = DATA_DIR / "processed"  # tables built from raw, gitignored
PRIVATE_DIR = DATA_DIR / "private"  # transcripts: never in the repo or the deployed app


def read_list(path: Path) -> list[str]:
    """Read a one-item-per-line file; '#' starts a comment."""
    items = []
    for line in path.read_text().splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            items.append(line)
    return items


def kept_videos(path: Path = DATA_DIR / "videos.csv") -> list[dict]:
    """Rows of the video shortlist with anything in the keep column."""
    with path.open(newline="") as f:
        return [row for row in csv.DictReader(f) if row["keep"].strip()]


def now_utc() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def write_jsonl(path: Path, records: Iterable[dict]) -> int:
    """Write records to path atomically, so a crash never leaves a half file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".part")
    n = 0
    with tmp.open("w") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
            n += 1
    tmp.rename(path)
    return n


def read_jsonl(path: Path) -> Iterator[dict]:
    with path.open() as f:
        for line in f:
            if line.strip():
                yield json.loads(line)
