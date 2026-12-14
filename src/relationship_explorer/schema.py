"""Preference schema v0: one preference or claim stated in a post."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class Topic(StrEnum):
    HEIGHT = "height"
    AGE = "age"
    INCOME_OR_JOB = "income_or_job"
    FITNESS = "fitness"
    EDUCATION = "education"
    RELIGION = "religion"
    POLITICS = "politics"
    KIDS = "kids"
    LOCATION = "location"
    PERSONALITY = "personality"
    SEX = "sex"
    MONEY = "money"
    CHORES = "chores"
    CHEATING = "cheating"
    OTHER = "other"


class Stance(StrEnum):
    WANTS = "wants"
    AVOIDS = "avoids"
    CLAIMS = "claims"


class Strength(StrEnum):
    MUST_HAVE = "must_have"
    NICE_TO_HAVE = "nice_to_have"


class Preference(BaseModel):
    model_config = ConfigDict(extra="forbid")

    topic: Topic
    stance: Stance
    # Set for wants and avoids; claims usually leave it empty.
    strength: Strength | None = None
    # Only if the speaker states them.
    speaker_gender: str | None = None
    speaker_age: int | None = None
    # The exact text from the post.
    quote: str = Field(min_length=1)
    source_url: HttpUrl
