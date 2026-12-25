# Week 6, part 3: the chart skill

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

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

- [ ] **Step 1: Failing tests,** one for each constraint and Review Focus line above, and one per shape checking the filled values.
- [ ] **Step 2:** they fail. **Step 3:** implement. **Step 4:** they pass. **Step 5:** commit.

### Task 2: The skill and the drawing step

**Files:** create `skills/charts/SKILL.md`; modify `charts.py`, `tests/test_charts.py`

**Produces:** `draw(question: str, findings: dict[str, Finding], model=None) -> tuple[list[Chart], float]`

- [ ] **Step 1: Failing tests:** every example in the skill passes `fill`; a rejected design is sent back once with the reason, and good ones aren't redrawn; a second failure gives plain bars; a model that's down gives plain bars, one chart per unit; no findings means no call; 5 charts at most.
- [ ] **Step 2:** they fail. **Step 3:** implement. **Step 4:** they pass. **Step 5:** commit.

### Task 3: Try it on Qwen

- [ ] **Step 1:** Draw the size, partner's past, separate beds and prenup findings from part 1. Done when every design draws or falls back.
- [ ] **Step 2:** Look at every chart, at desktop and phone widths, and fix what's wrong. Record the results here. Commit.
