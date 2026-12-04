"""Stand-ins: when ElevenLabs is out of credits, or fails, a DJ with an ElevenLabs voice has the
day off, and one of two stand-ins covers their station in an OpenAI voice, as their own person.

Each DJ picks who covers for them, since ElevenLabs doesn't say whether a voice is a man's or a
woman's. The stand-in says why the usual DJ is away now and then, with the same excuse all month,
so the story holds together from one line to the next. Once ElevenLabs has credits again, the
usual DJ is back.
"""

import hashlib
from dataclasses import dataclass
from datetime import datetime

from guildfm.models import StandIn


@dataclass(frozen=True)
class StandInDJ:
    name: str
    voice: str  # OpenAI's
    personality: str
    # Their avatar, painted once in the DJs' style (dj_avatars.py) and kept with the front end.
    avatar: str


STAND_INS = {
    StandIn.MALE: StandInDJ(
        "Clive",
        "cedar",
        "Cheerful and a little flustered: he's covering more shows than usual this week and is "
        "secretly delighted to be on air. Self-deprecating, with a weakness for a bad pun.",
        "/djs/clive.webp",
    ),
    StandIn.FEMALE: StandInDJ(
        "Bev",
        "marin",
        "Unflappable and dry: she's done every shift in local radio going and takes covering in "
        "her stride. Warm underneath, with a raised eyebrow for most things.",
        "/djs/bev.webp",
    ),
}

# Why the usual DJ is away, each following their name: "Guildbert won a fortnight in Aruba...".
EXCUSES = (
    "won a fortnight in Aruba in a raffle nobody remembers entering",
    "is in mourning for a much-loved pet gerbil, Professor Nibbles, and has asked for privacy",
    "is on doctor's orders not to say a word after a pub quiz tiebreak got out of hand",
    "is on jury service, and has somehow been made foreman",
    "is stuck in a lift with a mime, and the engineer isn't due until Thursday",
    "is at a silent retreat in the Lake District and hasn't said a word since Sunday",
    "is in training for the World Gravy Wrestling Championships",
    "is waiting in for a parcel due some time between 7am and 9pm",
    "has been called up as an emergency contestant on a TV baking show",
    "booked a holiday for the right dates but the wrong year, and is at the airport arguing "
    "about it",
    "has been elected to the parish council and is settling a dispute about a hedge",
    "is chasing a runaway tortoise across three postcodes",
)


def excuse(dj: str, when: datetime) -> str:
    """Why `dj` is away: the same one all month, so the stand-in's story holds together."""
    seed = hashlib.sha256(f"{dj.lower()}|{when:%Y-%m}".encode()).digest()
    return EXCUSES[int.from_bytes(seed[:4]) % len(EXCUSES)]


def covering(dj: str, station: str, why: str) -> str:
    """What the stand-in's told about who they're covering for, and why."""
    return (
        f"Today you're filling in for {dj}, the usual DJ on {station}, who's away: {dj} {why}. "
        "If nothing you said lately mentions it, say you're filling in and why. After that, "
        "bring it up only now and then, sticking to the same story, and play it straight, as if "
        "it's perfectly true."
    )
