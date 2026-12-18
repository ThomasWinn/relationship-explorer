#!/usr/bin/env python3
"""Send the kept videos to Gemini for transcripts split by speaker role.

Writes data/private/transcripts/<model>/<video_id>.json (gitignored, and never
shipped with the app). A video already transcribed by that model is skipped.
The free tier allows about 8 hours of YouTube video a day, so a run stops
before --max-hours of video; run it again the next day to continue.

Each video gets one Langfuse generation with the model, token counts and
segment count only. Transcript text never goes to Langfuse.

Usage:
    uv run python scripts/transcribe_videos.py --limit 1          # try one video first
    uv run python scripts/transcribe_videos.py                    # up to 7.5 hours of video
    uv run python scripts/transcribe_videos.py --model gemini-4-argon --labeled
"""

from __future__ import annotations

import argparse
import json
import sys
import time

import httpx
from dotenv import load_dotenv
from google import genai
from google.genai import errors, types
from langfuse import get_client

from relationship_explorer.clip_vs_creator import LABELS_PATH, load_labels
from relationship_explorer.storage import PRIVATE_DIR, kept_videos, now_utc
from relationship_explorer.transcripts import (
    THINKING_LEVEL,
    VIDEO_FPS,
    TranscriptError,
    to_segments,
    transcribe,
)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--model", default="gemini-4-hydrogen")
    p.add_argument("--max-hours", type=float, default=7.5, help="stop before this much video in one run")
    p.add_argument("--limit", type=int, help="transcribe at most this many videos")
    p.add_argument("--labeled", action="store_true", help=f"only videos with hand labels in {LABELS_PATH.name}")
    p.add_argument("--video", action="append", help="only this video id (repeatable)")
    p.add_argument("--first-minutes", type=float,
                   help="only the start of each video, e.g. 10 to compare models on the hand-labeled part")
    args = p.parse_args()

    picks = kept_videos()
    if args.labeled:
        labeled = set(load_labels())
        picks = [row for row in picks if row["video_id"] in labeled]
    if args.video:
        picks = [row for row in picks if row["video_id"] in args.video]
    out_dir = PRIVATE_DIR / "transcripts" / args.model
    todo = [row for row in picks if not (out_dir / f"{row['video_id']}.json").exists()]
    if not todo:
        sys.exit(f"Nothing to do: {len(picks)} videos picked, all already transcribed by {args.model}.")

    load_dotenv()
    # Retry server errors such as 503 "high demand"; 429 is handled below.
    retry = types.HttpRetryOptions(attempts=5, initial_delay=10, http_status_codes=[500, 502, 503, 504])
    # A request with no answer in 15 minutes is given up on (Gemini hangs when overloaded).
    client = genai.Client(http_options=types.HttpOptions(timeout=900_000, retry_options=retry))
    langfuse = get_client()

    budget_s, used_s, done, failed = args.max_hours * 3600, 0.0, 0, []
    for row in todo[: args.limit] if args.limit else todo:
        duration_s = round(float(row["minutes"]) * 60)
        end_s = None
        if args.first_minutes and args.first_minutes * 60 < duration_s:
            end_s = duration_s = round(args.first_minutes * 60)
        if used_s + duration_s > budget_s:
            print(f"Stopping: next video would pass {args.max_hours} hours. Run again tomorrow.")
            break
        video_id = row["video_id"]
        print(f"{video_id}  transcribing ({duration_s / 60:.1f} min) {row['title'][:45]}...", flush=True)
        with langfuse.start_as_current_observation(
            name="transcribe-video", as_type="generation", model=args.model,
            input={"url": row["url"]},
            metadata={"video_id": video_id, "channel": row["channel"], "kind": row["kind"], "duration_s": duration_s},
        ) as generation:
            start = time.perf_counter()
            try:
                raw, usage, finish = transcribe(client, args.model, row["url"], row["channel"], row["title"], end_s)
                segments = to_segments(raw, duration_s)
            except errors.ClientError as err:
                generation.update(level="ERROR", status_message=str(err)[:500])
                if err.code == 402:
                    print("Stopping: the Gemini key's project is on prepaid billing and its credits are used up. "
                          "Top up in AI Studio, or use a key from a project without billing (free tier).")
                    break
                if err.code == 429:
                    print(f"Rate limit or daily quota hit at {video_id}: {err}")
                    break
                raise
            except errors.ServerError as err:
                generation.update(level="ERROR", status_message=str(err)[:500])
                print(f"Stopping: Gemini still failing after 5 tries at {video_id}: {err}")
                break
            except httpx.TimeoutException:
                generation.update(level="ERROR", status_message="no answer in 15 minutes")
                print(f"Stopping: Gemini gave no answer in 15 minutes at {video_id}. It's likely overloaded; "
                      "try again later.")
                break
            except TranscriptError as err:
                generation.update(level="ERROR", status_message=str(err)[:500])
                failed.append(video_id)
                print(f"{video_id}  FAILED: {err}")
                continue
            seconds = time.perf_counter() - start
            generation.update(
                output={"segments": len(segments), "finish_reason": finish},
                usage_details={"input": usage["input"], "output": usage["output"]},
            )

        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / f"{video_id}.json").write_text(json.dumps({
            "video_id": video_id, "model": args.model, "url": row["url"], "duration_s": duration_s,
            "transcribed_at": now_utc(), "finish_reason": finish, "usage": usage,
            "settings": {"media_resolution": "low", "fps": VIDEO_FPS, "thinking_level": THINKING_LEVEL, "end_s": end_s},
            "segments": [s.model_dump(mode="json") for s in segments],
        }, ensure_ascii=False, indent=1))
        used_s += duration_s
        done += 1
        creator = sum(s.end_s - s.start_s for s in segments if s.role == "creator")
        print(f"{video_id}  {len(segments):4} segments  {creator / max(duration_s, 1):4.0%} creator  "
              f"{usage['input']:>7,} in {usage['output']:>6,} out  {seconds:5.0f}s  {row['title'][:45]}")

    langfuse.flush()
    print(f"\n{done} transcribed ({used_s / 3600:.1f} hours of video), {len(failed)} failed"
          f"{': ' + ', '.join(failed) if failed else ''}. {len(todo) - done - len(failed)} left for {args.model}.")


if __name__ == "__main__":
    main()
