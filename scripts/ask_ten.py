#!/usr/bin/env python3
"""Ask the agent the ten sample questions, and print each answer with its results, quotes, cost and time.

The model comes from --model, or EXPLORER_MODEL, or Qwen in LM Studio. Claude models cost money.
Answers are for reading by hand; nothing is saved.

Usage:
    uv run python scripts/ask_ten.py
    uv run python scripts/ask_ten.py --model claude-sonnet-5-6 --only 1 4
    uv run python scripts/ask_ten.py --team     # planner, analyst and checker
"""

from __future__ import annotations

import argparse
import math
import os
import time
from concurrent.futures import ThreadPoolExecutor

from dotenv import load_dotenv

from relationship_explorer.agent import ChatModel, ask, quote
from relationship_explorer.queries import open_db
from relationship_explorer.team import Team, ask_team

QUESTIONS = [
    "How often do people call height a dealbreaker?",
    "What do people most often call a dealbreaker?",
    "Do women and men name different dealbreakers?",
    "What do people say about who should pay on dates?",
    "What do people claim women want, and what do they claim men want?",
    "Have people's dealbreakers changed since 2017?",
    "What share of married people have sex once a month or less?",
    "How do couples meet?",
    "Do people choose looks more than they say they do?",
    "What do people in Japan want in a partner?",
]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--model")
    p.add_argument("--only", type=int, nargs="+", metavar="N", help="ask only these questions, by number")
    p.add_argument("--parallel", type=int, default=1, help="questions at once; above 1, the times aren't comparable")
    p.add_argument("--team", action="store_true", help="three agents instead of one")
    args = p.parse_args()

    load_dotenv()
    langfuse = None
    if os.environ.get("LANGFUSE_PUBLIC_KEY"):
        from langfuse import get_client

        langfuse = get_client()
    answerer, model = (ask_team, Team(args.model)) if args.team else (ask, ChatModel(args.model))
    con = open_db()

    def one(n: int):
        began = time.perf_counter()
        reply = answerer(QUESTIONS[n - 1], model, con.cursor(), langfuse)
        return n, reply, time.perf_counter() - began

    numbers = args.only or range(1, len(QUESTIONS) + 1)
    with ThreadPoolExecutor(args.parallel) as pool:
        done = []
        for n, reply, seconds in pool.map(one, numbers):
            done.append((reply, seconds))
            print(f"\n{n}. {QUESTIONS[n - 1]}   [{seconds:.1f}s, ${reply.cost:.4f}]")
            for problem in reply.problems:
                print(f"   PROBLEM: {problem}")
            if a := reply.answer:
                print(f"   {'' if a.can_answer else '(can not answer) '}{a.headline}\n   Caveat: {a.caveat}")
                print(f"   shows {a.result_ids}")
                for q in a.quote_ids:
                    if row := quote(reply.results, q):
                        print(f"   “{row['quote'][:160]}” {row['platform']}, {row['date']}")
            for i, r in reply.results.items():
                print(f"     {i} {r.name} {r.args} n={r.n}{' THIN' if r.thin else ''}", flush=True)
    con.close()
    if langfuse:
        langfuse.flush()
    times = sorted(s for _, s in done)
    print(f"\n{'three agents' if args.team else 'one agent'}: {sum(bool(r.answer) and not r.problems for r, _ in done)} of {len(done)} answered with no "
          f"problems, ${sum(r.cost for r, _ in done) / len(done):.4f} an answer, "
          f"median {times[len(times) // 2]:.1f}s, p95 {times[math.ceil(0.95 * len(times)) - 1]:.1f}s")


if __name__ == "__main__":
    main()
