"""Input validation. *In = create, *Patch = partial update."""
from datetime import date, datetime
from typing import Annotated, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Body = Annotated[str, StringConstraints(max_length=100_000)]
Color = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")]
Url = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000, pattern=r"^https?://\S+$")]
Repeat = Literal["none", "daily", "weekly", "monthly"]
Kind = Literal["task", "note", "goal", "link"]


class In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Patch(In):
    """Fields may be omitted, but only the ones listed in `nullable` may be set to null."""
    nullable: ClassVar[tuple] = ()

    @model_validator(mode="before")
    @classmethod
    def no_forbidden_nulls(cls, data):
        if isinstance(data, dict):
            for key, value in data.items():
                if value is None and key not in cls.nullable:
                    raise ValueError(f"{key} cannot be null")
        return data


class CollectionIn(In):
    kind: Kind
    name: Name
    color: Color = "#6366f1"


class CollectionPatch(Patch):
    name: Name | None = None
    color: Color | None = None


class TaskIn(In):
    title: Title
    description: Body = ""
    done: bool = False
    priority: int = Field(2, ge=1, le=3)
    due_date: date | None = None
    repeat: Repeat = "none"
    collection_id: int | None = None


class TaskPatch(Patch):
    nullable: ClassVar[tuple] = ("due_date", "collection_id")
    title: Title | None = None
    description: Body | None = None
    done: bool | None = None
    priority: int | None = Field(None, ge=1, le=3)
    due_date: date | None = None
    repeat: Repeat | None = None
    collection_id: int | None = None


class NoteIn(In):
    title: Title
    content: Body = ""
    tags: str = Field("", max_length=300)
    pinned: bool = False
    archived: bool = False
    collection_id: int | None = None


class NotePatch(Patch):
    nullable: ClassVar[tuple] = ("collection_id",)
    title: Title | None = None
    content: Body | None = None
    tags: str | None = Field(None, max_length=300)
    pinned: bool | None = None
    archived: bool | None = None
    collection_id: int | None = None


class GoalIn(In):
    title: Title
    description: Body = ""
    target_date: date | None = None
    progress: int = Field(0, ge=0, le=100)
    collection_id: int | None = None


class GoalPatch(Patch):
    nullable: ClassVar[tuple] = ("target_date", "collection_id")
    title: Title | None = None
    description: Body | None = None
    target_date: date | None = None
    progress: int | None = Field(None, ge=0, le=100)
    collection_id: int | None = None


class LinkIn(In):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    url: Url
    collection_id: int | None = None


class LinkPatch(Patch):
    nullable: ClassVar[tuple] = ("collection_id",)
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)] | None = None
    url: Url | None = None
    collection_id: int | None = None


class ReminderIn(In):
    title: Title
    message: Body = ""
    remind_at: datetime  # local time, e.g. 2026-12-03T09:30
    repeat: Repeat = "none"
    active: bool = True


class ReminderPatch(Patch):
    title: Title | None = None
    message: Body | None = None
    remind_at: datetime | None = None
    repeat: Repeat | None = None
    active: bool | None = None


class HabitIn(In):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class HabitPatch(Patch):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)] | None = None


class LoginIn(In):
    password: str = Field(max_length=200)


class SnoozeIn(In):
    minutes: int = Field(ge=1, le=10080)


class ChatIn(In):
    chat_id: int | None = None  # empty = start a new conversation
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30_000)]


class PushKeys(BaseModel):
    p256dh: str = Field(max_length=200)
    auth: str = Field(max_length=100)


class PushIn(BaseModel):
    endpoint: str = Field(max_length=2000)
    keys: PushKeys

    @field_validator("endpoint")
    @classmethod
    def known_push_service(cls, v: str) -> str:
        # The server POSTs to this URL, so only accept real browser push services.
        from urllib.parse import urlparse
        url = urlparse(v)
        hosts = ("fcm.googleapis.com", "push.services.mozilla.com",
                 "notify.windows.com", "push.apple.com")
        host = url.hostname or ""
        if url.scheme != "https" or not any(host == h or host.endswith("." + h) for h in hosts):
            raise ValueError("Unsupported push service")
        return v
