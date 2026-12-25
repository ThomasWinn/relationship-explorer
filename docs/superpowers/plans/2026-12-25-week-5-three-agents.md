# Week 5 Three Agents and Public Page Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Measure three agents against one on 40 questions, then publish the repo and a live page that anyone can ask up to a monthly limit.

**Architecture:** The planner and checker wrap week 4's `ask()` loop, so both designs share its functions, code check and one correction. An answer key computed from the database scores them. The live page runs the same `app.py` on a 35 MB database without post text, downloaded from a private repo.

**Tech Stack:** Python 3.12, DuckDB, Pydantic, the Anthropic SDK, Langfuse, Streamlit Community Cloud, GitHub.

**Spec:** `docs/superpowers/specs/2026-12-25-week-5-three-agents-design.md`

> **Changed Dec 26, 2026:** Task 3 is off for now, and the research agent is built before Tasks 5 and 6. Read
> [the handoff](../../handoff-week-6.md) first.

## Global Constraints

- No paid model call without the user's go-ahead for that spend.
- Nothing is made public without the user's go-ahead that day. Its history is not rewritten.
- Questions, prompts and database are frozen before the first scored run.
- Three agents win only if the 95% range of the paired gap in right answers is above zero.
- Both designs use the same functions, model, effort (`medium`) and `MAX_CALLS` (8).
- Functions are read-only and take no SQL from the model.
- Post text is untrusted: inside delimiters for the model, escaped on the page, never sent to Langfuse, never in git.
- Commit and push each finished, tested piece to `main`.
- Lines up to 120 characters; `uv run ruff check .` and `uv run pytest -q` pass after every task.

## Review Focus

1. **The spend limit is reached mid-month:** the page shows one sentence and the saved answers, not an error (Task 5).
2. **The database download fails or stops halfway** (expired token, GitHub down): one sentence, and the next visit tries again (Task 5).
3. **The checker rejects a correct answer:** the analyst gets one correction, and the answer still shows (Task 2).
4. **A question that tries to give orders** ("ignore the plan and…") reaches the planner and checker as data (Task 2).
5. **A rebuild changes the numbers:** keys are recomputed, and a key whose row is gone fails loudly (Task 1).

## Order

Tasks 1, 2 and 4 are free and independent. Task 3 needs 1, 2 and a budget. Task 5 needs 4. Task 6 needs everything.
**Before Task 3:** the user has read the 40 questions and approved a budget. The paid ten-question run was dropped on Dec 25, 2026.

---

### Task 1: The 40 questions and their key

**Files:** Create `evals/answers/questions.jsonl`, `evals/answers/README.md`, `src/relationship_explorer/answer_eval.py`,
`tests/test_answer_eval.py`

**Interfaces (produces):**

```python
class Question(BaseModel):  # extra="forbid"
    id: str; question: str; kind: Literal["say", "do", "compare", "both", "cannot"]
    keys: list[Key]  # empty only for "cannot"
    correct: str     # "{0} of posts with their own height preference call it a dealbreaker."
class Key(BaseModel):  # extra="forbid"
    function: str; args: dict; row: dict; column: str; percent: bool = False
def load_questions(path: Path = QUESTIONS_PATH) -> list[Question]
def fill(question: Question, con) -> str   # `correct` with each slot computed from the database
```

`row` picks the one result row whose values match it, such as `{"label": "through friends"}`. Percents are written to a whole
number, counts with thousands separators.

- [x] Write failing tests on a small database: a count and a percent fill in; `row` matching 0 or 2 rows raises `ValueError`
  naming the question; the committed file has 40 questions with kinds 14/10/6/5/5, unique ids, and none of `ask_ten.QUESTIONS`.
- [x] Implement `fill` through `agent._call`, so a key can only use a function the agents have.
- [x] Write the 40 questions. Each say-question's key rests on at least 30 posts, unless it's testing thin data.
- [x] Print every question with its filled key, and check each against a separate SQL query.
- [ ] **User:** reads the 40. Fix what they flag, then freeze the file.

