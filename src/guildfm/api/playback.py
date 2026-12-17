"""Playback: what's on the speakers, and the admin controls."""

from contextlib import asynccontextmanager
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from guildfm.auth import ActiveUser, require
from guildfm.db import get_session
from guildfm.mags.marks import big, lookup, small
from guildfm.models import User
from guildfm.permissions import Permission
from guildfm.playback import CantGoBack, NothingToPlay, NotInControl, PlaybackController
from guildfm.prefs import set_pref
from guildfm.speakers import SpeakersRefused, SpeakersUnavailable

router = APIRouter(prefix="/playback")
Transport = Annotated[User, require(Permission.TRANSPORT)]
Controls = Annotated[User, require(Permission.CONTROL_PLAYBACK)]
Admin = Annotated[User, require(Permission.CHANGE_SETTINGS)]
Db = Annotated[AsyncSession, Depends(get_session)]


class VolumeIn(BaseModel):
    volume: int = Field(ge=0, le=100)


class MonitorIn(BaseModel):
    on: bool


def controller(request: Request) -> PlaybackController:
    return request.app.state.playback


@asynccontextmanager
async def speakers_errors():
    """Turn playback problems into messages the admin screen can show."""
    try:
        yield
    except NotInControl:
        raise HTTPException(409, "GuildFM isn't driving the speakers. Press Play first.") from None
    except NothingToPlay:
        raise HTTPException(409, "There's nothing to play yet.") from None
    except CantGoBack:
        raise HTTPException(
            409, "The next song is already lined up, so there's no going back."
        ) from None
    except SpeakersRefused as error:
        raise HTTPException(409, str(error)) from None
    except SpeakersUnavailable as error:
        raise HTTPException(503, str(error)) from None


@router.get("", openapi_extra=lookup("speakers", "playback"))
async def state(_: ActiveUser, request: Request) -> dict[str, Any]:
    """The speakers now: playing, paused or stopped, the song on and how far in, the office
    volume and each room's, and whether GuildFM is driving them."""
    return controller(request).state()


@router.post("/play", openapi_extra=small("play", "playback", "Pressed Play"))
async def play(_: Transport, request: Request) -> dict[str, Any]:
    """Play, at any time: outside playback hours it plays for the after-hours time, then stops
    again."""
    async with speakers_errors():
        await controller(request).play()
    await request.app.state.schedule.played_by_hand()
    return controller(request).state()


@router.post("/pause", openapi_extra=small("pause", "playback", "Paused the music"))
async def pause(_: Transport, request: Request) -> dict[str, Any]:
    """Pause the music. Play carries on from the same place."""
    async with speakers_errors():
        await controller(request).pause()
    return controller(request).state()


@router.post("/skip", openapi_extra=small("skip", "playback", "Skipped the song"))
async def skip(_: Transport, request: Request) -> dict[str, Any]:
    """Skip the current song. The next request is lined up first, so the music carries on."""
    async with speakers_errors():
        await request.app.state.queue.skip()
    return controller(request).state()


@router.post("/previous", openapi_extra=small("back", "playback", "Went back a song"))
async def previous(_: Transport, request: Request) -> dict[str, Any]:
    """Go back a song, or start this one again if it's more than a few seconds in."""
    async with speakers_errors():
        await request.app.state.queue.previous()
    return controller(request).state()


@router.post("/stop", openapi_extra=big("stop", "playback", "Stop the music"))
async def stop(_: Controls, request: Request) -> dict[str, Any]:
    """Silence the speakers and stop driving them, until someone presses Play or the next opening
    time comes round."""
    request.app.state.schedule.stopped_by_hand()
    async with speakers_errors():
        await controller(request).stop()
    return controller(request).state()


@router.put("/volume", openapi_extra=small("set_volume", "playback", "Volume set to {volume}"))
async def group_volume(body: VolumeIn, _: Controls, request: Request) -> dict[str, Any]:
    """The whole office's volume, 0 to 100. Each room keeps its level next to the others."""
    async with speakers_errors():
        await controller(request).set_group_volume(body.volume)
    return controller(request).state()


@router.put(
    "/rooms/{uid}/volume",
    openapi_extra=small("set_room_volume", "playback", "{uid} volume set to {volume}"),
)
async def room_volume(uid: str, body: VolumeIn, _: Controls, request: Request) -> dict[str, Any]:
    """One room's volume, 0 to 100. The rooms and their ids are in the speakers' state."""
    async with speakers_errors():
        await controller(request).set_room_volume(uid, body.volume)
    return controller(request).state()


@router.get("/monitor", openapi_extra=lookup("monitor", "playback"))
async def monitor_state(_: Controls, request: Request) -> dict[str, Any]:
    """In monitor mode, what's playing in browsers in place of the speakers.
    \f
    For a browser that has just started listening."""
    return request.app.state.monitor.state()


@router.put("/monitor", openapi_extra=big("set_monitor_mode", "playback", "Switch monitor mode"))
async def monitor(body: MonitorIn, _: Admin, request: Request, db: Db) -> dict[str, Any]:
    """Monitor mode on or off: GuildFM plays in browsers instead of on the Sonos speakers, or
    back on them. Whatever was playing stops, and GuildFM waits for Play."""
    playback = controller(request)
    if body.on != playback.monitoring:
        request.app.state.schedule.stopped_by_hand()
        app = request.app.state
        await playback.use(app.monitor if body.on else app.sonos, monitoring=body.on)
    await set_pref(db, "monitor", body.on)
    return playback.state()


@router.put("/monitor/skip-music")
async def skip_music(body: MonitorIn, _: Controls, request: Request, db: Db) -> dict[str, Any]:
    """In monitor mode, songs only play until what's said after them is ready, or as they are.
    Returns what the monitor is playing."""
    monitor = request.app.state.monitor
    monitor.skip_music = body.on
    await set_pref(db, "monitor_skip_music", body.on)
    return monitor.state()
