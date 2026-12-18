#!/usr/bin/env python3
"""Embed every YouTube comment and Bluesky post with bge-small-en-v1.5.

Writes data/processed/embeddings/bge-small-en-v1.5.parquet (post_id, embedding);
build_db.py loads it into post_embeddings. The model (67 MB) downloads from
Hugging Face into data/models/ on the first run. Then, as a spot check, prints the
posts nearest to a few test questions. That output stays on this machine.

Usage:
    uv run python scripts/embed_posts.py
"""

from __future__ import annotations

import time

import duckdb
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from relationship_explorer.build import DB_PATH, EMBEDDINGS_DIR
from relationship_explorer.embeddings import MODEL_ID, load_model

CHECKS = [
    "he has to be over six feet",
    "I won't date a single mom",
    "women only care about how much money a man makes",
    "my boyfriend still lives with his parents",
]


def main() -> None:
    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        rows = con.execute(
            "SELECT post_id, text FROM posts WHERE platform IN ('youtube', 'bluesky') ORDER BY post_id"
        ).fetchall()
    post_ids, texts = [r[0] for r in rows], [r[1] for r in rows]

    model = load_model()
    start = time.perf_counter()
    vectors = np.array(list(model.passage_embed(texts, batch_size=256)), dtype=np.float32)
    print(f"{len(texts):,} posts embedded in {time.perf_counter() - start:.0f}s, {vectors.shape[1]} numbers each")

    path = EMBEDDINGS_DIR / f"{MODEL_ID}.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.table({"post_id": post_ids, "embedding": list(vectors)}), path)
    print(f"{path} ({path.stat().st_size / 1e6:.1f} MB). Run scripts/build_db.py to load it.")

    for question, q in zip(CHECKS, model.query_embed(CHECKS)):
        scores = vectors @ q  # the vectors are normalized, so this is cosine similarity
        print(f"\n{question!r}")
        for i in np.argsort(-scores)[:5]:
            print(f"  {scores[i]:.2f}  {' '.join(texts[i].split())[:110]}")


if __name__ == "__main__":
    main()
