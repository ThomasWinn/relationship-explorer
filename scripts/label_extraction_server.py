#!/usr/bin/env python3
"""Serve the extraction labeling page on this machine, and save each label as you go.

Open http://127.0.0.1:8001 after starting it. The page shows the 150 sampled posts
(tuning posts first). Every post opens with Claude Opus 5.5's draft labels, made at
max effort, to correct. Every save rewrites evals/extraction/labels.jsonl, which holds
offsets and no post text. Post text stays on this machine: the server listens on
127.0.0.1 only and reads it from the local DB.

--set reddit shows the 50 Reddit posts set aside to label instead, on port 8003, and
saves to evals/extraction/reddit_labels.jsonl.

Usage:
    uv run python scripts/label_extraction_server.py
    uv run python scripts/label_extraction_server.py --set reddit
"""

from __future__ import annotations

import argparse
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import ClassVar

import duckdb

from relationship_explorer.build import DB_PATH, EXTRACTIONS_DIR
from relationship_explorer.extraction import find_span
from relationship_explorer.extraction_eval import (
    DRAFT_MODEL,
    EVAL_DIR,
    LABELS_PATH,
    REDDIT_LABELS_PATH,
    REDDIT_SAMPLE_PATH,
    SAMPLE_PATH,
    check_label,
    post_key,
    save_label,
)
from relationship_explorer.schema import Gender, Stance, Topic
from relationship_explorer.storage import read_jsonl

PORT, REDDIT_PORT = 8001, 8003  # 8002 is label_about_server.py


def load_posts(reddit: bool = False) -> list[dict]:
    sample = ([r for r in read_jsonl(REDDIT_SAMPLE_PATH) if r["split"] == "reddit-labels"] if reddit
              else list(read_jsonl(SAMPLE_PATH)))
    keys = {r["key"] for r in sample}
    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        rows = con.execute("""
            SELECT p.post_id, p.text, v.title FROM posts p
            LEFT JOIN videos v ON p.platform = 'youtube' AND v.video_id = p.thread_id
            WHERE (p.platform = 'reddit') = ?""", [reddit]).fetchall()
    found = {post_key(pid): (text, title) for pid, text, title in rows if post_key(pid) in keys}
    drafts = {}  # the newest draft of each post wins
    paths = sorted(EXTRACTIONS_DIR.glob(f"{DRAFT_MODEL}/*/*/batch-*.jsonl"), key=os.path.getmtime)
    for path in paths:
        for r in read_jsonl(path):
            drafts[post_key(r["post_id"])] = r["preferences"]
    posts = []
    for r in sample:
        text, title = found[r["key"]]
        draft = []
        for p in drafts.get(r["key"], []):
            if span := find_span(text, p["quote"]):
                draft.append({k: v for k, v in p.items() if k != "quote"} | {"start": span[0], "end": span[1]})
        posts.append({"key": r["key"], "split": r["split"], "platform": r["platform"], "video": title,
                      "text": text, "draft": draft, "drafted": r["key"] in drafts})
    return posts


class Handler(BaseHTTPRequestHandler):
    posts: ClassVar[list[dict]] = []
    labels_path: ClassVar[Path] = LABELS_PATH

    def send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, status: int, data) -> None:
        self.send(status, json.dumps(data, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def do_GET(self) -> None:
        if self.path == "/":
            self.send(200, (EVAL_DIR / "label.html").read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/guide":
            self.send(200, (EVAL_DIR / "README.md").read_bytes(), "text/plain; charset=utf-8")
        elif self.path == "/api/posts":
            labels = {r["key"]: r for r in read_jsonl(self.labels_path)} if self.labels_path.exists() else {}
            self.send_json(200, {"posts": self.posts, "labels": labels, "topics": [t.value for t in Topic],
                                 "stances": [s.value for s in Stance], "genders": [g.value for g in Gender]})
        else:
            self.send(404, b"not found", "text/plain")

    def do_POST(self) -> None:
        if self.path != "/api/labels":
            return self.send(404, b"not found", "text/plain")
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        index = {p["key"]: i for i, p in enumerate(self.posts)}
        if body.get("key") not in index:
            return self.send_json(400, {"error": "unknown post"})
        post = self.posts[index[body["key"]]]
        try:
            row = check_label(post["key"], post["split"], body.get("preferences", []), post["text"])
        except (ValueError, KeyError, TypeError) as err:
            return self.send_json(400, {"error": str(err)[:300]})
        save_label(row, self.labels_path, index)
        self.send_json(200, row)

    def log_message(self, format, *args) -> None:  # keep the terminal quiet; requests carry post keys only
        pass


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--set", choices=["eval", "reddit"], default="eval")
    reddit = parser.parse_args().set == "reddit"
    port = REDDIT_PORT if reddit else PORT
    Handler.posts = load_posts(reddit)
    Handler.labels_path = path = REDDIT_LABELS_PATH if reddit else LABELS_PATH
    labeled = len(list(read_jsonl(path))) if path.exists() else 0
    print(f"{len(Handler.posts)} posts, {labeled} labeled. Open http://127.0.0.1:{port} (Ctrl-C to stop)", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
