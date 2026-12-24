"""Schemas: raw posts and videos as collected, and preferences (v1) extracted from them."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator


class Platform(StrEnum):
    YOUTUBE = "youtube"
    BLUESKY = "bluesky"
    REDDIT = "reddit"


class Post(BaseModel):
    """One YouTube comment, Bluesky post or Reddit post. No author names or handles."""

    model_config = ConfigDict(extra="forbid")

    # "<platform>:<native id>", so ids stay stable when the table is rebuilt.
    post_id: str
    platform: Platform
    # YouTube: the video id. Bluesky: the uri of the thread's root post.
    thread_id: str | None = None
    # YouTube: the video's channel. Reddit: the subreddit.
    channel: str | None = None
    url: HttpUrl | None = None
    text: str = Field(min_length=1)
    posted_at: datetime | None = None
    fetched_at: datetime

    @model_validator(mode="after")
    def _id_names_platform(self) -> "Post":
        if not self.post_id.startswith(f"{self.platform.value}:"):
            raise ValueError(f"post_id must start with '{self.platform.value}:'")
        return self


class VideoKind(StrEnum):
    REACTION = "reaction"  # from one of the reaction channels
    SEARCH = "search"  # found by a YouTube search query


class Video(BaseModel):
    model_config = ConfigDict(extra="forbid")

    video_id: str
    channel: str
    kind: VideoKind
    title: str
    description: str
    published_at: datetime
    duration_s: int
    url: HttpUrl
    fetched_at: datetime


class Role(StrEnum):
    """Who is speaking in a video transcript segment."""

    CREATOR = "creator"  # the channel's own host
    CLIP = "clip"  # anyone else: a person in a clip being reacted to, a street interviewee, a guest


class Topic(StrEnum):
    HEIGHT = "height"
    AGE = "age"
    LOOKS = "looks"
    FITNESS = "fitness"
    RACE_OR_ETHNICITY = "race_or_ethnicity"
    INCOME_OR_JOB = "income_or_job"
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
    WANTS = "wants"  # the speaker's own preference, said positively: "he has to be tall"
    AVOIDS = "avoids"  # said negatively: "no short guys"
    INDIFFERENT = "indifferent"  # "height doesn't matter to me"
    CLAIMS = "claims"  # about what other people want or do: "women only date tall guys"


class About(StrEnum):
    """Whose wants or behavior a claim describes. Tagged after extraction, by about.py."""

    WOMEN = "women"
    MEN = "men"
    PEOPLE = "people"  # both, everyone, or a group not set apart by gender
    ONE_PERSON = "one_person"  # one particular person: an ex, the woman in the video
    UNCLEAR = "unclear"


class Gender(StrEnum):
    WOMAN = "woman"
    MAN = "man"
    NONBINARY = "nonbinary"


class ExtractedPreference(BaseModel):
    """One preference or claim a model pulls out of a post."""

    model_config = ConfigDict(extra="forbid")

    topic: Topic
    stance: Stance
    # Wants and avoids: true for a deal-breaker ("I won't date a guy under 6ft"),
    # false for a softer wish ("taller is a bonus"). None for indifferent and claims.
    dealbreaker: bool | None = None
    # Only if the speaker states them ("as a 28F..."), never guessed.
    speaker_gender: Gender | None = None
    speaker_age: int | None = Field(default=None, ge=13, le=100)
    # The exact words from the post.
    quote: str = Field(min_length=1)

    @model_validator(mode="after")
    def _only_wants_and_avoids_have_dealbreaker(self) -> "ExtractedPreference":
        if self.stance in (Stance.INDIFFERENT, Stance.CLAIMS):
            self.dealbreaker = None
        return self


class Preference(ExtractedPreference):
    """A stored preference: what was extracted, from which post, by which model and prompt."""

    post_id: str
    model: str
    prompt_version: str
    source_url: HttpUrl
