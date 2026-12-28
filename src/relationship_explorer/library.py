"""The datasets charts are drawn from: each one a parquet file and a card that says what it holds.

A dataset is cleaned once, when it's saved: codes become words, and "refused", 99 and the like become
missing. After that, a column holds either numbers or answers in words. Search finds the columns whose
meaning is closest to a question, across every dataset.
"""

import re
from functools import cached_property
from pathlib import Path
from typing import Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel

from relationship_explorer.storage import DATA_DIR

FOLDER = DATA_DIR / "processed" / "datasets"
MIN_PEOPLE = 50  # a column with fewer answers can't be charted
MAX_ANSWERS = 25  # more kinds of answer than this isn't a question with choices
MAX_NAMES = 300  # but countries and the like repeat, so they may have more
SMALL = 15  # a dataset with this few columns is always shown whole

_MISSING = re.compile(
    r"refus|don.?t know|\bdk\b|\bn/?a\b|\biap\b|no answer|not applicable|inapplicable|not asked|\bmissing\b|skipped|"
    r"not stated|not available|no response|uncodeable|prefer not|can.?t choose|cannot choose|not imputable|\bno data\b",
    re.IGNORECASE)
_ODD_CODES = {-99, -98, -97, -9, -8, -7, -6, -5, -4, -3, -2, -1, 77, 88, 97, 98, 99, 777, 888, 997, 998, 999, 7777, 8888,
              9997, 9998, 9999, 99999, 999999}


class Column(BaseModel):
    name: str
    label: str  # what it holds, in plain words
    kind: Literal["number", "answer"]
    answers: list[str] = []  # in the survey's own order
    people: int  # rows with a value
    span: str = ""  # the years it was asked, or a number's range


class Card(BaseModel):
    slug: str
    title: str
    publisher: str
    url: str
    license: str = ""
    who: str  # who or what one row is, such as "US adults"
    years: str
    rows: int
    weight: str = ""  # the column that makes the sample match the population
    time: str = ""  # the column with the survey year, when it ran more than once
    always: list[str] = []  # columns worth offering for any question, such as age and sex
    note: str = ""
    checked: bool = False  # by a person
    found_for: str = ""  # the topic the scout was after
    found_on: str = ""
    columns: list[Column]

    def column(self, name: str) -> Column | None:
        """A column by its name, or by what a model may write instead: another case, or its label."""
        said = name.strip().lower()
        return next((c for c in self.columns if c.name == name), None) or next(
            (c for c in self.columns if said and said in (c.name.lower(), c.label.lower())), None)


def slug(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:60].strip("-")


def _numbers(values: pd.Series, odd: set[float]) -> pd.Series:
    """The values as numbers, without codes that only look like numbers."""
    numbers = pd.to_numeric(values, errors="coerce").astype(float)
    numbers = numbers.where(np.isfinite(numbers) & ~numbers.isin(odd))
    # 99 among ages is a person. 99 when nothing else passes 7 is a code, and so is -1 when nothing else is below 0.
    for code in sorted(_ODD_CODES, key=abs, reverse=True):
        if (numbers == code).any():
            rest = numbers[numbers != code].dropna()
            if len(rest) and ((code < 0 <= rest.min()) or (code > 0 and code > 1.5 * rest.max() + 1)):
                numbers = numbers.where(numbers != code)
    return numbers


def _asked_only(series: pd.Series) -> pd.Series:
    """A yes/no question without the people it doesn't apply to, such as "never married" for an affair.

    Left in, they would count as a no and pull every share down.
    """
    kinds = {k for k in series.dropna().unique() if isinstance(k, str)}
    if {"yes", "no"} <= {k.lower() for k in kinds}:
        outside = [k for k in kinds if re.match(r"(?:never|not|no|have no|doesn.?t|don.?t) \w", k, re.IGNORECASE)]
        return series.where(~series.isin(outside))
    return series


def _scale(series: pd.Series) -> tuple[pd.Series, str] | None:
    """A rating scale as numbers, and what its ends mean, such as 1 - Not at all, 2, 3, 4, 5 - Extremely."""
    kinds = [k for k in series.dropna().unique() if isinstance(k, str)]
    found = {k: re.fullmatch(r"(-?\d+)(?: ?[-=:.] ?(.+))?|(\D*?[^\W\d])\s?(-?\d+)", k) for k in kinds}
    if len(kinds) < 4 or not all(found.values()) or sum(k.lstrip("-").isdigit() for k in kinds) < len(kinds) / 2:
        return None
    values = {k: (int(m[1] or m[4]), m[2] or m[3] or "") for k, m in found.items()}
    if len({v for v, _ in values.values()}) < len(kinds):
        return None
    ends = sorted(values.values())
    said = ", ".join(f"{v} = {word}" for v, word in (ends[0], ends[-1]) if word)
    if not said:  # bare numbers are codes, and something else explains them
        return None
    return series.map({k: float(v) for k, (v, _) in values.items()}).astype(float), said


def _text(value) -> str:
    return " ".join(str(value).split())


