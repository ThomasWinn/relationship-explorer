# Data

Raw and processed data are not in git. `data/raw/`, `data/processed/`,
`data/private/` and `data/models/` are gitignored; run the scripts below to build
them on your machine. The lists that drive collection are committed: `subreddits.txt`,
`arctic_subreddits.txt`, `youtube_channels.txt`, `youtube_queries.txt`,
`keywords.txt` and the picked videos in `videos.csv`.

## In order

```bash
uv run python scripts/fetch_webis_tldr.py      # Reddit 2006-2016: download and filter (once)
uv run python scripts/fetch_arctic_shift.py    # Reddit 2017 on, from Arctic Shift (about 2 hours)
uv run python scripts/shortlist_videos.py      # YouTube: candidates -> videos.csv; mark keep=x
uv run python scripts/fetch_youtube.py         # YouTube: titles, descriptions, comments
uv run python scripts/fetch_bluesky.py         # Bluesky: posts per keyword
uv run python scripts/transcribe_videos.py     # Gemini transcripts (stops after --max-hours, default 7.5)
uv run python scripts/build_db.py              # build posts and videos (later steps need them)
uv run python scripts/extract_preferences.py --model claude-haiku-5-5 --set all   # preferences
uv run python scripts/embed_posts.py           # embeddings for YouTube and Bluesky posts
uv run python scripts/build_db.py              # rebuild, now with preferences and embeddings
```

`build_db.py` writes `data/processed/explorer.duckdb` (`posts`, `videos`,
`preferences` and `post_embeddings`) and `data/private/transcripts.duckdb`. Every
table is rebuilt from saved files, so it can be rerun at any time.

## Webis-TLDR-17 (Reddit posts)

About 3.85 million Reddit posts and comments from 2006 to 2016, each ending in
a "TL;DR" summary, with the subreddit it came from. This project keeps only the
dating and relationship subreddits listed in [`subreddits.txt`](subreddits.txt).

