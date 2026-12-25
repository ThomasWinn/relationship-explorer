"""Build the datasets the library starts with: couples, speed daters and the General Social Survey.

    uv run python scripts/build_library.py            # all three
    uv run python scripts/build_library.py couples    # one of them

The first two come from explorer.duckdb. The General Social Survey is downloaded once (48 MB) to data/raw/gss/.
"""

import io
import re
import sys
import zipfile

import httpx
import pandas as pd
import pyreadstat

from relationship_explorer.library import Card, Library, clean
from relationship_explorer.queries import open_db
from relationship_explorer.storage import RAW_DIR

GSS_URL = "https://gss.norc.org/content/dam/gss/get-the-data/documents/stata/GSS_stata.zip"
# In the 2024 release (r3a), about 400 people who said "not at all" in 2012 are marked as not asked.
GSS_BROKEN = [("sexfreq", 2012)]
GSS_CHUNK = 500  # columns read at a time, since all 6,943 at once would fill the memory
# The survey's own labels are short and easy to misread: "Sex with person other than spouse" is an opinion, not an act.
GSS_LABELS = {
    "evstray": "Ever cheated: had sex with someone other than their husband or wife while married (affair, infidelity)",
    "xmarsex": "Opinion: is it wrong for a married person to have sex with someone else (cheating, affairs)",
    "premarsx": "Opinion: is sex before marriage wrong", "homosex": "Opinion: is sex between two adults of the same sex wrong (being gay)",
    "teensex": "Opinion: is sex before marriage wrong for teens aged 14 to 16", "sexfreq": "How often they had sex in the past year",
    "partners": "Number of sex partners in the past year", "partnrs5": "Number of sex partners in the past 5 years",
    "numwomen": "Number of women they have had sex with since age 18 (body count)",
    "nummen": "Number of men they have had sex with since age 18 (body count)",
    "matesex": "Whether any sex partner in the past year was their husband, wife or regular partner",
    "acqntsex": "Had sex with an acquaintance in the past year (not a regular partner)",
    "pikupsex": "Had sex with a casual date or pickup in the past year (hookup, one-night stand)",
    "evpaidsx": "Ever paid for sex or been paid for it since age 18", "condom": "Used a condom the last time they had sex",
    "xmovie": "Watched an x-rated movie in the past year (porn)", "pornlaw": "Opinion: what the law on pornography should be",
    "hapmar": "How happy their marriage is", "hapcohab": "How happy they are with the partner they live with", "happy": "How happy they are in general",
    "life": "Whether they find life exciting, routine or dull", "marital": "Marital status", "marcohab": "Married, living with a partner, or neither",
    "posslq": "Whether they have a husband, wife or steady partner, and live together (single or not)",
    "divorce": "Ever divorced or separated (asked of people who are married or widowed)", "agewed": "Age when they first married",
    "cohabit": "Lived with their husband or wife before marriage", "divlaw": "Opinion: should divorce be easier or harder to get",
    "divbest": "Opinion: divorce is usually the best answer when a couple can't fix their problems",
    "chldidel": "Ideal number of children for a family", "childs": "Number of children they have had", "agekdbrn": "Age when their first child was born",
    "fefam": "Opinion: it's better if the man earns the money and the woman takes care of the home",
    "fechld": "Opinion: a working mother can be as close to her children as one who doesn't work",
    "fepresch": "Opinion: small children suffer if their mother works",
    "cohabok": "Opinion: it's all right for a couple to live together without planning to marry",
    "marlegit": "Opinion: people who want children should get married",
    "marfree": "Opinion: personal freedom matters more than the companionship of marriage",
    "sexornt": "Sexual orientation", "sexsex": "Whether their sex partners in the past year were men, women or both",
    "sexsex5": "Whether their sex partners in the past 5 years were men, women or both",
    "hhwkfair": "How fairly housework is shared with their husband or wife", "romance": "Has a main romantic partner now",
    "livewith": "Lives with their main romantic partner", "haprom": "How happy their romantic relationship is",
}