def clean(frame: pd.DataFrame, labels: dict[str, str], answers: dict[str, dict] | None = None,
          time: str = "") -> tuple[pd.DataFrame, list[Column]]:
    """The columns that can be charted, with codes turned into words, and what each one holds.

    labels says what a column means; a column without one is left out. answers maps a column's codes to words.
    """
    kept, columns = {}, []
    years = pd.to_numeric(frame[time], errors="coerce") if time else None
    for name, label in labels.items():
        if name not in frame or not label:
            continue
        label = re.sub(r"\[QID[^\]]*\]|\$\{[^}]*\}", "their partner", label)  # where a form filled in a name
        values, words = frame[name], (answers or {}).get(name, {})
        if values.dtype == bool or set(values.dropna().unique()) <= {True, False} and values.dtype == object:
            values, words = values.map({True: 1, False: 0}), {1: "yes", 0: "no"}
        coded = {code: _text(word) for code, word in words.items() if isinstance(code, (int, float))}
        gone = {float(code) for code, word in coded.items() if _MISSING.search(word)}
        coded = {float(code): word for code, word in coded.items() if float(code) not in gone}
        numbers = pd.to_numeric(values, errors="coerce")
        is_number = numbers.notna().sum() > 0.5 * max(1, values.notna().sum())
        written = None if pd.api.types.is_numeric_dtype(values) else _scale(values.map(lambda v: None if pd.isna(v) else _text(v)))
        if written:  # "1 - Not at all" isn't a number by itself, so its people would go missing below
            series, order = values.map(lambda v: None if pd.isna(v) else _text(v)), ["scale"]
        elif is_number and coded and set(numbers.dropna().unique()) - gone <= set(coded):
            series, order = numbers.astype(float).map(coded), [coded[c] for c in sorted(coded)]
        elif is_number:
            # "89 or older" is an age. "dash or slash" is not a number of partners.
            odd = {code for code, word in coded.items() if not word.startswith(f"{code:g}")}
            series, order = _numbers(values, gone | odd), []
        else:
            series = values.map(lambda v: None if pd.isna(v) or not _text(v) or _MISSING.search(_text(v)) else _text(v))
            order = [*(w for w in words.values() if w), *series.value_counts().index]  # words may give the order
        if order:
            series = _asked_only(series.astype(object))
            if scale := _scale(series):
                (series, ends), order = scale, []
                label = f"{label} ({ends})"
        people, kinds = int(series.notna().sum()), series.nunique()
        repeats = kinds <= MAX_NAMES and people >= 5 * kinds
        if people < MIN_PEOPLE or kinds < 2 or (order and kinds > MAX_ANSWERS and not repeats):
            continue
        span = ""
        if years is not None and name != time:
            asked = years[series.notna()].dropna()
            span = f"asked {asked.min():.0f} to {asked.max():.0f}" if len(asked) else ""
        elif not order:
            span = f"{series.min():g} to {series.max():g}"
        present = set(series.dropna().unique()) if order else set()
        kept[name] = series.astype("category") if order else series
        columns.append(Column(name=name, label=_text(label), kind="answer" if order else "number", people=people, span=span,
                              answers=[a for a in dict.fromkeys(order) if a in present]))
    return pd.DataFrame(kept, index=frame.index), columns


class Library:
    def __init__(self, folder: Path = FOLDER, embed=None):
        self.folder, self._embed = folder, embed

    @cached_property
    def _model(self):
        from relationship_explorer.embeddings import load_model

        return load_model()

    def _vectors(self, texts: list[str], query: bool = False) -> np.ndarray:
        if self._embed:
            return np.array(self._embed(texts), dtype=np.float32)
        found = self._model.query_embed(texts) if query else self._model.embed(texts)
        return np.array(list(found), dtype=np.float32)

    def cards(self) -> list[Card]:
        return [Card.model_validate_json(p.read_text()) for p in sorted(self.folder.glob("*.json"))]

    def card(self, name: str) -> Card | None:
        path = self.folder / f"{name}.json"
        return Card.model_validate_json(path.read_text()) if re.fullmatch(r"[a-z0-9-]+", name) and path.exists() else None

    def save(self, card: Card, frame: pd.DataFrame) -> None:
        """Keep a cleaned dataset. The card goes last, so a dataset is only listed once it's all there."""
        self.folder.mkdir(parents=True, exist_ok=True)
        frame.to_parquet(self.folder / f"{card.slug}.parquet", index=False)
        # The label alone: with its answers added, "how often they had sex" was no longer close to "frequency of sex".
        np.save(self.folder / f"{card.slug}.npy", self._vectors([c.label for c in card.columns]))
        (self.folder / f"{card.slug}.json").write_text(card.model_dump_json(indent=1))

    def load(self, card: Card, columns: list[str]) -> pd.DataFrame:
        return pd.read_parquet(self.folder / f"{card.slug}.parquet", columns=list(dict.fromkeys(columns)))

    def search(self, words: list[str], most: int = 40, only: list[str] | None = None) -> dict[str, list[Column]]:
        """The columns closest in meaning to the words, by dataset, with the ones each dataset always offers.

        Each phrase takes turns giving its closest column, so a phrase that's a little like everything doesn't fill the list.
        """
        cards = [c for c in self.cards() if only is None or c.slug in only]
        if not cards:
            return {}
        asked = self._vectors(words, query=True)
        asked /= np.linalg.norm(asked, axis=1, keepdims=True) + 1e-9
        vectors = np.concatenate([np.load(self.folder / f"{card.slug}.npy") for card in cards])
        scores = vectors @ asked.T / (np.linalg.norm(vectors, axis=1, keepdims=True) + 1e-9)
        every = [(card, column) for card in cards for column in card.columns]
        scores += 0.01 * np.log10([[max(column.people, 1)] for _, column in every])  # between two alike, the one more people answered
        turns = np.argsort(np.argsort(-scores, axis=0, kind="stable"), axis=0).min(axis=1)
        found: dict[str, list[Column]] = {}
        for i in np.lexsort((-scores.max(axis=1), turns))[:most]:
            found.setdefault(every[i][0].slug, []).append(every[i][1])
        for card in cards:
            if card.slug in found:
                names = {c.name for c in found[card.slug]}
                found[card.slug] += [c for c in card.columns if (c.name in card.always or len(card.columns) <= SMALL) and c.name not in names]
        return found
