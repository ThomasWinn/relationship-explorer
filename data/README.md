# Data

Raw and processed data are not in git. `data/raw/` and `data/processed/` are
gitignored; run the scripts below to build them on your machine.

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
| `id` | Reddit id |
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
