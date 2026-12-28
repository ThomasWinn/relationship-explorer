# Week 6: research agent, chart skill and a new answer page

Status: approved Dec 26, 2026. Follows [the handoff](../../handoff-week-6.md). Where this disagrees with
[the build plan](../../build-plan.md) or the handoff, follow this file.

## Goal

Someone asks any question about dating, relationships or marriage and gets a straight answer led by charts, with little text
and a source for every number. It also shows a related chart or two they didn't ask for.

The test question is "What size do women prefer?". Today the page can't answer it: the agent only knows 17 broad topics and
two datasets.

**It fails if** a chart shows a number its source doesn't say, the quotes don't answer the question, or the page is mostly text.

## What an answer looks like

The user approved this layout from a mockup on Dec 26.

1. **Headline.** One or two sentences that answer the question.
2. **What actually happens.** Charts from studies and surveys, including related ones nobody asked for. Under each: a link to
   the source, who was studied and how many.
3. **What people say online.** One takeaway sentence, then a chart with one dot per post, grouped by the view it gives, with
   one linked quote per view. It shows counts, never percentages, and says it isn't a survey.
4. **The gap.** One or two sentences on where the two sides agree or differ.

When a part has nothing to show:

- **Fewer than 10 posts answer the question:** part 3 is one line saying people online don't say much about it, and part 4 is
  left out.
- **No study or survey has a number to chart:** part 2 says so in one line.
- **Neither has anything:** the headline says the page can't answer. It never answers from the model's own knowledge.

## How it works

The agent in `agent.py` stays, and picks from functions as it does now. It gains three:

| Function | What it does | Returns |
|---|---|---|
| `find_studies(query)` | Searches papers, then the web if needed, and reads what it opens | Findings: a number, its unit, who it describes, sample size, the sentence it came from, and the source |
| `sort_posts(words, views)` | Finds posts by search words and sorts them into the views the agent names | A count and up to 3 quotes per view |
| `place_in_spread(value, mean, sd)` | Works out where one finding falls in a group | "Longer than about 96 in 100", and the curve to draw |

It keeps `survey_share` and `speed_dating_stated_vs_chosen`. `count_preferences` and `get_quotes` leave Ask but still run the
Query and Sources tabs. The prompt tells the agent to look for one or two related angles, as girth was for the size question.

After the answer passes its checks, a separate **drawing step** gets the findings and the chart skill, and designs up to
5 charts. If drawing fails, the answer still shows.

### Finding studies

1. **Papers:** search OpenAlex. If it has no abstract for a paper, try Europe PMC, then Semantic Scholar.
2. **Full text:** open it through Europe PMC when it's free there. Otherwise use the abstract, and the source line says "abstract only".
   This matters: the abstract of the main size study says 75 women, but the full paper shows only 60 gave a preference.
3. **Web:** search Brave when papers give fewer than 3 numbers to chart. This will be common: a search for research on couples
   sleeping in separate beds found 4 papers, while a web search found national surveys.
4. **Reading:** a model pulls the findings out of each text.

Each source has a trust level: 1 for a peer-reviewed paper, 2 for a preprint or large survey such as Pew, 3 for a company's own
data, 4 for news or a blog. Levels 3 and 4 are named in the chart's source line, such as "company survey", and never called a
study. A news story about a study is replaced by the study when it can be found.

Numbers from different studies can share a chart when they measure the same thing in the same unit. Code converts units.

### Sorting posts

1. The agent gives search words and 2 to 5 views, such as "wants bigger" and "too big hurts".
2. Code searches the full text of the posts, takes the matching sentence and its neighbors, drops repeats, and keeps up to 200.
3. A model puts each one in a view or in "doesn't answer", copies the exact words that show it, and says whether the person
   gives their own view or repeats someone else's. Most should land in "doesn't answer".
4. A second pass checks each post that was put in a view, by itself. (Added Dec 26, after the first try mislabeled many.)
5. Code drops any whose words aren't in the post, then counts posts. The model never counts.

For sexual questions, posts that mention anyone under 18 are dropped before a model sees them, and questions about minors are refused.
A question about adults who have children isn't one of those (Dec 29).

### The chart skill

`skills/charts/SKILL.md` is written for this repo, following the rules of the Claude skill used for the mockup: how to pick a
chart form, colors that work for colorblind readers, direct labels and one axis.

- The model writes the design in Vega-Lite, a format that describes a chart as data and that Streamlit draws itself.
- It names findings by id (`r1f3`). **Code fills in every value**, in one of three shapes: plain values, a curve, or a row of people
  for "45 of 50".
- Code rejects a design that carries its own data, links, images or formulas, uses fields that don't exist, or doesn't fit the
  Vega-Lite format. The model gets one retry. After that, code draws a plain bar chart of the same findings.
