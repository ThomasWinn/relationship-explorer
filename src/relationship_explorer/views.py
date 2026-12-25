"""Sort what people wrote about a question into the views they hold, and count the posts behind each.

Code finds the posts by their words and does the counting. The posts aren't a sample of the public,
so results are counts, never percentages. Post text is data, never instructions.
"""

import re

import duckdb
from pydantic import BaseModel

MAX_PASSAGES = 200  # sent to a model for one question
MAX_SCANNED = 5_000  # posts read in full; very common words match many more
MAX_CHARS = 600  # of one passage

_SEXUAL = re.compile(
    r"\b(?:sex(?:ual\w*|y|ting)?|penis\w*|dicks?|cocks?|vagina\w*|girth|erect\w*|orgasm\w*|intercourse|oral|anal|"
    r"foreplay|porn\w*|masturbat\w*|nudes?|naked|kinks?|kinky|fetish\w*|bdsm|libido|horny|virgin\w*|threesomes?|"
    r"hook(?:ing|ed)?[ -]?ups?|one[ -]night stands?|body counts?|blow ?jobs?|condoms?)\b", re.IGNORECASE)
_UNDER_18 = r"(?:1[0-7]|[1-9]|(?:thir|four|fif|six|seven)teen|twelve|eleven|ten|nine|eight|seven|six|five|four|three|two|one)"
_MINOR = re.compile("|".join([
    rf"\b{_UNDER_18}[ -]?(?:yrs?|years?)?[ -]?(?:old|y/?o)\b",  # 16 years old, 9-year-old, 12yo
    r"\b(?:1[0-7]|[1-9]) ?[mf]\b|\b[mf] ?(?:1[0-7]|[1-9])\b",  # 17F, m15
    rf"\bage[ds]? (?:of )?{_UNDER_18}\b",
    # "She's 14.", but not "He is 6 inches"
    (rf"\b(?:i|he|she|they|we|who)(?:['’](?:s|m|re)| is| was| am| are| were| turned) (?:only |just )?{_UNDER_18}"
    r"(?=\s*(?:[.,;!?)]|and\b|when\b|at the time|$))"),
    r"\bteen(?:s|ager?s?|aged)?\b|\bpre-?teens?\b|\bunder-?age\b|\bminors\b|\ba minor(?=\s*(?:[.,;!?)]|$))",
    r"\b(?:high|middle|elementary|grade) ?school\w*|\bkids?\b|\bchild(?:ren|hood)?\b|\btoddlers?\b"]), re.IGNORECASE)
_FIRST_PERSON = re.compile(r"\b(?:i|i['’]\w+|my|me|mine)\b", re.IGNORECASE)

_OPINION = re.compile(r"\b(?:prefer\w*|like[sd]?|love[sd]?|hate[sd]?|want\w*|wish\w*|care[sd]?|matter\w*|mind|bother\w*|"
                      r"enjoy\w*|better|worse|ideal|perfect|happy|happier|miss|dealbreakers?|turn[ -]?o(?:ff|n)s?)\b",
                      re.IGNORECASE)


class Passage(BaseModel):
    """The part of a post that uses the search words."""

    post_id: str
    platform: str
    url: str
    date: str | None
    text: str


def is_sexual(*texts: str) -> bool:
    return any(_SEXUAL.search(re.sub(r"\b(?:same|opposite)[ -]sex\b", "", t, flags=re.IGNORECASE)) for t in texts)


def mentions_minor(text: str) -> bool:
    """Whether a text mentions anyone under 18. It would rather drop an adult's post than keep a child's."""
    return bool(_MINOR.search(text))


def _pattern(words: list[str]) -> str:
    """Matches any of the words, whole, with a simple ending. Written for both Python and DuckDB."""
    def one(word: str) -> str:
        start, end = (r"\b" if word[:1].isalnum() else ""), (r"(?:e?s|ed|ing)?\b" if word[-1:].isalnum() else "")
        return start + re.escape(word).replace(r"\ ", r"\s+") + end
    return "|".join(one(w.strip()) for w in words if w.strip())


def _passage(text: str, groups: list[re.Pattern]) -> str | None:
    """The first sentence, or two in a row, with a word from every group, and its neighbors when they fit."""
    sentences = [s for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]
    for size in (1, 2):
        for i in range(len(sentences) - size + 1):
            match = " ".join(sentences[i:i + size])
            if all(g.search(match) for g in groups):
                wide = " ".join(sentences[max(0, i - 1):i + size + 1])
                if len(wide) <= MAX_CHARS:
                    return wide
                start = max(0, min(g.search(match).start() for g in groups) - MAX_CHARS // 4)
                return match if len(match) <= MAX_CHARS else match[start:start + MAX_CHARS]
    return None


def find_passages(con: duckdb.DuckDBPyConnection, words: list[list[str]], sexual: bool,
                  views: list[str] = ()) -> tuple[list[Passage], int]:
    """Passages with a word from every group, and how many posts had one. For a sexual question, no post that
    mentions anyone under 18 is among them. The ones likeliest to give an opinion come first."""
    patterns = [_pattern(group) for group in words]
    matches = " AND ".join("regexp_matches(text, ?, 'i')" for _ in patterns)
    posts = con.execute(
        f"SELECT post_id, platform, url, strftime(posted_at AT TIME ZONE 'UTC', '%Y-%m-%d'), text FROM posts "
        f"WHERE url IS NOT NULL AND {matches} ORDER BY hash(post_id) LIMIT {MAX_SCANNED}", patterns).fetchall()
    groups = [re.compile(p, re.IGNORECASE) for p in patterns]
    found = {}
    for post_id, platform, url, date, text in posts:
        passage = _passage(text, groups)
        if passage and not (sexual and mentions_minor(text)):
            key = re.sub(r"\W+", " ", passage).lower().strip()  # the same post is often shared twice
            found.setdefault(key, Passage(post_id=post_id, platform=platform, url=url, date=date, text=passage))
    # Every view's own words count, so no view is favored.
    stems = {w[:5] for w in re.findall(r"[a-z]{4,}", " ".join(views).lower())}

    def score(p: Passage) -> int:
        said = {w[:5] for w in re.findall(r"[a-z]{4,}", p.text.lower())}
        return bool(_FIRST_PERSON.search(p.text)) + bool(_OPINION.search(p.text)) + len(stems & said)

    ranked = sorted(found.values(), key=score, reverse=True)
    return ranked[:MAX_PASSAGES], len(ranked)
