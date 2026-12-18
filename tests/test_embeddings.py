import duckdb

from relationship_explorer.db import EMBEDDING_DIM, create_tables
from relationship_explorer.embeddings import MODEL_ID, nearest


def one_hot(i):
    return [1.0 if d == i else 0.0 for d in range(EMBEDDING_DIM)]


def test_nearest_ranks_posts_by_closeness_in_meaning():
    con = duckdb.connect(":memory:")
    create_tables(con)
    rows = [("youtube:tall", one_hot(0)), ("youtube:mostly-tall", [0.8, 0.6] + [0.0] * (EMBEDDING_DIM - 2)),
            ("youtube:other", one_hot(5))]
    con.executemany(f"INSERT INTO post_embeddings VALUES (?, ?, ?::FLOAT[{EMBEDDING_DIM}])",
                    [(pid, MODEL_ID, vec) for pid, vec in rows])
    hits = nearest(con, one_hot(0), k=2)
    assert [pid for pid, _ in hits] == ["youtube:tall", "youtube:mostly-tall"]
    assert round(hits[0][1], 3) == 1.0 and round(hits[1][1], 3) == 0.8
