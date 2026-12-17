"""The voices GuildFM can speak in: OpenAI's, and the ElevenLabs account's own."""

from fastapi import APIRouter, Request
from pydantic import BaseModel

from guildfm.auth import ActiveUser
from guildfm.mags.marks import lookup
from guildfm.prefs import VOICES

router = APIRouter()


class ElevenVoiceOut(BaseModel):
    id: str  # "elevenlabs:" and the voice's id, as stations and settings store it
    name: str
    note: str  # what it sounds like, such as "British, middle aged, male"; may be empty


class VoicesOut(BaseModel):
    openai: list[str]
    elevenlabs: list[ElevenVoiceOut]
    elevenlabs_ready: bool  # whether there's an ElevenLabs key in .env
    # The account's credits a month, for a talk station's estimate; None when it won't say.
    credits_limit: int | None


@router.get("/voices", openapi_extra=lookup("voices", "stations"))
async def voices(_: ActiveUser, request: Request) -> VoicesOut:
    """The voices a DJ or an announcement can have: OpenAI's by name, and the ElevenLabs
    account's with what each sounds like. A talk station's DJs need ElevenLabs voices."""
    speech = request.app.state.speech
    return VoicesOut(
        openai=list(VOICES),
        elevenlabs=[
            ElevenVoiceOut(id=voice.voice, name=voice.name, note=voice.note)
            for voice in await speech.eleven_voices()
        ],
        elevenlabs_ready=speech.eleven_ready,
        credits_limit=credits.limit if (credits := await speech.eleven_credits()) else None,
    )
