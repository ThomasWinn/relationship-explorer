"""DuckDB tables matching the models in schema.py."""

from collections.abc import Iterable
from enum import StrEnum

import duckdb
from pydantic import BaseModel

from relationship_explorer.schema import (
    Gender,
    Platform,
    Preference,
    Role,
    Stance,
    Topic,
    VideoKind,
)


def _one_of(column: str, enum: type[StrEnum]) -> str:
    values = ", ".join(f"'{member.value}'" for member in enum)
    return f"CHECK ({column} IN ({values}))"


PREFERENCES_DDL = f"""
CREATE TABLE IF NOT EXISTS preferences (
    post_id        VARCHAR NOT NULL,
    model          VARCHAR NOT NULL,
    prompt_version VARCHAR NOT NULL,
    topic          VARCHAR NOT NULL {_one_of("topic", Topic)},
    stance         VARCHAR NOT NULL {_one_of("stance", Stance)},
    dealbreaker    BOOLEAN,
    speaker_gender VARCHAR {_one_of("speaker_gender", Gender)},
    speaker_age    INTEGER,
    quote          VARCHAR NOT NULL,
    source_url     VARCHAR NOT NULL
)
"""

EMBEDDING_DIM = 384  # BAAI/bge-small-en-v1.5

POST_EMBEDDINGS_DDL = f"""
CREATE TABLE IF NOT EXISTS post_embeddings (
    post_id   VARCHAR NOT NULL,
    model     VARCHAR NOT NULL,
    embedding FLOAT[{EMBEDDING_DIM}] NOT NULL,
    PRIMARY KEY (post_id, model)
)
"""

POSTS_DDL = f"""
CREATE TABLE IF NOT EXISTS posts (
    post_id    VARCHAR PRIMARY KEY,
    platform   VARCHAR NOT NULL {_one_of("platform", Platform)},
    thread_id  VARCHAR,
    channel    VARCHAR,
    url        VARCHAR,
    text       VARCHAR NOT NULL,
    posted_at  TIMESTAMPTZ,
    fetched_at TIMESTAMPTZ NOT NULL
)
"""

VIDEOS_DDL = f"""
CREATE TABLE IF NOT EXISTS videos (
    video_id     VARCHAR PRIMARY KEY,
    channel      VARCHAR NOT NULL,
    kind         VARCHAR NOT NULL {_one_of("kind", VideoKind)},
    title        VARCHAR NOT NULL,
    description  VARCHAR NOT NULL,
    published_at TIMESTAMPTZ NOT NULL,
    duration_s   INTEGER NOT NULL,
    url          VARCHAR NOT NULL,
    fetched_at   TIMESTAMPTZ NOT NULL
)
"""

# Lives in data/private/transcripts.duckdb, never in the explorer DB the app ships.
TRANSCRIPT_SEGMENTS_DDL = f"""
CREATE TABLE IF NOT EXISTS transcript_segments (
    video_id VARCHAR NOT NULL,
    model    VARCHAR NOT NULL,
    seg      INTEGER NOT NULL,
    start_s  INTEGER NOT NULL,
    end_s    INTEGER NOT NULL,
    role     VARCHAR NOT NULL {_one_of("role", Role)},
    speaker  VARCHAR NOT NULL,
    text     VARCHAR NOT NULL,
    PRIMARY KEY (video_id, model, seg)
)
"""

COLUMNS = list(Preference.model_fields)


def create_tables(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(PREFERENCES_DDL)
    con.execute(POSTS_DDL)
    con.execute(VIDEOS_DDL)
    con.execute(POST_EMBEDDINGS_DDL)


def insert_preference(con: duckdb.DuckDBPyConnection, pref: Preference) -> None:
    row = pref.model_dump(mode="json")
    placeholders = ", ".join("?" for _ in COLUMNS)
    con.execute(
        f"INSERT INTO preferences ({', '.join(COLUMNS)}) VALUES ({placeholders})",
        [row[c] for c in COLUMNS],
    )


def insert_rows(con: duckdb.DuckDBPyConnection, table: str, rows: Iterable[BaseModel]) -> int:
    """Insert validated models into a table whose columns match the model's fields."""
    rows = [r.model_dump(mode="json") for r in rows]
    if not rows:
        return 0
    columns = list(rows[0])
    placeholders = ", ".join("?" for _ in columns)
    con.executemany(
        f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders})",
        [[r[c] for c in columns] for r in rows],
    )
    return len(rows)
