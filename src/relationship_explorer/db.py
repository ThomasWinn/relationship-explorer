"""DuckDB table for preferences, matching schema.Preference."""

from enum import StrEnum

import duckdb

from relationship_explorer.schema import Preference, Stance, Strength, Topic


def _one_of(column: str, enum: type[StrEnum]) -> str:
    values = ", ".join(f"'{member.value}'" for member in enum)
    return f"CHECK ({column} IN ({values}))"


PREFERENCES_DDL = f"""
CREATE TABLE IF NOT EXISTS preferences (
    topic          VARCHAR NOT NULL {_one_of("topic", Topic)},
    stance         VARCHAR NOT NULL {_one_of("stance", Stance)},
    strength       VARCHAR {_one_of("strength", Strength)},
    speaker_gender VARCHAR,
    speaker_age    INTEGER,
    quote          VARCHAR NOT NULL,
    source_url     VARCHAR NOT NULL
)
"""

COLUMNS = list(Preference.model_fields)


def create_tables(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(PREFERENCES_DDL)


def insert_preference(con: duckdb.DuckDBPyConnection, pref: Preference) -> None:
    row = pref.model_dump(mode="json")
    placeholders = ", ".join("?" for _ in COLUMNS)
    con.execute(
        f"INSERT INTO preferences ({', '.join(COLUMNS)}) VALUES ({placeholders})",
        [row[c] for c in COLUMNS],
    )