COUPLES = {
    "year_met": "Year the couple met", "years_together": "Years together", "age": "Age", "gender": "Gender",
    "partner_age": "Partner's age", "partner_gender": "Partner's gender", "partnership": "Relationship status",
    "same_sex_couple": "Same-sex couple", "education": "Education", "household_income": "Household income",
    "race_ethnicity": "Race or ethnicity", "sexual_identity": "Sexual identity", "party_id": "Political party",
    "religious_attendance": "How often they go to religious services", "lives_with_partner": "Lives with their partner",
    "met_online": "Met online", "met_through_friends": "Met through friends", "met_through_family": "Met through family",
    "met_through_work": "Met through work", "met_at_bar_or_restaurant": "Met at a bar or restaurant",
    "met_in_school": "Met in school", "met_in_college": "Met in college", "met_through_church": "Met through church",
    "met_online_how": "How they met online, such as a dating site or social media",
    "relationship_quality": "How good the relationship is", "sex_frequency": "How often they have sex with their partner",
    "earner": "Who earns more, the man or the woman (straight couples)",
    "dated_others_past_year": "Met someone new for dating, romance or sex in the past year",
    "used_app_past_year": "Used a dating app in the past year (asked of people who dated)",
    "app_most_used": "Dating app used most", "age_gap": "Age gap in years, his age minus hers (straight couples)",
}
ORDER = {
    "relationship_quality": ["Excellent", "Good", "Fair", "Poor", "Very Poor"],
    "sex_frequency": ["Once a day or more", "3 to 6 times a week", "Once or twice a week", "2 to 3 times a month",
                      "Once a month or less"],
    "earner": ["The man earns more", "About the same", "The woman earns more"],
}
PEOPLE = {"gender": {"man": "Men", "woman": "Women"}, "partner_gender": {"man": "Men", "woman": "Women"}}

DATERS = {
    "gender": "Gender", "age": "Age", "looks": "Looks, as rated by their dates (1 to 10)",
    "fun": "How fun their dates found them (1 to 10)", "smart": "How intelligent their dates found them (1 to 10)",
    "sincere": "How sincere their dates found them (1 to 10)", "ambitious": "How ambitious their dates found them (1 to 10)",
    "yes_received": "Dates who said yes to them (%)", "yes_given": "Dates they said yes to (%)",
    "matches": "Dates where both said yes (%)", "looks_given": "Average looks rating they gave their dates (1 to 10)",
}


def couples(con) -> tuple[Card, pd.DataFrame]:
    frame = con.execute("""SELECT *,
        CASE WHEN same_sex_couple OR who_earned_more IS NULL OR who_earned_more = 'Refused' THEN NULL
             WHEN who_earned_more LIKE 'We earned%' THEN 'About the same'
             WHEN (who_earned_more = 'I earned more' OR who_earned_more LIKE '%not working%') = (gender = 'man')
             THEN 'The man earns more' ELSE 'The woman earns more' END AS earner,
        CASE WHEN same_sex_couple THEN NULL WHEN gender = 'man' THEN age - partner_age ELSE partner_age - age END AS age_gap
        FROM couples""").df().replace(PEOPLE)
    cleaned, columns = clean(frame, COUPLES | {"weight": "Weight"}, {k: {a: a for a in v} for k, v in ORDER.items()})
    return Card(slug="how-couples-meet", title="How Couples Meet and Stay Together", publisher="Stanford University",
                url="https://data.stanford.edu/hcmst2017", license="Free to share with credit",
                who="one US adult, about their current or last relationship", years="surveyed in 2017", rows=len(frame), weight="weight",
                always=["year_met", "years_together", "age", "gender"], checked=True, columns=columns,
                note="Couples who met long ago are only here if they were still together or it was their last relationship."), cleaned


