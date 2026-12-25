# dating-preference-explorer

## Setup

```bash
uv sync
cp .env.example .env   # then fill in the keys
```

Then collect the data and build the database; see
[data/README.md](data/README.md) for the scripts in order, what each keeps and
what it costs. Downloaded and generated data stay out of git.

Sources so far: Reddit posts from the Webis-TLDR-17 corpus (2006 to 2016) and
the Arctic Shift archive (2017 on), YouTube comments on street-interview,
dating and reaction videos, and Bluesky posts (2023 on). Video transcripts from
Gemini are kept private.

## The page

```bash
uv run streamlit run app.py
```

**Ask** has a model answer a question from the data, with charts, quotes and what limits the answer. **Query** counts
posts with filters you pick, and **Sources** shows the posts behind them. Ask uses Qwen in LM Studio unless
`EXPLORER_MODEL` names another model, such as `claude-sonnet-5-6`.

## Extraction score

Each post becomes rows like *height, wants,
dealbreaker* or *money, claims*, with the quote that shows it. So far that covers
11,441 YouTube comments and Bluesky posts and 7,500 Reddit posts from 2017 on.
Six model setups were scored once on 100 hand-labeled YouTube and Bluesky posts, after prompt tuning on 50 others,
and checked for precision on 200 random posts by a blind judge:

| Model | F1 [95% range] | Precision | Recall | $ per 1k posts |
|---|---|---|---|---|
| Claude Opus 5.6 | 0.86 [0.79, 0.93] | 0.98 | 0.77 | 1.65 |
| **Claude Sonnet 5.6 (chosen)** | **0.85 [0.79, 0.91]** | **0.92** | **0.79** | **1.13** |
| Qwen 4 35B-A3B, local, thinking | 0.71 [0.60, 0.81] | 0.90 | 0.59 | 0 |
| Claude Sonnet 5.5 | 0.66 [0.52, 0.79] | 0.89 | 0.53 | 0.60 |
| Claude Haiku 5.5 | 0.65 [0.52, 0.77] | 0.66 | 0.64 | 0.05 |
| Qwen 4 35B-A3B, local | 0.54 [0.38, 0.67] | 0.72 | 0.43 | 0 |

Sonnet 5.6 is the cheapest model past both bars (precision 0.85, recall 0.70)
and within noise of Opus 5.6. It has not been scored on Reddit posts, which are
longer. Why, and what the numbers can't tell you:
[DESIGN.md](DESIGN.md). How the labels and scores work:
[evals/extraction/README.md](evals/extraction/README.md).

## Data credits

Reddit posts come from Webis-TLDR-17 (Syed, Völske, Potthast and Stein, 2017),
[doi:10.5281/zenodo.1043504](https://doi.org/10.5281/zenodo.1043504), licensed
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

Reddit posts from 2017 on come from [Project Arctic Shift](https://github.com/ArthurHeitmann/arctic_shift)
by Arthur Heitmann.
