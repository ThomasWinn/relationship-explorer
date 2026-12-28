"""Word checks that keep people under 18 out of anything about sex. No topic is off limits for adults."""

import re

_SEXUAL = re.compile(
    r"\b(?:sex(?:ual\w*|y|ting)?|penis\w*|dicks?|cocks?|vagina\w*|girth|erect\w*|orgasm\w*|intercourse|oral|anal|"
    r"foreplay|porn\w*|masturbat\w*|nudes?|naked|kinks?|kinky|fetish\w*|bdsm|libido|horny|virgin\w*|threesomes?|"
    r"hook(?:ing|ed)?[ -]?ups?|one[ -]night stands?|body counts?|blow ?jobs?|condoms?)\b", re.IGNORECASE)
_UNDER_18 = r"(?:1[0-7]|[1-9]|(?:thir|four|fif|six|seven)teen|twelve|eleven|ten|nine|eight|seven|six|five|four|three|two|one)"
_MINOR = re.compile("|".join([
    rf"\b{_UNDER_18}[ -]?(?:yrs?|years?)?[ -]?(?:olds?|y/?os?)\b",  # 16 years old, 9-year-olds, 12yo
    r"\b(?:1[0-7]|[1-9]) ?[mf]\b|\b[mf] ?(?:1[0-7]|[1-9])\b",  # 17F, m15
    rf"\bage[ds]? (?:of )?{_UNDER_18}\b",
    # "She's 14.", but not "He is 6 inches"
    (rf"\b(?:i|he|she|they|we|who)(?:['’](?:s|m|re)| is| was| am| are| were| turned) (?:only |just )?{_UNDER_18}"
    r"(?=\s*(?:[.,;!?)]|and\b|when\b|at the time|$))"),
    r"\bteen(?:s|ager?s?|aged)?\b|\bpre-?teens?\b|\bunder-?age\b|\bminors\b|\ba minor(?=\s*(?:[.,;!?)]|$))",
    r"\b(?:high|middle|elementary|grade) ?school\w*|\bkids?\b|\bchild(?:ren|hood)?\b|\btoddlers?\b"]), re.IGNORECASE)
_CHILD = r"(?:kids?|child(?:ren)?|toddlers?)\b"
_KIDS = rf"{_CHILD}(?! (?:who|that|have|has|had|are|were|aged?|watch\w*|\w+ing)\b)"
_PARENTS = re.compile("|".join([  # adults who have, or want, children
    (r"\b(?:couples|parents|people|women|men|moms|dads|mothers|fathers|wives|husbands|marriages|families|those|someone) with(?:out)? "
     rf"(?:\w+ )?{_CHILD}(?! (?:who|that|aged?)\b)"),
    rf"\b(?:have|having|had|want|wants|wanting|raising) (?:(?:a|an|any|no|more|another|their|your|first|two|three|young|small) ){{0,2}}{_KIDS}",
    rf"\bnumber of (?:\w+ )?{_KIDS}", rf"\bhow many (?:\w+ ){{0,2}}{_KIDS}(?= do(?:es)? (?:you|they|the respondent)\b)",
    r"\bhousehold members (?:less than )?\d+(?: thru \d+)? yrs old\b",
    r"\b(?:first|1st|last) child (?:was |is )?born\b", r"\bhigh[ -]school (?:degree|diploma|education|graduates?)\b"]), re.IGNORECASE)


def is_sexual(*texts: str) -> bool:
    return any(_SEXUAL.search(re.sub(r"\b(?:same|opposite)[ -]sex\b", "", t, flags=re.IGNORECASE)) for t in texts)


def mentions_minor(text: str) -> bool:
    """Whether a text mentions anyone under 18. It would rather drop an adult's post than keep a child's."""
    return bool(_MINOR.search(text))


def about_minors(text: str) -> bool:
    """Whether a question or a label is about people under 18, and not about adults who have children. Posts get
    the stricter mentions_minor."""
    return mentions_minor(_PARENTS.sub(" ", text))
