"""The database the public page reads: every table the page's functions need, without the post text."""

from pathlib import Path

import duckdb

from relationship_explorer.agent import Reply
from relationship_explorer.build import PROCESSED_DIR
from relationship_explorer.db import create_tables

LIVE_DB_PATH = PROCESSED_DIR / "live.duckdb"


def build_live(source: Path, target: Path, saved: dict[str, Reply]) -> None:
    """Copy `source` to `target` without post text, and with links only for posts that state something.

    `saved` holds an answer for each question the page can show without calling a model.
    """
    target.unlink(missing_ok=True)
    with duckdb.connect(str(target)) as con:
        create_tables(con)  # videos and post_embeddings stay empty: no function reads them
        con.execute(f"ATTACH '{source}' AS full_db (READ_ONLY)")
        for table in ("preferences", "claim_about", "speed_dates", "couples"):
            con.execute(f"INSERT INTO {table} BY NAME FROM full_db.{table}")
        con.execute("""
            INSERT INTO posts BY NAME SELECT * REPLACE (
                '' AS text, NULL AS thread_id,
                CASE WHEN post_id IN (SELECT post_id FROM full_db.preferences) THEN url END AS url)
            FROM full_db.posts""")
        con.execute("CREATE TABLE saved_answers (question VARCHAR PRIMARY KEY, reply VARCHAR NOT NULL)")
        for question, reply in saved.items():
            con.execute("INSERT INTO saved_answers VALUES (?, ?)", [question, reply.model_dump_json()])


def saved_answers(con: duckdb.DuckDBPyConnection) -> dict[str, Reply]:
    """The saved answers by question. The full database has none."""
    if ("saved_answers",) not in con.execute("SHOW TABLES").fetchall():
        return {}
    rows = con.execute("SELECT question, reply FROM main.saved_answers").fetchall()
    return {question: Reply.model_validate_json(reply) for question, reply in rows}
