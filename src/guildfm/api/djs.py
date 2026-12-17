"""DJs, for the station editor to choose from: each can host any number of stations. Their
details are saved with a station (stations.py); another avatar is painted here."""

import time
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from guildfm.ai import AIError
from guildfm.api.stations import Look, NextHook
from guildfm.auth import require
from guildfm.db import get_session
from guildfm.hooks import next_fresh
from guildfm.mags.marks import big, lookup
from guildfm.models import DJProfile, StandIn, Station, StationDJ, User
from guildfm.permissions import Permission
from guildfm.prefs import get_pref

router = APIRouter(prefix="/djs")
Db = Annotated[AsyncSession, Depends(get_session)]
Maker = Annotated[User, require(Permission.CREATE_STATIONS)]


class HostedOut(BaseModel):
    id: int
    name: str


class DJOut(BaseModel):
    id: int
    name: str
    personality: str
    voice: str
    stand_in: StandIn  # who covers while ElevenLabs is out
    look: str  # what they look like, for their avatar
    art_url: str | None  # their avatar, once OpenAI has painted one
    pet_peeves: str
    soft_spots: str
    obsession: str
    fresh_hooks: bool  # the AI rewrites a hook about monthly
    next_hook: NextHook | None  # with fresh hooks on
    stations: list[HostedOut]  # the stations they host, by name


@router.get("", openapi_extra=lookup("djs", "stations"))
async def djs(_: Maker, db: Db) -> list[DJOut]:
    """Every DJ, by name, with the stations each hosts."""
    hosts = (await db.scalars(select(DJProfile).order_by(func.lower(DJProfile.name)))).all()
    hosting = await db.execute(
        select(StationDJ.dj_id, Station.id, Station.name)
        .join(Station, Station.id == StationDJ.station_id)
        .order_by(func.lower(Station.name))
    )
    stations: dict[int, list[HostedOut]] = {}
    for dj_id, station_id, name in hosting:
        stations.setdefault(dj_id, []).append(HostedOut(id=station_id, name=name))
    zone, now = ZoneInfo(await get_pref(db, "timezone")), time.time()

    def upcoming(host: DJProfile) -> NextHook | None:
        if not host.fresh_hooks:
            return None
        hook, on = next_fresh(host, now, zone)
        return NextHook(hook=hook, on=on)

    return [
        DJOut(
            id=host.id,
            name=host.name,
            personality=host.personality,
            voice=host.voice,
            stand_in=host.stand_in,
            look=host.look,
            art_url=host.art_url,
            pet_peeves=host.pet_peeves,
            soft_spots=host.soft_spots,
            obsession=host.obsession,
            fresh_hooks=host.fresh_hooks,
            next_hook=upcoming(host),
            stations=stations.get(host.id, []),
        )
        for host in hosts
    ]


class AvatarIn(BaseModel):
    """What to paint an avatar from: the look in the DJ's details, saved or not."""

    look: Look


class AvatarOut(BaseModel):
    art_url: str | None


@router.post(
    "/{dj_id}/avatar", openapi_extra=big("repaint_dj", "stations", "Paint {dj_id} a new avatar")
)
async def repaint(
    dj_id: int, _: Maker, request: Request, db: Db, body: AvatarIn | None = None
) -> AvatarOut:
    """Another avatar for the DJ, painted while you wait: half a minute or so. From the look in
    their details when it's sent, saved or not. Kept straight away, like another cover."""
    if await db.get(DJProfile, dj_id) is None:
        raise HTTPException(404, "That DJ doesn't exist any more.")
    try:
        painted = await request.app.state.avatars.paint(dj_id, body.look if body else None)
    except AIError as error:
        raise HTTPException(502, f"{error} No new avatar this time.") from None
    if not painted:
        raise HTTPException(404, "That DJ doesn't exist any more.")
    db.expire_all()
    dj = await db.get(DJProfile, dj_id)
    return AvatarOut(art_url=dj.art_url if dj else None)
