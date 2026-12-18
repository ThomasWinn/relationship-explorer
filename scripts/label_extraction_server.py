#!/usr/bin/env python3
"""Serve the extraction labeling page on this machine, and save each label as you go.

Open http://127.0.0.1:8001 after starting it. The page shows the 150 sampled posts
(tuning posts first). Tuning posts open with a model's draft labels to correct; test
posts open empty. Every save rewrites evals/extraction/labels.jsonl, which holds
offsets and no post text. Post text stays on this machine: the server listens on
127.0.0.1 only and reads it from the local DB.

Usage:
    uv run python scripts/label_extraction_server.py
"""

from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import ClassVar

import duckdb

from relationship_explorer.build import DB_PATH, EXTRACTIONS_DIR
from relationship_explorer.extraction import find_span
from relationship_explorer.extraction_eval import (
    EVAL_DIR,
    LABELS_PATH,
    SAMPLE_PATH,
    check_label,
    post_key,
    save_label,
)
from relationship_explorer.schema import Gender, Stance, Topic
from relationship_explorer.storage import read_jsonl

PORT = 8001
DRAFT_MODEL = "claude-sonnet-5-5"


def load_posts() -> list[dict]:
    sample = list(read_jsonl(SAMPLE_PATH))
    keys = {r["key"] for r in sample}
    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        rows = con.execute("""
            SELECT p.post_id, p.text, v.title FROM posts p
            LEFT JOIN videos v ON p.platform = 'youtube' AND v.video_id = p.thread_id
            WHERE p.platform IN ('youtube', 'bluesky')""").fetchall()
    found = {post_key(pid): (text, title) for pid, text, title in rows if post_key(pid) in keys}
    drafts = {}  # the newest draft of each post wins
    paths = sorted(EXTRACTIONS_DIR.glob(f"{DRAFT_MODEL}/*/tune/batch-*.jsonl"), key=os.path.getmtime)
    for path in paths:
        for r in read_jsonl(path):
            drafts[post_key(r["post_id"])] = r["preferences"]
    posts = []
    for r in sample:
        text, title = found[r["key"]]
        draft = []
        for p in drafts.get(r["key"], []) if r["split"] == "tune" else []:
            if span := find_span(text, p["quote"]):
                draft.append({k: v for k, v in p.items() if k != "quote"} | {"start": span[0], "end": span[1]})
        posts.append({"key": r["key"], "split": r["split"], "platform": r["platform"], "video": title,
                      "text": text, "draft": draft})
    return posts


class Handler(BaseHTTPRequestHandler):
    posts: ClassVar[list[dict]] = []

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
            labels = {r["key"]: r for r in read_jsonl(LABELS_PATH)} if LABELS_PATH.exists() else {}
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
        save_label(row, LABELS_PATH, index)
        self.send_json(200, row)

    def log_message(self, format, *args) -> None:  # keep the terminal quiet; requests carry post keys only
        pass


def main() -> None:
    Handler.posts = load_posts()
    labeled = len(list(read_jsonl(LABELS_PATH))) if LABELS_PATH.exists() else 0
    print(f"{len(Handler.posts)} posts, {labeled} labeled. Open http://127.0.0.1:{PORT} (Ctrl-C to stop)")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
