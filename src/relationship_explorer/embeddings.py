"""Embeddings: each text as 384 numbers that place it by meaning, so similar posts sit close together.

Posts and questions must go through the same model, so the deployed app loads this
one too: BAAI/bge-small-en-v1.5, run on the CPU through ONNX (no PyTorch). It's
small enough to embed a visitor's question in milliseconds on a free server.
"""

import duckdb

from relationship_explorer.db import EMBEDDING_DIM
from relationship_explorer.storage import DATA_DIR

MODEL = "BAAI/bge-small-en-v1.5"
MODEL_ID = "bge-small-en-v1.5"  # its name in post_embeddings and in the embeddings file name
MODEL_DIR = DATA_DIR / "models"  # downloaded once from Hugging Face, gitignored


def load_model():
    from fastembed import TextEmbedding

    return TextEmbedding(MODEL, cache_dir=str(MODEL_DIR))


def nearest(con: duckdb.DuckDBPyConnection, vector, k: int = 10, model: str = MODEL_ID) -> list[tuple[str, float]]:
    """The k posts closest in meaning to a vector, with their cosine similarity (1 is identical)."""
    return con.execute(
        f"""SELECT post_id, array_cosine_similarity(embedding, ?::FLOAT[{EMBEDDING_DIM}]) AS score
            FROM post_embeddings WHERE model = ? ORDER BY score DESC LIMIT ?""",
        [[float(x) for x in vector], model, k],
    ).fetchall()
