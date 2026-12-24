"""DuckDB tables matching the models in schema.py."""

import hashlib
from collections.abc import Iterable
from enum import StrEnum

import duckdb
from pydantic import BaseModel

from relationship_explorer.schema import (
    About,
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

# Who each claim is about, tagged after extraction and kept apart from it: see about.py.
CLAIM_ABOUT_DDL = f"""
CREATE TABLE IF NOT EXISTS claim_about (
    claim_key      VARCHAR PRIMARY KEY,
    about          VARCHAR NOT NULL {_one_of("about", About)},
    model          VARCHAR NOT NULL,
    prompt_version VARCHAR NOT NULL
)
"""
# claim_key() for a preferences row f
CLAIM_KEY_SQL = "left(sha256(f.post_id || chr(10) || f.topic || chr(10) || f.quote), 16)"


def claim_key(post_id: str, topic: str, quote: str) -> str:
    """Names a claim without its text, so tags and labels can be saved apart from the posts."""
    return hashlib.sha256(f"{post_id}\n{topic}\n{quote}".encode()).hexdigest()[:16]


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

# One row per person per four-minute date: each date appears twice, once from each side (iid rates pid).
# Ratings are 1-10. The *1_1, *4_1 and *2_1 preferences are 100 points shared among six attributes,
# except waves 6-9, which rated each 1-10. Codes (race, field_cd, career_c, goal, date_freq, go_out)
# are listed in "Speed Dating Data Key.doc". See data/README.md.
_PREFERENCES = ", ".join(
    f"{attr}{suffix} DOUBLE"
    for suffix in ("1_1", "4_1", "2_1", "7_2")
    for attr in ("attr", "sinc", "intel", "fun", "amb", "shar")
)
SPEED_DATES_DDL = f"""
CREATE TABLE IF NOT EXISTS speed_dates (
    iid       INTEGER NOT NULL,
    pid       INTEGER,
    wave      INTEGER NOT NULL,
    gender    VARCHAR NOT NULL {_one_of("gender", Gender)},
    round     INTEGER NOT NULL,
    dec       BOOLEAN NOT NULL,
    dec_o     BOOLEAN NOT NULL,
    match     BOOLEAN NOT NULL,
    int_corr  DOUBLE,
    samerace  BOOLEAN,
    age       INTEGER,
    age_o     INTEGER,
    race      INTEGER,
    race_o    INTEGER,
    imprace   DOUBLE,
    imprelig  DOUBLE,
    field_cd  INTEGER,
    career_c  INTEGER,
    income    DOUBLE,
    goal      INTEGER,
    date_freq INTEGER,
    go_out    INTEGER,
    attr      DOUBLE,
    sinc      DOUBLE,
    intel     DOUBLE,
    fun       DOUBLE,
    amb       DOUBLE,
    shar      DOUBLE,
    liking    DOUBLE,
    prob      DOUBLE,
    {_PREFERENCES},
    you_call  INTEGER,
    them_cal  INTEGER,
    date_3    BOOLEAN,
    numdat_3  INTEGER
)
"""

# One row per person surveyed in 2017; partner columns describe their last partner if they were single.
# Shares of the US population need the weight column. See data/README.md.
COUPLES_DDL = f"""
CREATE TABLE IF NOT EXISTS couples (
    caseid                   INTEGER PRIMARY KEY,
    weight                   DOUBLE NOT NULL,
    partnership              VARCHAR NOT NULL,
    gender                   VARCHAR NOT NULL {_one_of("gender", Gender)},
    age                      INTEGER,
    education                VARCHAR,
    race_ethnicity           VARCHAR,
    household_income         VARCHAR,
    sexual_identity          VARCHAR,
    party_id                 VARCHAR,
    religious_attendance     VARCHAR,
    same_sex_couple          BOOLEAN,
    lives_with_partner       BOOLEAN,
    partner_gender           VARCHAR CHECK (partner_gender IN ('woman', 'man', 'other')),
    partner_age              INTEGER,
    partner_race             VARCHAR,
    partner_education        VARCHAR,
    partner_party_id         VARCHAR,
    year_met                 INTEGER,
    year_together            INTEGER,
    year_married             INTEGER,
    years_together           DOUBLE,
    who_earned_more          VARCHAR,
    met_online               BOOLEAN,
    met_online_how           VARCHAR,
    met_through_friends      BOOLEAN,
    met_through_family       BOOLEAN,
    met_through_work         BOOLEAN,
    met_at_bar_or_restaurant BOOLEAN,
    met_in_school            BOOLEAN,
    met_in_college           BOOLEAN,
    met_through_church       BOOLEAN,
    relationship_quality     VARCHAR,
    sex_frequency            VARCHAR,
    dated_others_past_year   BOOLEAN,
    used_app_past_year       BOOLEAN,
    app_most_used            VARCHAR,
    surveyed_2020            BOOLEAN NOT NULL,
    status_2020              VARCHAR,
    relationship_end_2020    VARCHAR,
    surveyed_2022            BOOLEAN NOT NULL,
    status_2022              VARCHAR,
    relationship_end_2022    VARCHAR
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
    con.execute(CLAIM_ABOUT_DDL)
    con.execute(POSTS_DDL)
    con.execute(VIDEOS_DDL)
    con.execute(POST_EMBEDDINGS_DDL)
    con.execute(SPEED_DATES_DDL)
    con.execute(COUPLES_DDL)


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