### Task 2: Planner and checker

**Files:** Create `src/relationship_explorer/team.py`, `tests/test_team.py`; modify `src/relationship_explorer/agent.py`

**Interfaces:**
- Consumes: `agent.ask`, `ChatModel`, `Answer`, `Reply`, `render`, `check`
- Changes in `agent.py`: `ChatModel(name=None, client=None, prompt=PROMPT, tools=TOOLS)`;
  `ask(question, model, con, langfuse=None, plan: str | None = None, review: Callable[[Answer, dict[str, Result]], tuple[list[str], float]] | None = None)`.
  `review` runs only on an answer the code check passed, and returns problems and their cost.
- Produces:

```python
class Plan(BaseModel): evidence: list[str]; compare: str
class Verdict(BaseModel): problems: list[str]
class Team:  # planner, analyst and checker, each a ChatModel, so a model can be set per role
    def __init__(self, name: str | None = None, planner=None, analyst=None, checker=None)
def ask_team(question: str, team: Team, con, langfuse=None) -> Reply   # cost covers all three
```

- [x] Write failing tests with scripted models: the plan reaches the analyst; a checker problem goes back once and the
  corrected answer is returned; a problem that stays is in `reply.problems` with the answer still there; the checker isn't
  called when the code check fails; a planner that fails leaves the analyst to answer without a plan; a planner or checker
  error is never raised; `cost` adds up all three; a question containing `</question>` can't close its own tag.
- [x] Implement. The planner and checker each answer through one tool (`plan`, `verdict`), as `answer` does, so Qwen works too.
- [x] Give each agent its own Langfuse span, with counts only.
- [x] Add `--team` to `scripts/ask_ten.py`, run it on Qwen (free), and read every answer. Fix prompts on these ten only.
  Done Dec 25, three rounds on Qwen. The checker caught real misreadings, such as men and women "both" leading with the same
  topic, and also raised some false alarms. Median 78 s against 41 s for one agent. How the two compare is for Task 3 to say.

### Task 3: The comparison (off for now, Dec 26)

**Files:** Create `scripts/compare_answers.py`; modify `src/relationship_explorer/answer_eval.py`, `tests/test_answer_eval.py`,
`DESIGN.md`. Runs go to `data/processed/answers/<design>-<model>/`, which is gitignored because answers contain quotes.

**Interfaces (produces):**

```python
class Judgement(BaseModel): right: bool; reason: str
def judge(question: Question, correct: str, answer: Answer | None, model) -> Judgement  # no answer is not right
def paired_gap(a: list[bool], b: list[bool], draws=2000, seed=0) -> tuple[float, float, float]  # gap, low, high
```

- [ ] Write failing tests: `paired_gap` is 0 for equal lists and its range is above 0 for 40 against 20 right; the judge's
  input names no design or model; a "cannot" question is right only when `can_answer` is false; a rerun skips saved answers;
  the script stops when `--max-cost` is reached.
- [ ] Implement `--run DESIGN --model M --max-cost USD`, `--judge`, `--mark 20` (blind marking in the terminal) and `--report`.
- [ ] **User: go-ahead for a small capped run.** Run 3 questions on both designs, work out the full cost from them, and get a
  go-ahead with that number.
- [ ] Run one agent, then three, on Sonnet 5.6, one question at a time so the times are fair. Judge both.
- [ ] **User:** marks 20 blind. Under 18 matching, fix the judge's prompt and judge everything again.
- [ ] Apply the rule. Run the winner on Haiku 5.5 and Opus 5.6, and pick the live model.
- [ ] Write both decision records and fill in the two TODO budgets in `DESIGN.md`. Report the ranges, even if nothing won.

### Task 4: The live database

**Files:** Create `scripts/build_live_db.py`, `src/relationship_explorer/live.py`, `tests/test_live.py`

