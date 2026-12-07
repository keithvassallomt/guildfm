"""Admin settings: reading them all, and changing any of them."""

from typing import Annotated, Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import AfterValidator, BaseModel, Field, StringConstraints, model_validator
from pydantic_core import PydanticCustomError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from guildfm.auth import require
from guildfm.db import get_session
from guildfm.models import Station, StationKind, User
from guildfm.permissions import Permission
from guildfm.prefs import CHAT_WHO, QUEUE_RUNS_OUT, all_prefs, set_pref
from guildfm.speech import Voice

router = APIRouter(prefix="/settings")
Db = Annotated[AsyncSession, Depends(get_session)]
Admin = Annotated[User, require(Permission.CHANGE_SETTINGS)]

HHMM = r"^([01]\d|2[0-3]):[0-5]\d$"
About = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class Hours(BaseModel):
    on: bool
    start: str = Field(pattern=HHMM)
    end: str = Field(pattern=HHMM)

    @model_validator(mode="after")
    def opens_before_it_closes(self) -> Hours:
        if self.on and self.start >= self.end:
            raise PydanticCustomError("hours", "Opening time has to come before closing time.")
        return self


class Week(BaseModel):
    mon: Hours
    tue: Hours
    wed: Hours
    thu: Hours
    fri: Hours
    sat: Hours
    sun: Hours


def _zone(name: str) -> str:
    try:
        ZoneInfo(name)
    except ZoneInfoNotFoundError, ValueError:
        raise PydanticCustomError("timezone", "That isn't a time zone GuildFM knows.") from None
    return name


class SettingsIn(BaseModel):
    """Any of the settings; the ones left out stay as they are."""

    request_cap: int | None = Field(None, ge=1, le=50)
    downvote_threshold: int | None = Field(None, ge=-50, le=-1)
    recently_played_hours: int | None = Field(None, ge=1, le=24 * 30)
    allow_explicit: bool | None = None
    best_voted_min_upvotes: int | None = Field(None, ge=1, le=100)
    best_voted_size: int | None = Field(None, ge=10, le=500)
    queue_runs_out: Literal[QUEUE_RUNS_OUT] | None = None
    default_station: int | None = Field(None, ge=0)  # 0 for none
    schedule: Week | None = None
    after_hours_play_hours: int | None = Field(None, ge=1, le=12)
    timezone: Annotated[str, AfterValidator(_zone)] | None = None
    weather_location: str | None = Field(None, min_length=1, max_length=120)
    announcement_voice: Voice | None = None
    # What GuildFM is, for the AI writing system idents.
    about: About | None = None
    kiosk_places: int | None = Field(None, ge=1, le=30)
    kiosk_break_minutes: int | None = Field(None, ge=1, le=30)
    kiosk_theme: Literal["dark", "light"] | None = None
    # Talk to the DJ.
    chat_on: bool | None = None
    chat_who: Literal[CHAT_WHO] | None = None
    chat_listener_messages: bool | None = None
    chat_steer_people: int | None = Field(None, ge=1, le=20)


class Place(BaseModel):
    """Where an admin is, from their browser, to set as the office."""

    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    accuracy: float = Field(ge=0)


# An admin's reading has to be precise: people are let in within 150 m of it.
PLACE_METRES = 100


class StationChoice(BaseModel):
    id: int
    name: str


class SettingsOut(BaseModel):
    values: dict[str, Any]
    timezones: list[str]
    hours: dict[str, Any]
    stations: list[StationChoice]  # for the default station; AI picks is the fallback anyway


async def settings_out(db: AsyncSession, request: Request) -> SettingsOut:
    stations = await db.scalars(
        select(Station).where(Station.kind == StationKind.CUSTOM).order_by(Station.name)
    )
    return SettingsOut(
        values=await all_prefs(db),
        timezones=sorted(available_timezones()),
        hours=await request.app.state.schedule.summary(),
        stations=[StationChoice(id=s.id, name=s.name) for s in stations.unique()],
    )


@router.get("")
async def read(_: Admin, request: Request, db: Db) -> SettingsOut:
    return await settings_out(db, request)


@router.patch("")
async def change(body: SettingsIn, _: Admin, request: Request, db: Db) -> SettingsOut:
    changes = body.model_dump(exclude_none=True)
    if changes.get("default_station") == 0:
        changes["default_station"] = None
    elif "default_station" in changes and await db.get(Station, changes["default_station"]) is None:
        raise HTTPException(422, "That station doesn't exist any more.")
    for key, value in changes.items():
        await set_pref(db, key, value)
    if "timezone" in changes:
        request.app.state.spotify.zone = ZoneInfo(changes["timezone"])
    # Request caps, schedules and the like show on other screens; tell them to refresh.
    await request.app.state.queue.changed()
    await request.app.state.schedule.tick()
    await request.app.state.live.broadcast("playback", request.app.state.playback.state())
    return await settings_out(db, request)


@router.put("/office-location")
async def set_office(body: Place, _: Admin, request: Request, db: Db) -> SettingsOut:
    if body.accuracy > PLACE_METRES:
        raise HTTPException(
            422,
            f"Your location only came through to within {round(body.accuracy)} m. Turn on "
            "precise location for this browser, or try again nearer a window.",
        )
    await set_pref(db, "office_location", {"latitude": body.latitude, "longitude": body.longitude})
    return await settings_out(db, request)


@router.delete("/office-location")
async def remove_office(_: Admin, request: Request, db: Db) -> SettingsOut:
    await set_pref(db, "office_location", None)
    return await settings_out(db, request)
