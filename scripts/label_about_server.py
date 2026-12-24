#!/usr/bin/env python3
"""Serve a page for hand-labeling who each claim in the extraction eval is about.

Open http://127.0.0.1:8002 after starting it. The page lists the claims, each marked in its
post, with the tag Claude Opus 5.6 drafted at xhigh effort. Every answer is saved at once to
evals/extraction/about_labels.jsonl, which holds no post text. Post text stays on this
machine: the server listens on 127.0.0.1 only and reads it from the local DB.

Usage:
    uv run python scripts/label_about_server.py
"""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import ClassVar

from relationship_explorer.about import (
    ABOUT_LABELS_PATH,
    GUIDE,
    PROMPT,
    labeled_claims,
    read_tags,
    save_about_label,
)
from relationship_explorer.build import ABOUT_DIR
from relationship_explorer.extraction_eval import EVAL_DIR
from relationship_explorer.queries import open_db
from relationship_explorer.storage import read_jsonl

PORT = 8002
DRAFTS = ABOUT_DIR / "claude-opus-5-6-xhigh" / PROMPT.version / "labels"


def load_claims() -> list[dict]:
    drafts = read_tags(DRAFTS)
    with open_db() as con:
        return [{"key": c.key, "topic": c.topic, "quote": c.quote, "post": c.post, "video": c.video,
                 "draft": drafts.get(c.key)} for c in labeled_claims(con)]


def read_labels() -> dict[str, str]:
    return {r["claim_key"]: r["about"] for r in read_jsonl(ABOUT_LABELS_PATH)} if ABOUT_LABELS_PATH.exists() else {}


class Handler(BaseHTTPRequestHandler):
    claims: ClassVar[list[dict]] = []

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
            self.send(200, (EVAL_DIR / "about.html").read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/guide":
            self.send(200, GUIDE.encode(), "text/plain; charset=utf-8")
        elif self.path == "/api/claims":
            self.send_json(200, {"claims": self.claims, "labels": read_labels()})
        else:
            self.send(404, b"not found", "text/plain")

    def do_POST(self) -> None:
        if self.path != "/api/labels":
            return self.send(404, b"not found", "text/plain")
        try:
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if body["key"] not in {c["key"] for c in self.claims}:
                raise ValueError("unknown claim")
            save_about_label(body["key"], body["about"])
        except (ValueError, KeyError, TypeError) as err:
            return self.send_json(400, {"error": str(err)[:300]})
        self.send_json(200, {"key": body["key"], "about": body["about"]})

    def log_message(self, format, *args) -> None:  # keep the terminal quiet
        pass


def main() -> None:
    Handler.claims = load_claims()
    print(f"{len(Handler.claims)} claims, {len(read_labels())} labeled. "
          f"Open http://127.0.0.1:{PORT} (Ctrl-C to stop)", flush=True)
    HTTPServer(("127.0.0.1", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