def daters(con) -> tuple[Card, pd.DataFrame]:
    frame = con.execute("""
        WITH got AS (SELECT pid AS iid, avg(attr) looks, avg(fun) fun, avg(intel) smart, avg(sinc) sincere, avg(amb) ambitious,
                            100 * avg(dec::INT) yes_received, count(*) n FROM speed_dates WHERE pid IS NOT NULL GROUP BY pid),
             gave AS (SELECT iid, any_value(gender) gender, any_value(age) age, 100 * avg(dec::INT) yes_given,
                             100 * avg(match::INT) matches, avg(attr) looks_given FROM speed_dates GROUP BY iid)
        SELECT * FROM got JOIN gave USING (iid) WHERE n >= 5""").df().replace(PEOPLE)
    cleaned, columns = clean(frame, DATERS)
    return Card(slug="speed-daters", title="Speed dating experiment", publisher="Columbia University",
                url="https://doi.org/10.1162/qjec.2006.121.2.673", who="one speed dater, a graduate student in New York",
                years="2002 to 2004", rows=len(frame), always=["gender"], checked=True, columns=columns), cleaned


def _plain(label: str) -> str:
    """The survey writes R for the person answering."""
    label = re.sub(r"\bR['’]s\b|\bRs\b", "respondent's", label or "")
    label = re.sub(r"\b[Rr]espondents (sex|age)\b", r"Respondent's \1", re.sub(r"\bR\b", "the respondent", label))
    return label[:1].upper() + label[1:]


def gss() -> tuple[Card, pd.DataFrame]:
    [*_, path] = [None, *sorted((RAW_DIR / "gss").glob("gss7224*.dta"))]
    if not path:
        print("Downloading the General Social Survey (48 MB)", flush=True)
        reply = httpx.get(GSS_URL, timeout=300, follow_redirects=True).raise_for_status()
        with zipfile.ZipFile(io.BytesIO(reply.content)) as packed:
            [name] = [n for n in packed.namelist() if n.endswith(".dta")]
            path = RAW_DIR / "gss" / name.rsplit("/", 1)[-1]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(packed.read(name))
    _, meta = pyreadstat.read_dta(path, metadataonly=True, encoding="LATIN1")
    labels = {n: _plain(meta.column_names_to_labels.get(n) or "") for n in meta.column_names if n not in ("id", "wtssps")}
    labels |= {"year": "Survey year", "age": "Age", "sex": "Sex"} | GSS_LABELS
    words = meta.variable_value_labels | {"sex": {1: "Men", 2: "Women"}}
    names, frames, columns = list(labels), [], []
    for start in range(0, len(names), GSS_CHUNK):
        some = [n for n in names[start:start + GSS_CHUNK] if n != "year"]
        frame, _ = pyreadstat.read_dta(path, usecols=["year", *some], encoding="LATIN1")
        for name, year in GSS_BROKEN:
            if name in frame:
                frame.loc[frame["year"] == year, name] = None
        part, found = clean(frame, {n: labels[n] for n in (["year", *some] if start == 0 else some)}, words, time="year")
        frames.append(part)
        columns += found
        print(f"{start + len(some):,} of {len(names):,} columns read", flush=True)
    weight, _ = pyreadstat.read_dta(path, usecols=["wtssps"], encoding="LATIN1")
    frame = pd.concat([*frames, weight], axis=1)
    return Card(slug="general-social-survey", title="General Social Survey", publisher="NORC at the University of Chicago",
                url="https://gss.norc.org", license="Free to use with credit", who="one US adult", years="1972 to 2024", rows=len(frame),
                weight="wtssps", time="year", always=["year", "age", "sex", "marital"], checked=True, columns=columns,
                note="Since 2021 most people answer online instead of face to face, which can shift answers a little."), frame


if __name__ == "__main__":
    wanted = sys.argv[1:] or ["couples", "daters", "gss"]
    library = Library()
    for name in wanted:
        card, frame = gss() if name == "gss" else {"couples": couples, "daters": daters}[name](open_db())
        library.save(card, frame)
        print(f"{card.title}: {card.rows:,} rows, {len(card.columns):,} columns", flush=True)
