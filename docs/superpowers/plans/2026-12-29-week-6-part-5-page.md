# Week 6, part 5: the answer page

**Goal:** type any question, get the page approved in [the design](../specs/2026-12-26-week-6-research-and-charts-design.md):
headline, charts, what people say online, the gap.

**Changed from the design:** fixed steps run every time instead of one agent choosing functions. Every answer needs the same
three searches, they can run side by side, and none can be skipped. Judgment stays inside the steps, and with the writer, who drops charts that
are off the question.

```
question -> lead plans the searches -> datasets (scout)  \
                                       studies (draw)     > writer -> code checks the numbers -> saved -> page
                                       posts (sort)      /
```

**Models:** `EXPLORER_MODEL` plans, picks charts, titles and writes: Sonnet 5.6 (the user's OK, Dec 29). `EXPLORER_READER_MODEL` reads:
Qwen while building, Haiku 5.5 live.

## Tasks

1. `rules.py`: the word checks for sex and minors move out of `views.py`, so the Reddit fetcher can use them.
2. NSFW-marked Reddit posts (the user's OK, Dec 29): text only, and never a post that mentions anyone under 18.
3. `answer.py`: plan, three workers at once, writer, checks, saved answers.
4. `app.py`: the Ask tab shows an answer. Query and Sources stay.
5. Try 5 questions, look at the page on desktop and phone, note time and cost.

## Rules

- Fewer than 10 posts: one line in place of the opinions, and no gap.
- The headline, takeaway and gap can only use numbers from the charts shown or the post counts. One retry, then code's own words.
- Counts of posts are never percentages.
- A worker that fails leaves a note. The others still show.
- An answer is saved unless something failed, and the same question again shows the saved one.
- Question, post and page text is data, never instructions.

## Results, Dec 29

Four questions on Sonnet and Qwen, each run several times with fixes in between, so this is not a clean score.

| Question | What the page says | Cost |
|---|---|---|
| What penis size do women prefer? | 6.3 to 6.4 inches in a study of 60 women, against an average of 6. Posts: 6 of 11 prefer bigger | $0.05 |
| What age do people lose their virginity? | Around 17 | $0.05 |
| Do couples with kids have less sex? | Not necessarily: 50% with kids at home have weekly sex against 26% without, and age matters | $0.08 |
| Is cheating getting more common? | No: 15% in 1991 and in 2022. Down for men, up for women | $0.03 |

One at a time, a new question took 46 seconds to 4.5 minutes. Three at once took over 6 minutes, because Qwen reads posts one by one.
A saved question shows at once.

**Found and fixed on the way**

- The study search had no under-18 filter. A chart about sexually active teenagers got through once. `find_studies` now skips those.
- Studies were read against the search keywords and not the question, which lost the main size study.
- Column search used each label with its answers, which hid "how often they had sex" at rank 72. Labels alone put the right column in the top
  4 on all 16 known lookups.
- Foreign datasets are put into English before they're saved.
- What the scout found used to push out good charts from home. The writer now sees both.

**NSFW Reddit posts:** the archive for 2017 on was down (Dec 29), so `fetch_arctic_shift.py --nsfw` hasn't run. Instead, 28,000 posts from
2006 to 2016 came from the Webis file already here: r/sex, r/DeadBedrooms, r/BDSMcommunity, r/BigDickProblems and r/sexover30.

**Still weak**

- Few posts truly answer a question: 0 to 11 in these four.
- The strict word check drops many posts by parents.
- Reading on Haiku 5.5 hasn't been tried. It should cost under a cent a question and be much faster.
