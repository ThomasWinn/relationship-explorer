# Data

Raw and processed data are not in git, except the HCMST survey (see its section).
`data/raw/`, `data/processed/`, `data/private/` and `data/models/` are gitignored; run the scripts below to build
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
# speed dating: download once, with the commands in its section below (HCMST is in the repo)
uv run python scripts/build_db.py              # build posts and videos (later steps need them)
uv run python scripts/extract_preferences.py --model claude-sonnet-5-6 --set all   # preferences (about $11; see DESIGN.md)
uv run python scripts/embed_posts.py           # embeddings for YouTube and Bluesky posts
uv run python scripts/build_db.py              # rebuild, now with preferences and embeddings
```

`build_db.py` writes `data/processed/explorer.duckdb` (`posts`, `videos`,
`preferences`, `post_embeddings`, `speed_dates` and `couples`) and
`data/private/transcripts.duckdb`. Every table is rebuilt from saved files, so it
can be rerun at any time.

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

## Speed dating (Fisman and Iyengar, Columbia)

What people chose, date by date. Ray Fisman and Sheena Iyengar of Columbia
Business School ran 21 speed dating events for Columbia students from 2002 to
2004. At each event, people met the other gender's participants for four
minutes each, said yes or no to seeing each again, and rated them. Surveys before the event, the day
after and 3 to 4 weeks later asked what they look for, what they think others
look for, and whether matches led to dates.

- **Source:** the authors' own release, a "sanitized version" they made
  "available to all" through Andrew Gelman's Columbia page
  (`http://www.stat.columbia.edu/~gelman/arm/examples/speed.dating/`, per his
  [2008 post](https://statmodeling.stat.columbia.edu/2008/01/21/the_speeddating_1/)).
  That page is gone (the archive shows it redirecting from August 2025), so the
  files come from the Internet Archive's copies of it. The archive recorded the same SHA-1 for the CSV
  in every capture from 2009 to 2023, and the downloads match it.
- **Not used:** OpenML 40536 and the Kaggle copies. OpenML's version is reworked
  (123 columns, binned copies added, person ids dropped), and copies can't be
  checked against Columbia's file.

```bash
mkdir -p data/raw/speed_dating && cd data/raw/speed_dating
curl -fLo "Speed Dating Data.csv" "https://web.archive.org/web/20230629235408id_/http://www.stat.columbia.edu/~gelman/arm/examples/speed.dating/Speed%20Dating%20Data.csv"
curl -fLo "Speed Dating Data Key.doc" "https://web.archive.org/web/20200131162438id_/http://www.stat.columbia.edu:80/~gelman/arm/examples/speed.dating/Speed%20Dating%20Data%20Key.doc"
shasum -a 256 *
# fda9a924b18880fabe6c7a71961cff20aa3c7cc2a5aa8d6e823c2fc41893814c  Speed Dating Data.csv (5,192,296 bytes)
# bd8a332159f4eee9e32ab3ab841801863b98e9b75196a40fa64d288d4bfc056e  Speed Dating Data Key.doc (161,792 bytes)
```

### Terms

No license. The authors made the data "available to all", which covers using it
and publishing results, citing their paper. Nothing grants permission to
republish the files, so **the raw files aren't in the public repo**; aggregate
counts and charts are fine.

```bibtex
@article{fisman2006gender,
  title   = {Gender Differences in Mate Selection: Evidence from a Speed Dating Experiment},
  author  = {Fisman, Raymond and Iyengar, Sheena S. and Kamenica, Emir and Simonson, Itamar},
  journal = {The Quarterly Journal of Economics},
  volume  = {121},
  number  = {2},
  pages   = {673--697},
  year    = {2006},
  doi     = {10.1162/qjec.2006.121.2.673}
}
```

### The `speed_dates` table

8,378 rows, one per person per date, and 58 of the CSV's 195 columns. Each date
appears twice, once from each side: `iid` is the person, `pid` the partner's
`iid`. Names follow `Speed Dating Data Key.doc`, which also lists the codes.

| Columns | What they hold |
| --- | --- |
| `iid`, `pid`, `wave`, `gender`, `round` | who met whom, at which event, and how many people this person met that night |
| `dec`, `dec_o`, `match` | this person said yes, the partner said yes, both did |
| `attr`, `sinc`, `intel`, `fun`, `amb`, `shar`, `liking`, `prob` | this person's 1-10 ratings of the partner (attractive, sincere, intelligent, fun, ambitious, shared interests), how much they liked them, how likely a yes back seemed |
| `age`, `age_o`, `race`, `race_o`, `samerace`, `int_corr` | both people's age and race, and how alike their interests were |
| `imprace`, `imprelig`, `goal`, `date_freq`, `go_out`, `field_cd`, `career_c`, `income` | what this person said at sign-up: how much same race and religion matter, why they came, how often they date and go out, field, career, and their home zip code's median income |
| `attr1_1` to `shar1_1` | what they look for in a partner |
| `attr4_1` to `shar4_1` | what they think their own gender looks for |
| `attr2_1` to `shar2_1` | what they think the other gender looks for |
| `attr7_2` to `shar7_2` | the day after: what actually drove their decisions |
| `you_call`, `them_cal`, `date_3`, `numdat_3` | 3 to 4 weeks later: matches they called, matches who called, whether they went on a date with one, how many |

- **Checked against the key:** 551 people at 21 events. The key's table lists
  554: waves 12, 19 and 20 each have one person fewer in the data, and waves 3
  and 5 differ by one woman in opposite directions. 10 rows have no `pid`.
  `match` is always `dec` and `dec_o` together.
- **Preference scales differ:** the `*1_1`, `*4_1` and `*2_1` columns share 100
  points among the six attributes, except waves 6 to 9, which rated each 1 to 10.
  Compare shares within a wave group, not raw numbers across them.
- **Events that ran differently:** in wave 12 people could say yes to at most
  half the people they met; in waves 18 to 21 they brought a book or magazine;
  wave 5 was undergraduates.
- **`date_3` is 1 for yes, 0 for no**, not the key's 1 and 2: those coded 1 report
  dates with their matches (74 of 94 who answered how many). Only 263 people
  answered the last survey.
- **Renamed:** `like` is `liking` and `date` is `date_freq`, since `like` is an SQL
  word. The CSV is Mac Roman text with thousands separators in its money columns.

## HCMST (How Couples Meet and Stay Together, Stanford)

What couples did: how they met, how they get along, and whether they stayed
together. Michael Rosenfeld and colleagues surveyed 3,510 American adults in 2017 through
Ipsos's KnowledgePanel (gay, lesbian and bisexual adults oversampled), and followed
up in 2020 (2,107 of them) and 2022 (1,722).

- **Source:** [data.stanford.edu/hcmst2017](https://data.stanford.edu/hcmst2017),
  the 2017 to 2022 combined file, version 2.2. No sign-in.
- **Which waves:** the 2017 survey, with the 2020 and 2022 follow-ups. They come in
  one file with one row per person, so a 2017 couple's later status is in the same
  row. The older 2009 to 2015 panel isn't loaded; see DESIGN.md.

The data file and codebook are committed in `data/raw/hcmst/` (see Terms). The
user's guide comes from a separate Stanford record and isn't committed. To get it,
or to fetch the others again:

```bash
mkdir -p data/raw/hcmst && cd data/raw/hcmst
base="https://stacks.stanford.edu/file/druid:hg921sg6829"
curl -fLo "HCMST 2017 to 2022 small public version 2.2.dta" "$base/HCMST%202017%20to%202022%20small%20public%20version%202.2.dta"
curl -fLo "HCMST 2017 to 2022 v2.2 codebook.pdf" "$base/HCMST%202017%20to%202022%20v2.2%20codebook.pdf"
curl -fLo "HCMST 2017- 2022 user's guide v2.3.pdf" "https://stacks.stanford.edu/file/druid:tq903pj6286/HCMST%202017-%202022%20user%27s%20guide%20v2.3.pdf"
shasum -a 256 *
# a76c1ef8e14a69951db3d71142dfb3866063c7af8d0da67942b744e2727aeb56  HCMST 2017 to 2022 small public version 2.2.dta (4,198,913 bytes)
```

### Terms

The Stanford Digital Repository record ([purl.stanford.edu/hg921sg6829](https://purl.stanford.edu/hg921sg6829))
licenses the data under the Open Data Commons Attribution License 1.0. The data
page adds a data use agreement:

1. The data will not be used to identify individuals.
2. No fee is charged if the data is passed on to others.
3. The contact person (mrosenfe@stanford.edu) hears about work that uses it.
4. The data is cited.

So **the raw files may go in the public repo**, with the citation and no fee, and
the data file and codebook from that record are committed. The user's guide is in a
separate record ([purl.stanford.edu/tq903pj6286](https://purl.stanford.edu/tq903pj6286))
whose license hasn't been checked, so it stays a download.

> Rosenfeld, Michael J., Reuben J. Thomas, and Sonia Hausen. 2023. How Couples
> Meet and Stay Together 2017-2020-2022 combined dataset. [Computer files].
> Stanford, CA: Stanford University Libraries. https://data.stanford.edu/hcmst2017

### The `couples` table

3,510 rows, one per person surveyed in 2017, and 43 of the file's 725 columns,
renamed in plain words. `hcmst.py` maps each to its HCMST variable (`w1_` for
2017, `w2_` for 2020, `w3_` for 2022); the codebook describes them.

| Columns | What they hold |
| --- | --- |
| `caseid`, `weight` | the person, and the survey weight: use it for shares of US adults |
| `partnership` | married, partnered but not married, single with a past partner, or never partnered |
| `gender`, `age`, `education`, `race_ethnicity`, `household_income`, `sexual_identity`, `party_id`, `religious_attendance` | the person |
| `partner_gender`, `partner_age`, `partner_race`, `partner_education`, `partner_party_id`, `same_sex_couple` | the partner, or the last partner for someone single in 2017 |
| `year_met`, `year_together`, `year_married`, `years_together`, `lives_with_partner`, `who_earned_more` | the relationship |
| `met_online`, `met_through_friends`, `met_through_family`, `met_through_work`, `met_at_bar_or_restaurant`, `met_in_school`, `met_in_college`, `met_through_church` | how they met, coded by the survey team from each person's own story |
| `met_online_how` | the person's own answer to whether they met through a dating site, an app, social media or another internet service |
| `relationship_quality`, `sex_frequency` | for people with a partner in 2017 |
| `dated_others_past_year`, `used_app_past_year`, `app_most_used` | meeting anyone besides the partner for dating, romance or sex in the past year; the app questions went only to the 329 who had |
| `surveyed_2020`, `status_2020`, `relationship_end_2020`, and the same for 2022 | whether the 2017 relationship lasted (breakup, divorce or death if not), or whether someone single found a partner |

- **Checked against the codebook:** 2,085 married, 777 partnered, 541 single with a
  past partner, 107 never partnered; 2,107 surveyed in 2020 and 1,722 in 2022;
  402 met online.
- **Two answers on meeting online:** `met_online` (402, coded from the story) and
  `met_online_how` (461 picked some internet service) don't agree exactly.
- **Values:** text columns keep the file's own labels, "Refused" included.
  Yes/no questions are true or false, and null when refused or not asked.
  Negative numbers, the survey's code for a refusal, are null (21 partner ages).
- **Encoding:** the labels are Windows-1252, so "Bachelor’s degree" is read as
  such rather than with a stray control character.

## The chart library

`data/processed/datasets/` holds the datasets charts are drawn from. Each is a parquet file, a card (`.json`) saying who was
asked, when, by whom and what every column means, and the vectors used to search the columns (`.npy`). It stays out of git.

- `uv run python scripts/build_library.py` builds the first three: couples, speed daters and the General Social Survey (about 2 minutes).
- `uv run python -m relationship_explorer.datacharts "your question"` draws from them. When none answers, it looks for an open
  dataset, saves it here and draws from that. Those cards say `"checked": false` until a person has looked at them.

### General Social Survey

75,699 US adults, 1972 to 2024, from NORC at the University of Chicago ([gss.norc.org](https://gss.norc.org)). Downloaded once to
`data/raw/gss/`, which stays out of git. Shares use the weight `wtssps`.

- **2012 is left out for how often people had sex:** in this release (r3a) about 400 people who said "not at all" are marked as not asked.
- **Since 2021 most people answer online** instead of face to face, which can shift answers a little.
- Labels for about 45 columns on relationships are rewritten in plain words in `scripts/build_library.py`. Some of the survey's own are
  easy to misread: "Sex with person other than spouse" is an opinion question.
