# Week 6, part 3: the chart skill

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Turn checked findings into up to 5 charts a model designs and code fills in, so no chart can show a number its source doesn't say.

**Architecture:** `skills/charts/SKILL.md` teaches the model to design. `charts.py` sends it the findings, checks each design, fills in the data, and draws plain bars when a design fails twice. The agent and the page don't change until part 4.

**Tech Stack:** Vega-Lite, checked with Altair 6.4 (already installed with Streamlit). No new packages.

**Spec:** [the week 6 design](../specs/2026-12-26-week-6-research-and-charts-design.md), "The chart skill".

## Global Constraints

- The model never writes a value. It names findings by id (`r1f3`), and code fills in every number.
- Rejected: its own data, links, images, formulas, fields that don't exist, colors outside the palette, an invalid design.
- Every number in a title or label must be in the findings it uses.
- One retry, then plain bars. A chart that fails never stops an answer.
- Bars, rulers and curves for bodies, never drawings of anatomy.
- Palette: blue `#257de0`, orange `#f47230`, aqua `#00b894`, gray `#8a8a8a`, written by name.

## Review Focus

- **Two units in one chart** (percent beside inches): rejected. Task 1.
- **A bar axis that doesn't start at 0,** which exaggerates a gap: rejected. Task 1.
- **A number typed as text** instead of coming from the data: rejected. Task 1.
- **A standard error used as a spread** (5.0, SD .1) gives a needle, not a curve: rejected. Task 1.
- **A finding id that doesn't exist:** that design is redone, and the others still show. Task 2.

---

### Task 1: Check and fill in a design

**Files:** create `src/relationship_explorer/charts.py`, `tests/test_charts.py`

**Produces:**

```python
class Row(BaseModel):     id: str; label: str; group: str
class Design(BaseModel):  title: str; subtitle: str; shape: Literal["values", "curve", "people"]; rows: list[Row]; spec: str
class Chart(BaseModel):   title: str; subtitle: str; spec: dict; findings: list[Finding]; note: str; plain: bool

def fill(design: Design, findings: dict[str, Finding]) -> Chart     # raises ValueError saying what to fix
def plain_bars(design_or_none, findings) -> Chart
def source_line(finding: Finding) -> str
```

`spec` is Vega-Lite as JSON text, without data. The fields each shape gives:

| Shape | One row is | Fields |
|---|---|---|
| `values` | a finding | `label`, `group`, `value`, `text` |
| `curve` | a point on the curve of the first finding, which needs an SD, or a mark for each finding | `kind` (curve or mark), `x`, `height`, `side`, `label`, `text` |
| `people` | a person, for one finding such as 45 of 50 or 85% | `column`, `row`, `label` |

- [x] **Step 1: Failing tests,** one for each constraint and Review Focus line above, and one per shape checking the filled values.
- [x] **Step 2:** they fail. **Step 3:** implement. **Step 4:** they pass. **Step 5:** commit.

### Task 2: The skill and the drawing step

**Files:** create `skills/charts/SKILL.md`; modify `charts.py`, `tests/test_charts.py`

**Produces:** `draw(question: str, findings: dict[str, Finding], model=None) -> tuple[list[Chart], float]`

- [x] **Step 1: Failing tests:** every example in the skill passes `fill`; a rejected design is sent back once with the reason, and good ones aren't redrawn; a second failure gives plain bars; a model that's down gives plain bars, one chart per unit; no findings means no call; 5 charts at most.
- [x] **Step 2:** they fail. **Step 3:** implement. **Step 4:** they pass. **Step 5:** commit.

### Task 3: Try it on Qwen

- [x] **Step 1:** Draw the size, partner's past, separate beds and prenup findings from part 1. Done when every design draws or falls back.
- [x] **Step 2:** Look at every chart, at desktop and phone widths, and fix what's wrong. Record the results here. Commit.

## Results (Dec 26, on Qwen, free)

Four questions, 11 charts, no design had to fall back to plain bars. One question takes 12 to 17 seconds. I looked at every
chart at desktop and phone widths, and at the skill's five forms.

What changed from the plan:

- A design picks a `form` (bars, pairs, dots, curve or people) instead of a `shape`, and `spec` is optional. Qwen wrote "..."
  when it had to pack a whole Vega-Lite design into one text field. The skill's own example is the drawing when `spec` is empty.
- The model lists its `points`, with their numbers, before it designs. The format asks for up to 3 charts, by how many findings
  there are. Without that, Qwen stopped at 1.
- Code refuses a label that gives men a number about women, or the other way round. Qwen once labeled women's preferred length
  as men's ideal.
- Code turns pairs with nothing to pair into bars, turns dots into bars when the values are within 10% (zoomed in, a small gap
  looks big), leaves out a chart that shows nothing new, wraps long names and keeps room for the value after each bar.

What code can't catch, all from Qwen:

- A title that says the opposite of its numbers. Titles such as "Prenup couples see divorce as less likely" were backwards
  in 5 of the 8 tries that charted 40% against 53% "not at all likely" to divorce. The final run got it right.
- Things that don't compare in one chart: 3% of all Americans in 2010 beside 47% of engaged or married millennials in 2023, and
  "41% sleep apart monthly" beside "of those, 41% always do".
- A title that compares when the chart has one bar: "Gen Z is more likely to say it matters".

Check these first in the paid trial with Sonnet. If they show up there too, the stronger checker moves up.

The separate beds search missed the US survey (31%) that part 1 found, so all three charts came from one clinic's sleep apnea
patients. Part 4 has to say when no finding answers the question directly.
