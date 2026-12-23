"""Fisman and Iyengar's Columbia speed dating experiment, 2002-2004: one row per person per four-minute date.

The CSV keeps 195 columns; speed_dates keeps those about who chose whom, what each person said they
wanted, and whether matches led to dates. Column names follow "Speed Dating Data Key.doc", except
two that are SQL words. See data/README.md.
"""

from pathlib import Path

import pandas as pd

_RATINGS = ["attr", "sinc", "intel", "fun", "amb", "shar"]  # attractive, sincere, intelligent, fun, ambitious, shared interests

SOURCE_COLUMNS = [
    "iid", "pid", "wave", "gender", "round", "dec", "dec_o", "match", "int_corr", "samerace",
    "age", "age_o", "race", "race_o", "imprace", "imprelig", "field_cd", "career_c", "income",
    "goal", "date", "go_out",
    *_RATINGS, "like", "prob",  # this person's ratings of the partner, on the night
    *[f"{r}1_1" for r in _RATINGS],  # what they look for, before the event
    *[f"{r}4_1" for r in _RATINGS],  # what they think their own sex looks for
    *[f"{r}2_1" for r in _RATINGS],  # what they think the other sex looks for
    *[f"{r}7_2" for r in _RATINGS],  # the day after: what actually drove their decisions
    "you_call", "them_cal", "date_3", "numdat_3",  # 3-4 weeks later: calls and dates with matches
]
RENAMED = {"like": "liking", "date": "date_freq"}
_YES_NO = ["dec", "dec_o", "match", "samerace", "date_3"]  # 1 yes, 0 no (date_3 too, though the key says 1/2)


def read(path: Path) -> pd.DataFrame:
    """The kept columns, named as in speed_dates. The file is Mac Roman, with thousands separators."""
    df = pd.read_csv(path, encoding="mac_roman", thousands=",", usecols=SOURCE_COLUMNS)
    df["gender"] = df["gender"].map({0: "woman", 1: "man"})
    for column in _YES_NO:
        df[column] = df[column].astype("boolean")
    return df.rename(columns=RENAMED)
