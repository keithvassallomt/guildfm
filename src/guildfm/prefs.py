"""Admin settings, kept in the database. (config.py is different: it comes from .env.)"""

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from guildfm.models import Setting

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")

# OpenAI's text-to-speech voices. Marin and Cedar sound the most natural.
VOICES = (
    "marin", "cedar", "alloy", "ash", "ballad", "coral", "echo", "fable", "nova", "onyx",
    "sage", "shimmer", "verse",
)  # fmt: skip

QUEUE_RUNS_OUT = ("restart_playlist", "default_station", "ai_pick")

# Who can talk to the DJ, when it's on: admins only, curators and admins, or everyone.
CHAT_WHO = ("admins", "curators", "everyone")

DEFAULTS: dict[str, Any] = {
    "allow_explicit": False,  # off: hidden from search, refused as requests, kept off stations
    "request_cap": 5,  # requests one person can have in the queue at once
    "downvote_threshold": -3,  # a request is removed when its score falls to this
    "recently_played_hours": 24,
    "best_voted_min_upvotes": 5,  # a track needs more than this many to join Best Voted
    "best_voted_size": 50,
    "queue_runs_out": "ai_pick",
    "default_station": None,  # a station id, for queue_runs_out "default_station"
    "after_hours_play_hours": 4,  # how long Play outside the playback hours plays for
    "schedule": {
        day: {"on": day not in ("sat", "sun"), "start": "08:00", "end": "18:00"} for day in DAYS
    },
    "timezone": "Europe/London",
    "weather_location": "Carlisle, Cumbria, UK",
    # Where the office is, {"latitude", "longitude"}, for people to confirm they're in it.
    "office_location": None,
    "announcement_voice": "cedar",
    "monitor": False,  # monitor mode: playing in browsers instead of on the speakers
    "monitor_skip_music": False,  # in monitor mode, songs only play until the talk is ready
    "kiosk_places": 8,  # requests the kiosk can have in before it takes a break
    "kiosk_break_minutes": 3,
    "kiosk_theme": "dark",  # how the kiosk's screen looks: "dark" or "light"
    # Talk to the DJ (chat.py): off to start with, and then for admins only, until an admin
    # opens it up.
    "chat_on": False,
    "chat_who": "admins",
    "chat_listener_messages": True,  # listener messages go on air
    "chat_steer_people": 3,  # people asking for the same nudge, for it to take effect
    # Mags, the station manager (mags/), for admins and curators: off to start with.
    "mags_on": False,
    # What GuildFM is, for the AI writing system idents in the jingle generator.
    "about": (
        "GuildFM is the office radio. Everyone requests songs and votes on them, and AI stations "
        "with their own DJs fill the gaps, from the first coffee to home time. Friendly and a "
        "bit cheeky, never too slick."
    ),
}


async def get_pref(db: AsyncSession, key: str) -> Any:
    row = await db.get(Setting, key)
    return row.value if row else DEFAULTS[key]


async def all_prefs(db: AsyncSession) -> dict[str, Any]:
    return {key: await get_pref(db, key) for key in DEFAULTS}


async def set_pref(db: AsyncSession, key: str, value: Any) -> None:
    if key not in DEFAULTS:
        raise KeyError(key)
    await db.merge(Setting(key=key, value=value))
    await db.commit()
