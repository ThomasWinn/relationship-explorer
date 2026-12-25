# Week 5: three agents measured against one, and a public page

Status: approved Dec 25, 2026. Changed Dec 26: the comparison is off for now and the research agent comes before the
launch; see [the handoff](../../handoff-week-6.md). Weeks 1 to 4 are in [the build plan](../../build-plan.md).

## Goal

A public repo and a live page anyone can ask, with a measured answer in `DESIGN.md` to one question: do three agents
answer better than one, and is it worth what they cost?

**Not in week 5:** the research agent (week 6), 40 unanswerable questions and evals in CI (week 7), search over post
text (week 8).

**It fails if:** post text, a key or a private file reaches the public repo; a stranger can run up the bill; or the
comparison is reported without saying how sure it is.

## Part 1: three agents or one

### The two designs

| Step | One agent (built in week 4) | Three agents |
|---|---|---|
| Plan | The same model decides as it goes | **Planner** splits the question into the evidence needed. It has no functions |
| Find | Calls the query functions | **Analyst**: the same loop, functions and prompt, plus the plan |
| Check | Code checks numbers, result ids and quotes | The same code check, then a **checker** model |

- **The checker looks for what code can't:** a share described as being of the wrong group, a claim reported as a
  preference, a conclusion wider than the evidence, a caveat that's missing. In week 4 an answer passed every code
  check while calling 5 posts "20% of the 200", when it was 20% of the 25 stating their own preference.
- **One correction, in both designs.** Whatever a check finds goes back to the answering model once. What's left is
  shown above the answer.
- **Same everything else:** functions, model, effort, call limit and database, so a gap can only come from the split.

### Approaches considered

| Approach | For | Against |
|---|---|---|
| **Planner, analyst, checker over fixed functions (chosen)** | Tests the split itself; every part already has tests | Two more model calls per answer |
| Add only a checker | Cheaper, and probably most of the gain | Not the comparison the project set out to make. If three wins, a run without the planner can test it later |
| Agents that write SQL | Covers more questions | A wrong query still returns a number |

### 40 questions with an answer key

- 14 on what people say, 10 on what people do, 6 comparing groups, 5 needing both kinds, 5 the data can't answer.
- None is one of week 4's ten, which the agent was built on.
- Each has a **key**: the function call that answers it, the row and column to read, and a correct sentence with a slot
  for the number. A script fills the slots from the database, so a rebuild can't leave a key out of date.
- The user reads all 40 before any run. After that, questions, prompts and database are frozen.

### Scores

| Score | How | Why |
|---|---|---|
| **Right answer (decides)** | Opus 5.6 compares the headline with the key: right or not, with a reason. It isn't told which design wrote it | Catches wrong wording, which the next score can't |
| Grounded | Code: every number, result id and quote checks out | The build plan's "faithfulness". Close to 100% for both already, so it can't decide |
| Cost per answer, p95 seconds | From the same runs, one question at a time | What the split costs. Also fills the two budgets still marked TODO |

The user marks 20 of the judge's calls blind. Under 18 matching, the judge's prompt is fixed and all answers are judged
again.

### The rule, set before any run

- **Three agents win only if** the 95% range of the paired gap in right answers, over 2,000 resamples of the questions, is
  above zero. Otherwise one agent stays.
- With 40 questions, only a gap of about 5 or more is likely to clear that. A smaller one is reported as "can't tell".

### Which model answers

The winning design then runs on Haiku 5.5 and Opus 5.6 as well as Sonnet 5.6. The live page gets the cheapest one that isn't
clearly behind the best, the same rule that picked the extraction model. This replaces the build plan's Opus 5.5.

The other half of the plan's routing comparison, a cheap model for extraction, is already measured in `DESIGN.md`.
Extracting everything again with Opus isn't worth its cost.

## Part 2: the live page

### Who can ask

**Anyone, up to $10 a month** (decided Dec 25, 2026). Three guards:

1. **The real limit:** a spend limit in the Claude Console on a workspace used only by the live page, so it can't touch the
   user's other work. When it's reached, requests fail with a 400 error.
2. **A daily cap** in the app, so one busy day can't use up the month. It counts all visitors together and resets if the app
   restarts, so it's a brake, not the limit.
3. **10 questions per visit**, and questions up to 300 characters.

When live answers are off, the page says so in one sentence and offers saved answers to the ten sample questions. Query and
Sources never call a model and always work.

### The data it uses

- **A second database without post text:** every table the functions read, with each post's text emptied and links kept only
  where a post is quoted. Measured Dec 25: 35 MB against 2.8 GB, with the same results from the five functions compared.
- **It lives in a private GitHub repo.** The page downloads it at start with a read-only token for that one repo. The quotes
  are public posts, but `DESIGN.md` says no post text dumps in the public repo, and one file of thousands of quotes is one.
- **The saved answers are in it too,** since they contain quotes.
- **Rejected:** a new account with a file host (one more thing to look after), and committing the database (breaks that rule).

### Going public

- **The current repo goes public as it is,** history and old pull requests included. The user's email is on its commits, which
  is normal for public repos, and the user is fine with it (Dec 25, 2026).
- **Rejected:** a new repo with the email replaced. It adds a step and a second copy to keep in step, for a little less spam.
- **Checked Dec 25:** no keys, no Bluesky account ids and no collected quotes in the history. The check becomes a script and
  runs again just before publishing, with a read through the old pull requests.
- **The README says plainly:** Reddit rows have no accuracy score, and many Reddit claims are about one person.
- **HCMST's terms:** cite it, and the user tells Stanford's contact person about the project.
- **Nothing is published until the user says so that day.**

### If there's time

A read-only MCP server offering the page's functions. First to be cut.

## What the user does

| When | What |
|---|---|
| Before the comparison | Approve a budget, read the 40 questions, later mark 20 answers |
| Before launch | Create the Console workspace, its spend limit and its key; a read-only GitHub token; a Streamlit account |
| Launch day | Say yes to publishing |

## Cost

Not known until the first 3 questions, run under a small cap, show Sonnet's cost per answer. The comparison is about 160 answers and 160 cheap
judgements. As a guide, if one Sonnet answer costs $0.04 and three agents cost 2.5 times that, it comes to about $9 plus the
judge. The plan stops for a go-ahead with the measured number.

## Left to the builder

- Prompts for the planner, checker and judge.
- README layout and which charts it shows.
