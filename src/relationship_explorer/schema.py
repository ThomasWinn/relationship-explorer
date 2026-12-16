"""Schemas: raw posts and videos as collected, and preference v0 extracted from them."""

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
