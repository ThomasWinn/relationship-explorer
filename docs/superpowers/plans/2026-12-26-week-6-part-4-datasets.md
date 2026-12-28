# Week 6, part 4: datasets and scientific charts

**Goal:** A question gets line, scatter, pie and similar charts drawn from raw data. When no saved dataset answers it, a scout
finds an open one, saves it, and it's there for the next question. (The page, planned as part 4, becomes part 5.)

**How it works**

1. `library.py` keeps each dataset as a parquet file plus a card: who was asked, when, where it came from, and every column in
   plain words. `Library.search(question)` finds the columns closest in meaning, across all datasets.
2. `plots.py` shows those columns to a model, which picks what to plot. It never sees or writes a value. Code does the math
   and the drawing, then a second call titles each chart from what the math found.
3. `scout.py` runs when the saved columns don't answer the question. A second, narrow model call checks
   that against what was really charted, because the first one is too easily pleased. It searches Our World in Data, OSF, Zenodo
   and Borealis, saves up to 2: downloads, cleans and saves them. Then step 2 runs again on the new ones.

**Kinds of chart:** line with a margin of error, stacked area, scatter with a fitted line, pie, histogram, heatmap, bars with
margins of error.

Also grouped bars, and countries ranked by their latest number.

**Rules**

- Missing answers ("refused", 99, -1) never reach a chart. Code removes them when a dataset is saved.
- Fewer than 50 people: no chart.
- Sexual questions: no rows of anyone under 18, and no dataset about minors. Questions about minors and sex get nothing.
- A title may only use numbers the math found, and can't say "rose" for a line that fell. Otherwise it's a plain description.
- Only open downloads: no logins, and no getting around a site's block on programs (Harvard Dataverse and ADA have one).
- A dataset the scout found says so under its chart until a person has checked it.
- At most 60 MB per file. Dataset text is data, never instructions. Datasets stay in `data/processed/`, out of git.

**Tasks**

- [x] 1. Library: clean, save, load, search. Tests: missing codes, labels, numbers with odd codes, search across datasets.
- [x] 2. Plots: one test per kind on made-up data with a known answer, plus every rule above.
- [x] 3. Scout: search, pick, download, describe, save, reuse. Tests with a fake web.
- [x] 4. `scripts/build_library.py`: couples, speed daters, General Social Survey. Check numbers against published ones.
- [x] 5. Try on Qwen: questions the library answers, and questions only the scout can. Look at every chart. Record results.

**Results (Dec 26, all on the free local Qwen model, $0)**

- 580 tests pass. Known General Social Survey numbers came out as remembered (not looked up): affairs in 1991 were 21% of
  men and 10% of women, and 68% of married people called their marriage very happy in 1973.
- 18 questions tried over several rounds, with fixes between rounds, so this isn't a clean score. In the last run of each,
  every question got at least one chart, except penis size: no open dataset came up for it.
- **The scout works for real.** It found and saved a study of motives for cheating (Zenodo), two jealousy surveys with
  3,772 and 2,240 people (OSF), an attachment study (Zenodo), a breakup study (OSF), and world numbers for divorce, births
  and LGBT rights (Our World in Data).
- **Reuse works.** "Do people in open relationships get less jealous?" was answered in 18 seconds from the jealousy surveys
  saved for an earlier question, with no search. A first trip took 43 to 144 seconds.
- Fixed by looking at the charts: marital status turned into "1 to 2"; the two ends of rating scales thrown away; a breakup
  chart split by gender codes nobody had explained; averages across all countries; 0% and 100% steps for yes/no laws.
- The narrow check got 40 of 40 on 20 cases, but it was tuned on those same cases.

**Still weak**

- Some of Qwen's titles are clumsy or wrong ("Higher self-rated looks" for looks rated by dates). Sonnet 5.6 was tried on Dec 29: 19 saved
  title requests for $0.08, with clearly better titles by eye, though not perfect. Letting it pick the charts too cost $0.04 to $0.06 a question.
  On "What age do people lose their virginity?", Qwen charted how old survey takers are and called it answered. With Sonnet picking, the
  scout went out and found a study of it. One run each, so a sign and not a score.
- "Do couples have sex less the longer they're together?" gets one good chart. Qwen can't fix its other two when they come back.
- Many OSF projects hold no readable file at the top or one folder down.
- Fixed Dec 29: "Do couples with kids have less sex?" was refused, because "kids" and sex together counted as a question about minors.
  Parents, wanting kids and "high school degree" no longer count. Posts keep the stricter word check, so a question about parents and sex finds few.
- No survival curves: the couples survey only has relationships that lasted to 2017 or were someone's last, so a curve would mislead.
