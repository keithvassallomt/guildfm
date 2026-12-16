"""Stand-ins: when ElevenLabs is out of credits, or fails, a DJ with an ElevenLabs voice has the
day off, and one of two stand-ins covers their station in an OpenAI voice, as their own person.

Each DJ picks who covers for them, since ElevenLabs doesn't say whether a voice is a man's or a
woman's. The stand-in says why the usual DJ is away now and then, with a new excuse every time,
and plays it straight. Once ElevenLabs has credits again, the usual DJ is back.
"""

import random
from dataclasses import dataclass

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
    "is minding a neighbour's eleven cats, and one of them has gone missing",
    "lost their voice cheering at a snail race",
    "is judging a waffle festival in Belgium and can't leave before the final",
    "is guarding a prize marrow on their allotment until the village show",
    "is learning the bagpipes for a cousin's wedding, against everyone's advice",
    "took the wrong ferry and is having an unplanned week in Norway",
    "is still recovering from the final round of a hot sauce challenge",
    "is in rehearsals to play a tree in the local panto, and is taking it very seriously",
)


class Excuses:
    """Why each usual DJ is away, a new excuse every time it's asked for. Each DJ goes through
    them all, in an order of their own, before any comes back, and never gets the same one
    twice running."""

    def __init__(self, rng: random.Random | None = None) -> None:
        self._rng = rng or random.Random()
        self._left: dict[str, list[str]] = {}
        self._last: dict[str, str] = {}

    def next(self, dj: str) -> str:
        key = dj.lower()
        left = self._left.setdefault(key, [])
        if not left:
            left += self._rng.sample(EXCUSES, len(EXCUSES))
            if left[0] == self._last.get(key):
                left.append(left.pop(0))
        self._last[key] = left.pop(0)
        return self._last[key]


_excuses = Excuses()


def excuse(dj: str) -> str:
    """Why `dj` is away this time: a new excuse for every line the stand-in writes."""
    return _excuses.next(dj)


def covering(dj: str, station: str, why: str) -> str:
    """What the stand-in's told about who they're covering for, and why."""
    return (
        f"Today you're filling in for {dj}, the usual DJ on {station}, who's away. If nothing "
        "you said lately mentions it, say you're filling in and why. After that, bring up why "
        f"only now and then. The reason's different every time you give it: this time, {dj} "
        f"{why}. Play it straight, as if it's perfectly true, whatever you said before."
    )