- Charts of bodies use bars, rulers and curves, never drawings of anatomy.

### Checks

`agent.check()` already rejects numbers that aren't in a function's result. It now also covers chart titles and the gap. For studies:

- The quoted sentence must be in the text that was opened.
- The number must be in that sentence.
- The sample size must be in the text, or the source line says it isn't stated.

These catch invented and miscopied numbers. They can't catch a real number described wrongly.

Paper, web page and post text goes inside tags, as data and never as instructions.

## Models and cost

A deployed page can't reach Qwen on the user's Mac, so the live page uses Claude for everything.

| Job | While building | Live |
|---|---|---|
| Answering and drawing | Qwen, free | Claude Sonnet 5.6 |
| Reading papers and sorting posts | Qwen, free | Claude Haiku 5.5, if it sorts well enough; otherwise Sonnet 5.6 |

A second setting, `EXPLORER_READER_MODEL`, sits beside `EXPLORER_MODEL`.

**Prompt tuning is for the live model.** In a first try, Qwen mislabeled many posts and returned a label for only 133 of 320.
Before trusting any count, 100 posts from 3 questions are labeled by hand and the live model is scored on them. The bar:
at least 8 in 10 posts it puts in a view belong there. This costs a few cents and needs the user's OK first.

**A new question might cost about $0.10.** That's a guess from token counts, almost all of it Sonnet. At the $10 monthly limit,
that's about 3 new questions a day for all visitors together. Saved answers cost nothing. Step 5 below measures the real number.

Answers are saved in `data/processed/answers.duckdb`, which stays out of git because it holds quotes. The same question again,
ignoring case and punctuation, shows the saved one. On the live page, answers saved since the last restart can be lost. The ones
shipped with the database can't.

## Post text for the public page

Sorting needs the post text, which the 37 MB live database leaves out.

| Choice | Size | Posts matching a narrow size search |
|---|---|---|
| **All posts with a link (chosen)** | 421 MB | 948 |
| One post in five | 85 MB | 163 |
| Dated posts only (2017 on) | 31 MB | 46 |

Few matching posts really answer a question, so the smaller sets would often miss the 10-post minimum. Searching the full set
took under a second per question.

The text goes in one compressed file, attached to a release in the private database repo, and is downloaded when the app starts.
It is never in the public repo. **The risk** is that Streamlit's free hosting may not have room. That gets tried before the rest of
the launch work. If it fails, the one-in-five file is the backup.

## Approaches

How charts get drawn. The user picked B on Dec 26.

| | Trade-off |
|---|---|
| A. A fixed set of about 8 charts | Most reliable, but answers start to look alike |
| **B. A chart skill, with code filling in the numbers** | Flexible and testable on Qwen, but needs a fallback |
| C. Claude draws each graphic from scratch | Best for illustrations, but slowest, costliest and hardest to check |

What people say online. The user picked 1, switching to 3 under 10 posts.

| | Trade-off |
|---|---|
| **1. A chart of opinions with one quote per view** | Shows how opinion splits, but needs good sorting |
| 2. Quotes only | Simple, but a few quotes can't show a split |
| 3. Leave the section out | Clean, but loses the comparison |

## Order of work

1. **Studies:** `research.py` and `find_studies`. Done when 5 test questions each return findings that pass the checks, or
   correctly return none.
2. **Posts:** `views.py` and `sort_posts`. Done when the size question gives a chart like the mockup's.
3. **Charts:** the skill, `charts.py` and the drawing step. Done when every design either draws or falls back.
4. **Page:** the new layout in `agent.py` and `app.py`, with a line showing what it's doing while it works.
5. **Trial:** 5 questions on Qwen, then the sorting check and 5 answers on Claude, each after the user's OK. Record cost and time.
6. **Launch:** week 5's Tasks 5 and 6, starting with the post text on Streamlit.

Tests come first for each piece and use saved responses, so they need no network and cost nothing.

The 5 test questions: what size women prefer; whether men care about a partner's past; how many couples sleep apart; whether
couples with a prenup divorce more; and one that can't be answered.

## Not in this week

A stronger checker for whole answers: the user asked for one on Dec 26, for later. It should reread each number against its
source and catch shares of the wrong group and numbers that are off the question, which code can't see.

The 40-claim citation eval, the planner and checker in `team.py`, search by meaning (week 8), PDFs, live searches of Reddit or
YouTube, and archived copies of web pages.

## Calls made without asking

- Drawing is a separate step, so a bad chart can't break an answer.
- The web is searched only when papers fall short.
- Sources are stored inside the saved answer, not in the build plan's `sources` table.
- The bar of 8 in 10 for sorting, the cap of 200 posts, and the 5 test questions.
