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
from guildfm.mags.marks import big, lookup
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

    request_cap: int | None = Field(
        None, ge=1, le=50, description="Songs one person can have waiting at once (not admins)"
    )
    downvote_threshold: int | None = Field(
        None,
        ge=-50,
        le=-1,
        description="A request is taken out when its votes add up to this. Also the thumbs down "
        "that skip a playlist's or station's song",
    )
    recently_played_hours: int | None = Field(
        None, ge=1, le=24 * 30, description="How long a song counts as recently played"
    )
    allow_explicit: bool | None = Field(
        None, description="Off hides explicit songs from search, requests, albums and stations"
    )
    best_voted_min_upvotes: int | None = Field(
        None, ge=1, le=100, description="A song joins Best Voted with more thumbs up than this"
    )
    best_voted_size: int | None = Field(
        None, ge=10, le=500, description="The most songs Best Voted holds"
    )
    queue_runs_out: Literal[QUEUE_RUNS_OUT] | None = Field(
        None,
        description="What plays when a playlist reaches its end, or nothing was chosen: the "
        "playlist again, the default station, or AI picks",
    )
    default_station: int | None = Field(
        None, ge=0, description="The station for queue_runs_out default_station; 0 for none"
    )
    schedule: Week | None = Field(
        None, description="The playback hours: for each day, whether it plays and from when to when"
    )
    after_hours_play_hours: int | None = Field(
        None, ge=1, le=12, description="How long Play outside the playback hours plays for"
    )
    timezone: Annotated[str, AfterValidator(_zone)] | None = Field(
        None, description="The office's time zone, such as Europe/London"
    )
    weather_location: str | None = Field(
        None,
        min_length=1,
        max_length=120,
        description="Where the weather comes from, for stations with global awareness",
    )
    announcement_voice: Voice | None = Field(
        None, description="The voice announcements are read in"
    )
    # What GuildFM is, for the AI writing system idents.
    about: About | None = Field(
        None, description="What GuildFM is, for the AI writing GuildFM's own jingles"
    )
    kiosk_places: int | None = Field(
        None, ge=1, le=30, description="Songs the kiosk can add before it takes a break"
    )
    kiosk_break_minutes: int | None = Field(
        None, ge=1, le=30, description="How long the kiosk's break lasts"
    )
    kiosk_theme: Literal["dark", "light"] | None = Field(None, description="How the kiosk looks")
    # Talk to the DJ.
    chat_on: bool | None = Field(None, description="Talk to the DJ on or off")
    chat_who: Literal[CHAT_WHO] | None = Field(None, description="Who can talk to the DJ")
    chat_listener_messages: bool | None = Field(
        None, description="Whether the DJ reads out listener messages on air"
    )
    mags_on: bool | None = Field(None, description="Mags, the station manager, on or off")
    chat_steer_people: int | None = Field(
        None,
        ge=1,
        le=20,
        description="People who have to ask for the music livelier, calmer, older or newer "
        "within 15 minutes before it changes",
    )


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


@router.get("", openapi_extra=lookup("settings", "settings"))
async def read(_: Admin, request: Request, db: Db) -> SettingsOut:
    """Every setting's value now, the playback hours as they stand, the stations that can be the
    default one, and the time zones GuildFM knows."""
    return await settings_out(db, request)


@router.patch("", openapi_extra=big("change_settings", "settings", "Change the settings"))
async def change(body: SettingsIn, _: Admin, request: Request, db: Db) -> SettingsOut:
    """Change any of the settings. The ones left out stay as they are."""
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
    if "mags_on" in changes:
        # Ask Mags shows or goes on every open page.
        await request.app.state.live.broadcast("mags_on", {"on": changes["mags_on"]})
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


@router.delete(
    "/office-location",
    openapi_extra=big("remove_office_location", "settings", "Remove the office's location"),
)
async def remove_office(_: Admin, request: Request, db: Db) -> SettingsOut:
    """Forget the office's location, which turns location checks off: people outside the office
    Wi-Fi can no longer let themselves in by confirming where they are. Setting it again has to
    be done in the app, from a device in the office."""
    await set_pref(db, "office_location", None)
    return await settings_out(db, request)
