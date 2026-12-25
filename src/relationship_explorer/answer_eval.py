"""The questions that compare one agent with three, and the answer key they are scored against.

A key names a function call and the one number to read from its result, so the right answer is
computed from the database rather than typed in. Print the filled key with:
uv run python -m relationship_explorer.answer_eval
"""

from pathlib import Path
from typing import Literal

import duckdb
from pydantic import BaseModel, ConfigDict

from relationship_explorer import agent, queries

QUESTIONS_PATH = Path("evals/answers/questions.jsonl")


class Key(BaseModel):
    """One number: the row of a function's result whose values match `row`, and the column to read."""

    model_config = ConfigDict(extra="forbid")

    function: str
    args: dict
    row: dict
    column: str
    percent: bool = False


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    question: str
    kind: Literal["say", "do", "compare", "both", "cannot"]
    keys: list[Key]  # empty only for "cannot"
    correct: str  # a right answer, with {0}, {1} where each key's number goes


def load_questions(path: Path = QUESTIONS_PATH) -> list[Question]:
    return [Question.model_validate_json(line) for line in path.read_text().splitlines()]


def _number(key: Key, con: duckdb.DuckDBPyConnection) -> str:
    result = agent._call(con, key.function, key.args)  # so a key can only use what the agents have
    rows = [r for r in result.rows if all(r.get(k) == v for k, v in key.row.items())]
    if len(rows) != 1:
        raise ValueError(f"{len(rows)} rows match {key.row}")
    value = rows[0].get(key.column)
    if value is None:
        raise ValueError(f"no {key.column} in {rows[0]}")
    if key.percent:
        return f"{100 * value:.0f}%"
    return f"{value:,}" if isinstance(value, int) else f"{value:.2f}"


def fill(question: Question, con: duckdb.DuckDBPyConnection) -> str:
    """The right answer, with every number read from the database."""
    try:
        return question.correct.format(*(_number(key, con) for key in question.keys))
    except (ValueError, TypeError) as err:
        raise ValueError(f"{question.id}: {err}") from err


if __name__ == "__main__":
    print("| | Question | Right answer |\n|---|---|---|")
    with queries.open_db() as con:
        for q in load_questions():
            print(f"| {q.id} | {q.question} | {fill(q, con)} |")
