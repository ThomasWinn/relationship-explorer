"""How Couples Meet and Stay Together, 2017-2022 (Stanford): one row per person surveyed in 2017.

The 2017 survey (variables w1_*) asked about each person's partner, or their last partner if single;
the 2020 and 2022 follow-ups (w2_*, w3_*) say whether that relationship lasted. See data/README.md.
"""

import warnings
from pathlib import Path

import pandas as pd

# couples column: HCMST variable. Partner questions are about the last partner for people single in 2017.
NUMBERS = {
    "caseid": "caseid_new",
    "weight": "w1_weight_combo",
    "age": "w1_ppage",
    "partner_age": "w1_q9",
    "year_met": "w1_q21a_year",
    "year_together": "w1_q21b_year",
    "year_married": "w1_q21d_year",
    "years_together": "w1_relate_duration_in2017_years",
}
GENDERS = {"gender": "w1_ppgender", "partner_gender": "w1_q4"}
LABELS = {  # kept as the file's own value labels, "Refused" included
    "partnership": "w1_partnership_status",
    "education": "w1_ppeduc",
    "race_ethnicity": "w1_ppethm",
    "household_income": "w1_ppincimp",
    "sexual_identity": "w1_identity_all_modified",
    "party_id": "w1_partyid7",
    "religious_attendance": "w1_ppp20072",
    "partner_race": "w1_q6b",
    "partner_education": "w1_q10",
    "partner_party_id": "w1_q12",
    "who_earned_more": "w1_q23",
    "met_online_how": "w1_q32",
    "relationship_quality": "w1_q34",
    "sex_frequency": "w1_sex_frequency",
    "app_most_used": "w1_q40",
    "status_2020": "w2_section",
    "relationship_end_2020": "w2_relationship_end",
    "status_2022": "w3_section",
    "relationship_end_2022": "w3_relationship_end_combo",
}
FLAGS = {  # yes/no questions: "Yes..." true, "No..." false, a refusal null
    "same_sex_couple": "w1_same_sex_couple",
    "lives_with_partner": "w1_q19",
    "met_online": "w1_q24_met_online",
    "met_through_friends": "w1_q24_met_through_friend",
    "met_through_family": "w1_q24_met_through_family",
    "met_through_work": "w1_q24_met_as_through_cowork",
    "met_at_bar_or_restaurant": "w1_q24_bar_restaurant",
    "met_in_school": "w1_q24_school",
    "met_in_college": "w1_q24_college",
    "met_through_church": "w1_q24_church",
    "dated_others_past_year": "w1_otherdate_all",
    "used_app_past_year": "w1_otherdate_app_all",
    "surveyed_2020": "w2_surveyed",
    "surveyed_2022": "w3_surveyed",
}


def _label(value) -> str | None:
    """A value label as text. Codes with no label (-1 for a refusal) are null. Stata wrote the labels in
    Windows-1252, which pandas reads as Latin-1, so "Bachelor’s" comes back with a control character."""
    if not isinstance(value, str):
        return None
    try:
        value = value.encode("latin-1").decode("cp1252")
    except UnicodeError:  # already decoded correctly
        pass
    return value.strip()


def _flag(label) -> bool | None:
    if not isinstance(label, str):  # not asked, or no label
        return None
    label = label.lower()
    if label.startswith(("yes", "same_sex_couple")):
        return True
    if label.startswith("no"):  # also "NOT same-sex souple", the file's own spelling
        return False
    return None


def _gender(label) -> str | None:
    if not isinstance(label, str):
        return None
    for word, gender in (("Female", "woman"), ("Male", "man"), ("Other", "other")):
        if word in label:
            return gender
    return None  # refused


def read(path: Path) -> pd.DataFrame:
    """The kept columns, named as in couples."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UnicodeWarning)  # the Latin-1 fallback, fixed in _label
        labeled = pd.read_stata(path, columns=[*GENDERS.values(), *LABELS.values(), *FLAGS.values()])
        codes = pd.read_stata(path, columns=list(NUMBERS.values()), convert_categoricals=False)

    df = pd.DataFrame(index=labeled.index)
    for name, var in NUMBERS.items():
        df[name] = codes[var].where(codes[var] >= 0)  # negative numbers are refusals
    for name, var in GENDERS.items():
        df[name] = labeled[var].astype(object).map(_label).map(_gender)
    for name, var in LABELS.items():
        df[name] = labeled[var].astype(object).map(_label)
    for name, var in FLAGS.items():
        df[name] = labeled[var].astype(object).map(_label).map(_flag).astype("boolean")
    return df
