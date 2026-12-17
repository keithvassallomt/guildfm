from fastapi import APIRouter, Request

from guildfm import __version__
from guildfm.mags.marks import lookup

router = APIRouter()


@router.get("/health")
async def health(request: Request) -> dict:
    return {"status": "ok", "version": __version__, "connected": request.app.state.live.count}


@router.get("/hours", openapi_extra=lookup("playback_hours", "playback"))
async def hours(request: Request) -> dict:
    """Whether GuildFM is in its playback hours, when that changes, and whether Play has it
    playing after hours.
    \f
    Open to anyone, like /health: the kiosk's Raspberry Pi asks, with nobody signed in, to switch
    its screen off outside them."""
    return await request.app.state.schedule.summary()
