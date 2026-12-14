# Design

Short records of what this project does, what it refuses to do, and the numbers it has to hit. Decision records are added below as choices get made.

## Who it's for

People who want a straight answer to a relationship question in plain English, such as "How often do people say height is a deal-breaker?" or "What share of married couples rarely have sex?". Each answer keeps two kinds of evidence apart:

- **What people say:** preferences and claims pulled from YouTube comments and Reddit posts, with counts, a chart and the exact quotes, each linked to its source.
- **What people do:** published studies and surveys found for the question, each with its source, year, sample size and the sentence that supports the claim.

When the data is too thin to answer, the answer says so.

It is also written for engineers and hiring managers reading the repo. The decisions are recorded here, together with the numbers behind them.

## What it must never do

- **Rate looks from photos.** No image scoring of any kind, now or later.
- **Store usernames.** Posts are kept without author names or handles. The Webis script already drops the `author` field.
- **Put raw posts in the public repo.** Downloaded and processed data stay local: `data/raw/` and `data/processed/` are gitignored. The repo holds code, schemas and aggregate results, not post text dumps.

## Budgets

| Budget | Target |
| --- | --- |
| Cost per answer (USD) | TODO |
| p95 latency per answer (seconds) | TODO |