- Source: Zenodo record [1043504](https://zenodo.org/records/1043504)
- Size: one 3.1 GB zip (about 12 GB of JSON once unpacked; the script reads it
  as a stream and never unpacks it to disk)
- License: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

### Build it

```bash
uv sync
uv run python scripts/fetch_webis_tldr.py
```

This downloads the zip to `data/raw/`, checks its md5, and writes:

| File | What it holds |
| --- | --- |
| `data/processed/webis_dating.parquet` | the kept posts |
| `data/processed/subreddit_counts.csv` | posts kept per subreddit |
| `data/processed/webis_dating_sample.jsonl` | 1,000 random kept posts, for a quick look |

Other options:

```bash
uv run python scripts/fetch_webis_tldr.py --zip ~/Downloads/corpus-webis-tldr-17.zip  # use a zip you already have
uv run python scripts/fetch_webis_tldr.py --list-subreddits   # count every subreddit, to tune subreddits.txt
uv run python scripts/fetch_webis_tldr.py --limit 200000      # read only the first lines, for a quick test
```

### Fields kept

| Field | Notes |
| --- | --- |
| `id` | Reddit id: `t3_` plus the post id for submissions, a bare comment id otherwise |
| `subreddit`, `subreddit_id` | where it was posted |
| `is_submission` | true when the post has a title; comments have none |
| `title` | post title, empty for comments |
| `content` | the post text before the TL;DR |
| `summary` | the author's own TL;DR |
| `content_len`, `summary_len` | word counts from the corpus |

The `author` field is dropped on purpose: usernames aren't needed for this
project. `body` and `normalizedBody` are dropped because `content` plus
`summary` hold the same text.

### Attribution

Webis-TLDR-17 by Shahbaz Syed, Michael Völske, Martin Potthast and Benno Stein
is licensed under CC BY 4.0. This project filters the corpus to a subset of
subreddits and drops some fields; it does not change the post text.

```bibtex
@inproceedings{volske-etal-2017-tl,
  title     = {{TL};{DR}: Mining {R}eddit to Learn Automatic Summarization},
  author    = {V{\"o}lske, Michael and Potthast, Martin and Syed, Shahbaz and Stein, Benno},
  booktitle = {Proceedings of the Workshop on New Frontiers in Summarization},
  year      = {2017},
  pages     = {59--63},
  publisher = {Association for Computational Linguistics},
  address   = {Copenhagen, Denmark},
  doi       = {10.18653/v1/W17-4508}
}

@dataset{syed_2017_webis_tldr_17,
  title     = {Webis-TLDR-17 Corpus},
  author    = {Syed, Shahbaz and V{\"o}lske, Michael and Potthast, Martin and Stein, Benno},
  year      = {2017},
  publisher = {Zenodo},
  doi       = {10.5281/zenodo.1043504}
}
```

## Reddit from 2017 on (Arctic Shift)

- **What:** posts from the subreddits in `arctic_subreddits.txt`, from January
  2017 to last month, taken from the [Arctic Shift](https://github.com/ArthurHeitmann/arctic_shift)
  archive of public Reddit posts. For each subreddit and month, the first 100
  posts after the 1st and after the 15th, so every month counts about the same.
- **Dropped before saving:** removed and deleted posts (their text is gone),
  NSFW posts and moderator posts.
- **What's kept:** id, subreddit, title, text, date, NSFW flag, score and
  comment count. Author fields are never requested. In `posts`, title and text
  are one text, and the link is `reddit.com/r/<subreddit>/comments/<id>/`.
- **Duplicates:** the same text under two ids, in either Reddit source, is
  kept once by `build_db.py`.
- **Caveat:** the archive keeps posts their authors deleted later.
- **Cost:** free. About 1,900 requests at one a second, written one file per
  subreddit and month to `data/raw/reddit/`; a rerun skips months already saved.

## YouTube (comments and video details)

- **Which videos:** `scripts/shortlist_videos.py` lists the latest uploads of
  the reaction channels in `youtube_channels.txt` and the top results for each
  query in `youtube_queries.txt`, 2 to 30 minutes long. You mark `keep` in
  `videos.csv`.
- **What's kept:** title, description, channel, length and publish date per
  video; up to 300 top-level comments per video, most relevant first. Commenter
  names, avatars and channels are removed before anything is saved.
- **Cost:** the YouTube Data API's free 10,000 units a day. The shortlist uses
  about 800, and comments 1 unit per 100.

## Bluesky (posts)

- **What:** English posts matching each keyword in `keywords.txt`, searched
  once per half-year from July 2023 to now (50 top posts each), because a
  single search returns almost only the last few weeks. Bluesky opened in 2023,
  so this covers 2023 onward; Webis covers 2006 to 2016.
- **Dropped before saving:** posts Bluesky's moderation labels adult or
  graphic, and posts by authors who asked Bluesky to hide their posts from
  logged-out viewers (about 28% of results).
- **What's kept:** the post and its link. Only the author's DID is kept, because
  it's part of the link; no handle, display name or avatar.
- **Cost:** free; signs in with an app password (`BLUESKY_HANDLE`,
  `BLUESKY_APP_PASSWORD`).
- **Known weakness: few posts state a preference.** In Opus 5.5's drafts of the
  eval posts (Dec 2026), about 4 Bluesky posts in 51 stated one, against 31 in 74
  YouTube comments. The search words ("my husband", "marriage", "cheating", "red
  flags") find posts that mention relationships, not ones that say what someone
  wants in a partner; YouTube comments sit under dating videos. A later fetch
  could search phrases that signal a preference ("dealbreaker for me", "I only
  date", "my type is", "I won't date"). That would change the 57 Bluesky posts in
  the extraction eval set, which would then be drafted and labeled again.

## Transcripts (private)

`scripts/transcribe_videos.py` sends each kept video's public link to
`gemini-4-hydrogen`, which watches it (one frame every 5 seconds plus all the
sound) and returns segments with
`MM:SS` times, a role (`creator` for the channel's host, `clip` for anyone
else) and the words spoken. They stay in `data/private/`, never in the repo or
the deployed app. The hand labels that score them are in
[`evals/clip_vs_creator/`](../evals/clip_vs_creator/README.md).

Hydrogen isn't on Gemini's free tier for video in practice: free-tier video
requests went unanswered. On prepaid credit, the 50 picked videos (11.8 hours)
cost about $7. Gemini refuses some videos with `RECITATION` when a
word-for-word transcript would match text that already exists (big podcasts
publish theirs); those are reported as failed and skipped.

## Embeddings

`scripts/embed_posts.py` embeds every YouTube comment and Bluesky post with
`BAAI/bge-small-en-v1.5` through fastembed: 384 numbers per post that place it by
meaning. The model (67 MB, MIT license) downloads from Hugging Face into
`data/models/` on the first run. The 11,441 posts take about 30 seconds on an M4
Max and make an 18.5 MB file, `data/processed/embeddings/bge-small-en-v1.5.parquet`,
which `build_db.py` loads into `post_embeddings`.