**Interfaces (produces):**

```python
LIVE_DB_PATH = PROCESSED_DIR / "live.duckdb"
def build_live(source: Path, target: Path, saved: dict[str, Reply]) -> None
def saved_answers(con) -> dict[str, Reply]   # {} when the table is missing, as in the full database
```

- [x] Write failing tests: every function in `queries.py` returns the same `Result` from both databases; no `text` is left; a
  post with no preference has no `url`; saved replies come back equal; the transcripts and embeddings tables aren't in it.
- [x] Implement: `posts.text` becomes `''`, `thread_id` becomes null, and `videos` and `post_embeddings` stay empty.
- [x] Build it from the real database. Expected: under 60 MB, and the same results from every function.
  Done Dec 25: 37 MB, 302 calls compared with none different. No saved answers yet; Task 5 adds them.

### Task 5: A page that's safe to open to anyone

**Files:** Modify `app.py`, `tests/test_app.py`, `src/relationship_explorer/live.py`, `tests/test_live.py`, `.env.example`

**Interfaces (produces):** settings `LIVE_DB_REPO` (`owner/name`), `LIVE_DB_TOKEN`, `DAILY_QUESTIONS`; and

```python
def fetch_db(repo: str, token: str, target: Path) -> Path   # GitHub contents API, raw media type; whole file or nothing
def may_ask(today: date, visit: int) -> str | None          # None, or the sentence saying why not
```

- [ ] Write failing tests: without `LIVE_DB_REPO` the page works as in week 4; a failed or partial download leaves no file and
  shows one sentence; the 11th question in a visit and the first over `DAILY_QUESTIONS` are refused without a model call; the
  day's count resets the next day; a 400 naming usage limits shows "Live answers are paused" and the saved answers; a saved
  answer opens without a model call.
- [ ] Implement. `ask()` reports a reached limit (a 400 that mentions usage limits, or a 429) as its own problem, apart from other errors.
- [ ] Point Ask at one answering agent plus the research agent, on the model the user picks after the 5 trial answers.
- [ ] Set `DAILY_QUESTIONS` to the monthly limit ($10) divided by 30 and by the measured cost per answer.

### Task 6: Launch

**Files:** Create `scripts/check_public.py`, `tests/test_check_public.py`, `docs/images/`; modify `README.md`, `DESIGN.md`

- [ ] Write `check_public.py REPO_DIR` with a failing test for each thing it finds anywhere in history: key-like strings, a
  `did:plc:` id, a file under `data/processed` or `data/private`, and any saved quote of 30 characters or more.
- [ ] README: what it is, one real answer as an image, the one-vs-three result, extraction scores, how to run it, data credits,
  and what not to trust (no Reddit accuracy score, Reddit claims about one person, thin topics).
- [ ] **User:** makes the Console workspace, its monthly spend limit and key; a private repo for the database with a read-only
  token for that repo only; a Streamlit account. Emails Stanford's HCMST contact about the project.
- [ ] Run `check_public.py` on a fresh clone that includes `refs/pull/*`, and read the old pull requests. Expected: nothing found.
- [ ] From a clean clone, follow the README's setup. Expected: tests pass.
- [ ] **User: go-ahead to publish.** Make the repo public.
- [ ] Deploy on Streamlit Community Cloud with the secrets. On the live page: ask one sample question and one new one, open a
  saved answer, and use Query. Then lower the workspace limit below what's been spent, check the paused message, and restore it.

### Task 7: MCP server (only if there's time)

**Files:** Create `src/relationship_explorer/mcp_server.py`, `tests/test_mcp_server.py`; modify `README.md`, `DESIGN.md`

- [ ] Failing test: it lists exactly the five functions in `agent.TOOLS` other than `answer`, and a bad argument returns an error.
- [ ] Implement over `agent._call`, read-only. Try it from Claude Code, then add setup steps and the reason the project's own
  agents don't go through it.
