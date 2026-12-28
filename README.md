# Relationship Explorer

Ask a question about dating, relationships, marriage or sex. A team of AI agents finds the data, draws the charts, and sets
what studies show next to what people say online.

<p align="center">
  <img src="docs/images/answer.png" width="620" alt="The app answering 'How important are looks in relationships?' with a headline and a bar chart of women and men in four countries who rank personality above looks">
</p>

## What you get

A plain answer, then up to 6 charts. Every chart names its source and links to it.

| | |
|---|---|
| ![Scatter plot: speed daters rated better looking got more yeses](docs/images/chart-looks.png) | ![Line chart: the share of men who say they have cheated fell, while women's rose](docs/images/chart-cheating.png) |
| ![Line chart: the share who say they have cheated, by age and sex](docs/images/chart-cheating-age.png) | ![Area chart: how often married people have sex at each age](docs/images/chart-age.png) |

These are screenshots of real answers. The app picked, drew and titled each chart itself, from the raw survey rows.

When enough posts answer the question, the page also counts what people say online, and how that compares with the studies:

<p align="center">
  <img src="docs/images/opinions.png" width="620" alt="33 posts sorted into views on forgiving a cheating partner, one dot per post: 19 say it deserves a second chance, 7 say never forgive, 4 say cheating is unforgivable, 3 say it is hard to trust again. Below, a sentence compares the posts with surveys.">
</p>

<sub>This example ran entirely on the free local model. The real page also shows a linked quote under each view. They're hidden here to keep people's posts out of the repo.</sub>

A new question takes a few minutes, and the page shows each step as it happens:

<p align="center">
  <img src="docs/images/working.png" width="500" alt="The app at work on 'Would you forgive someone who cheated?', listing what each search has found so far">
</p>

## How it works

Three searches run at the same time. AI models search, sort and write. Plain code does the math and checks their work.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/how-it-works-dark.png">
  <img src="docs/images/how-it-works-light.png" alt="Flow diagram: a question is checked, then planned, then sent to three searches at once (datasets, studies and posts). The results are written into a page, the numbers are checked, and a reviewer reads it before it is shown and saved.">
</picture>

### Why the numbers can be traced

- **Charts from datasets:** the model only picks what to plot. Code works out every value from the raw rows.
- **Numbers from studies:** each one must appear in the sentence it was copied from, or it's thrown out.
- **Posts:** each is sorted twice, and counts only if both sorts agree. The page shows counts, never percentages, because posts aren't a survey.
- **The headline:** every number in it must match a chart on the page or a post count.

### The reviewer

A page can have correct numbers and still mislead. So a last agent reads each new answer like a skeptical reader, and code acts on
what it can prove.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/reviewer-dark.png">
  <img src="docs/images/reviewer-light.png" alt="Five problems the reviewer fixes, each with a before and after: an off-topic chart, a wrong title, words that go too far, a quote in the wrong view, and no chart that answers the question.">
</picture>

<sub>The first two "before" titles are real mistakes from earlier runs. The other examples, and the "after" wording, are illustrations.</sub>

## Results

**Reading posts.** Another part of the project turns each post into rows like *height, wants, dealbreaker*, with the quote that shows it.
Six model setups were scored once on 100 posts whose labels were drafted by a model and checked by hand:

| Model | F1 [95% range] | Precision | Recall | $ per 1k posts |
|---|---|---|---|---|
| Claude Opus 5.6 | 0.86 [0.79, 0.93] | 0.98 | 0.77 | 1.65 |
| **Claude Sonnet 5.6 (chosen)** | **0.85 [0.79, 0.91]** | **0.92** | **0.79** | **1.13** |
| Qwen 4 35B-A3B, local, thinking | 0.71 [0.60, 0.81] | 0.90 | 0.59 | 0 |
| Claude Sonnet 5.5 | 0.66 [0.52, 0.79] | 0.89 | 0.53 | 0.60 |
| Claude Haiku 5.5 | 0.65 [0.52, 0.77] | 0.66 | 0.64 | 0.05 |
| Qwen 4 35B-A3B, local | 0.54 [0.38, 0.67] | 0.72 | 0.43 | 0 |

Sonnet 5.6 is the cheapest model past both bars (precision 0.85, recall 0.70) and within noise of Opus 5.6. The scored posts are from
YouTube and Bluesky, after prompt tuning on 50 others. Precision comes from a blind judge's check of 200 random posts. It has not been
scored on Reddit posts, which are longer. More in [DESIGN.md](DESIGN.md) and [evals/extraction](evals/extraction/README.md).

**Speed and cost.** The last three new questions took 2.5 to 4 minutes and cost $0.07 to $0.13 each. Saved answers open right away.

## What it can't do yet

- **Many questions get no opinions section.** It needs at least 10 posts that truly answer the question.
- **Answers as a whole haven't been scored.** Only post reading has. An answer eval is next.
- **Charts from the reviewer's second search aren't reviewed**, so a misleading one can still get through.
- **Posts aren't a survey.** They show what some people write online, not what most people think.
- **One topic is blocked:** anything about sex and people under 18.

## Run it

You need [uv](https://docs.astral.sh/uv/), keys for Anthropic, OpenAlex and Brave Search, and
[LM Studio](https://lmstudio.ai) with `qwen/qwen4-35b-a3b` loaded.

```bash
uv sync
cp .env.example .env   # fill in the keys
```

Add the two models to `.env`:

```bash
EXPLORER_MODEL=claude-sonnet-5-6            # plans, writes, reviews
EXPLORER_READER_MODEL=qwen/qwen4-35b-a3b    # reads and sorts, on your machine
```

Posts and downloaded datasets aren't in the repo. [data/README.md](data/README.md) lists the scripts that collect the posts and build the
database, and what each costs. `scripts/build_library.py` builds the starting datasets. Then:

```bash
uv run streamlit run app.py
uv run pytest
```

The page has three tabs: **Ask** answers a question, **Query** counts posts with filters you pick, and **Sources** shows the posts behind them.

**Built with** Python, Claude, Qwen, DuckDB, Altair, Streamlit, Pydantic and Langfuse.

## Data credits

Reddit posts come from Webis-TLDR-17 (Syed, Völske, Potthast and Stein, 2017),
[doi:10.5281/zenodo.1043504](https://doi.org/10.5281/zenodo.1043504), licensed
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

Reddit posts from 2017 on come from [Project Arctic Shift](https://github.com/ArthurHeitmann/arctic_shift)
by Arthur Heitmann.

The charts above use the [General Social Survey](https://gss.norc.org) (NORC at the University of Chicago) and Columbia University's
speed dating experiment.

The repo includes one survey file: How Couples Meet and Stay Together (Rosenfeld, Thomas and Hausen, 2023), under the
[Open Data Commons Attribution License](https://opendatacommons.org/licenses/by/1-0/). Its terms are in [data/README.md](data/README.md#terms-1).

## License

The code is under the [MIT License](LICENSE). The survey file keeps its own license.
