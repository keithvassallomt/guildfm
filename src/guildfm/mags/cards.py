"""The words GuildFM puts on Mags' changes: the OK card for big ones and the receipt line for
small ones. GuildFM writes them from the calls themselves, never from what Mags says, so a card
shows what Do it would really do, with names rather than ids.

A card holds every big change Mags wanted from one message, in order. Do it runs exactly those
calls, as the person pressing it, with the checks of that moment, and the first one refused
stops the rest. A card goes stale after ten minutes, or once the chat has moved on, so an old
one can't be pressed later by mistake."""

import copy
import re
from collections.abc import Callable
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from guildfm.mags.tools import Call, Outcome, Toolbox, ToolError
from guildfm.models import (
    Announcement,
    AnnouncementRequest,
    DJProfile,
    Jingle,
    Lineup,
    Playlist,
    QueueEntry,
    Station,
    Track,
    User,
)

STALE_SECONDS = 10 * 60
LONGEST = 300  # characters of a value shown on a card

# The app's own words for fields, where a field's name isn't them.
LABELS = {
    "djs": "DJs",
    "global_awareness": "Knows what's going on",
    "talk_every": "Talks every",
    "talk_unit": "Counted in",
    "announce_requests": "Says who asked",
    "jingles": "Plays jingles",
    "crossfade": "Crossfades",
    "dynamic": "How they get on",
    "talk_station": "Talk show",
    "talk_ratio": "Talk (%)",
    "script_prompt": "The show",
    "pet_peeves": "Pet peeves",
    "soft_spots": "Soft spots",
    "obsession": "Running obsession",
    "fresh_hooks": "New hooks every month",
    "stand_in": "Stand-in",
    "request_cap": "Requests per person",
    "downvote_threshold": "Remove at score",
    "recently_played_hours": "Recently played means (hours)",
    "allow_explicit": "Allow explicit tracks",
    "best_voted_min_upvotes": "Upvotes to get into Best Voted",
    "best_voted_size": "Best Voted size",
    "queue_runs_out": "When the queue runs out",
    "default_station": "Default station",
    "schedule": "Playback hours",
    "after_hours_play_hours": "Play after hours for (hours)",
    "weather_location": "Weather location",
    "announcement_voice": "Announcement voice",
    "about": "About GuildFM",
    "kiosk_places": "Kiosk places",
    "kiosk_break_minutes": "Kiosk break (minutes)",
    "kiosk_theme": "Kiosk look",
    "chat_on": "Talk to the DJ",
    "chat_who": "Who can chat",
    "chat_listener_messages": "Listener messages on air",
    "chat_steer_people": "People it takes to steer",
    "mags_on": "Mags",
    "start_date": "From",
    "at": "At",
    "ends_on": "Until",
    "display_name": "Name",
}
ROLES = {"user": "a user", "curator": "a curator", "admin": "an admin"}
VOTES = {1: "Thumbs up", -1: "Thumbs down", 0: "Vote taken back"}
THUMBS = {True: "Thumbs down", False: "Thumbs down taken back"}
DAYS = {day: day.title() for day in ("mon", "tue", "wed", "thu", "fri", "sat", "sun")}


def label(field: str) -> str:
    return LABELS.get(field) or field.replace("_", " ").capitalize()


def _short(text: str, most: int = LONGEST) -> str:
    return text if len(text) <= most else text[: most - 1].rstrip() + "…"


def _song(track: Track) -> str:
    return f"{track.title} · {track.artists}"


def _hhmm(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


# What an id stands for, by the parameter's name: its table, and how it reads on a card.
ROWS: dict[str, tuple[type, Any]] = {
    "user_id": (User, lambda user: user.display_name),
    "station_id": (Station, lambda station: f"the {station.name} station"),
    "lineup_id": (Lineup, lambda lineup: f"the {lineup.name} line-up"),
    "playlist_id": (Playlist, lambda playlist: f"the {playlist.name} playlist"),
    "announcement_id": (Announcement, lambda a: f'the announcement "{_short(a.text, 80)}"'),
    "request_id": (
        AnnouncementRequest,
        lambda asked: f'{asked.sender}\'s announcement "{_short(asked.text, 80)}"',
    ),
    "entry_id": (QueueEntry, lambda entry: _song(entry.track)),
    "track_id": (Track, _song),
    "jingle_id": (Jingle, lambda jingle: f'"{jingle.name}"'),
    "dj_id": (DJProfile, lambda dj: dj.name),
}


class Names:
    """What a call's ids and values stand for, read from GuildFM as it is now."""

    def __init__(self, db: AsyncSession, state: Any) -> None:
        self._db = db
        self._state = state

    async def of(self, field: str, value: Any) -> str:
        if value is None:
            return "none"
        if field in ROWS:
            table, reads = ROWS[field]
            key = value
            if field != "track_id":
                try:
                    key = int(value)
                except TypeError, ValueError:
                    return str(value)
            row = await self._db.get(table, key)
            if row is not None:
                return reads(row)
            return f"{field.removesuffix('_id').replace('_', ' ')} {value}"
        if field == "uid":
            rooms = self._state.playback.state().get("rooms", [])
            return next((room["name"] for room in rooms if room["uid"] == value), "a room")
        if field == "album_id":
            try:
                album, _ = await self._state.spotify.album(str(value))
            except Exception:
                return "an album"
            return f"the album {album.name}"
        if field == "role":
            return ROLES.get(str(value), str(value))
        if field == "value":
            return VOTES.get(value, str(value))
        if field == "down":
            return THUMBS.get(bool(value), str(value))
        return await shown(field, value, self)


async def words(template: str, call: Call, names: Names) -> str:
    """A card's title or a receipt, with the call's own values in place of its `{names}`."""
    body = call.body if isinstance(call.body, dict) else {}
    filled = template
    for name in re.findall(r"{(\w+)}", template):
        value = call.arguments.get(name) if name in call.tool.path_params else body.get(name)
        filled = filled.replace(f"{{{name}}}", await names.of(name, value))
    return filled[:1].upper() + filled[1:]


async def shown(field: str, value: Any, names: Names) -> str:
    """A value as a card shows it."""
    if value is None or value == "" or value == []:
        return "none"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if field in ROWS or field in ("uid", "album_id", "role"):
        return await names.of(field, value)
    if field == "default_station":
        return "none" if not value else await names.of("station_id", value)
    if isinstance(value, list):
        if field == "slots":
            return "; ".join([await _slot(slot, names) for slot in value])
        if field == "days":
            return ", ".join(DAYS.get(day, str(day)) for day in value)
        parts = []
        for item in value:
            if field == "djs" and isinstance(item, dict) and item.get("id") is None:
                # A new DJ: who they'd be, as well as their name.
                about = item.get("personality") or "no personality yet"
                parts.append(f"{item.get('name')} ({item.get('voice', 'marin')} voice): {about}")
            elif isinstance(item, dict) and item.get("name"):
                parts.append(str(item["name"]))
            else:
                parts.append(await shown(field, item, names))
        return _short(", ".join(parts))
    if isinstance(value, dict):
        if field == "schedule":
            return ", ".join(
                f"{DAYS.get(day, day)} "
                + (f"{hours['start']} to {hours['end']}" if hours.get("on") else "off")
                for day, hours in value.items()
            )
        return _short(
            "; ".join(
                [f"{label(key)}: {await shown(key, item, names)}" for key, item in value.items()]
            )
        )
    return _short(str(value))


async def _slot(slot: dict[str, Any], names: Names) -> str:
    what = (
        await names.of("station_id", slot["station_id"])
        if slot.get("station_id")
        else await names.of("playlist_id", slot.get("playlist_id"))
    )
    return f"{_hhmm(slot.get('start', 0))} to {_hhmm(slot.get('end', 0))}: {what}"


async def card_item(call: Call, names: Names) -> dict[str, Any]:
    """One change on a card: its title, what the route does, and either what would change or
    what it's given, with the call itself for Do it."""
    tool = call.tool
    item: dict[str, Any] = {
        "title": await words(tool.card or tool.name, call, names),
        "about": _first_sentence(tool.description),
        # Deleting one thing, such as an account or a station: the card's Do it is red.
        "danger": tool.method == "DELETE" and bool(tool.path_params),
        "call": call.stored(),
        "outcome": None,
    }
    body = call.body if isinstance(call.body, dict) else {}
    if call.before is not None:
        changes: list[dict[str, str]] = []
        for field in body:
            await _diff(
                label(field), field, call.before.get(field), body.get(field), names, changes
            )
        item["changes"] = changes
    else:
        named = set(re.findall(r"{(\w+)}", tool.card or ""))
        item["details"] = [
            {"label": label(field), "value": await shown(field, value, names)}
            for field, value in body.items()
            if field not in named and value not in (None, "", [])
        ]
    return item


async def _diff(
    where: str,
    field: str,
    before: Any,
    after: Any,
    names: Names,
    out: list[dict[str, str]],
    depth: int = 0,
) -> None:
    if before == after:
        return
    if depth < 2 and isinstance(before, dict) and isinstance(after, dict):
        for key in [*after, *(key for key in before if key not in after)]:
            if key == "id":  # a DJ's id: their name says who they are
                continue
            await _diff(
                f"{where}: {label(key)}",
                key,
                before.get(key),
                after.get(key),
                names,
                out,
                depth + 1,
            )
        return
    if (
        depth < 2
        and isinstance(before, list)
        and isinstance(after, list)
        and len(before) == len(after)
        and all(isinstance(item, dict) and item.get("name") for item in before + after)
    ):
        for was, now in zip(before, after, strict=True):
            await _diff(str(now["name"]), field, was, now, names, out, depth + 1)
        return
    out.append(
        {
            "label": where,
            "before": await shown(field, before, names),
            "after": await shown(field, after, names),
        }
    )


def _first_sentence(text: str) -> str:
    found = re.match(r"(.+?[.!?])(\s|$)", text, re.S)
    return (found[1] if found else text).replace("\n", " ").strip()


def new_card(items: list[dict[str, Any]]) -> dict[str, Any]:
    return {"state": "waiting", "items": items, "handled_at": None}


def stale(card: dict[str, Any], made_at: float, now: float, moved_on: bool) -> bool:
    """Whether a waiting card can no longer be pressed."""
    return card["state"] == "waiting" and (moved_on or now - made_at > STALE_SECONDS)


Ran = Callable[[dict[str, Any], Call | None, Outcome], None]


async def carry_out(
    toolbox: Toolbox, card: dict[str, Any], session: str, now: float, ran: Ran | None = None
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Do it: the card's calls in order, as the person whose session it is, stopping at the
    first refused. Returns the card as it ends up, and for each change, what's shown once and
    never kept (such as a temporary password). `ran` hears of each change tried, with its call
    (None for one GuildFM can't make any more) and how it went."""
    card = copy.deepcopy(card)
    once: list[dict[str, Any]] = []
    refused = False
    for item in card["items"]:
        if refused:
            item["outcome"] = {"ok": False, "problem": "Not done, as the change before it wasn't."}
            once.append({})
            continue
        call: Call | None = None
        try:
            call = toolbox.restore(item["call"])
        except ToolError as error:
            outcome, secret = Outcome(410, problem=str(error)), ()
        else:
            outcome, secret = await toolbox.send(call, session), call.tool.secret
        item["outcome"] = {"ok": outcome.ok, "problem": outcome.problem}
        if ran is not None:
            ran(item, call, outcome)
        data = outcome.data if isinstance(outcome.data, dict) else {}
        once.append({key: data[key] for key in secret if key in data})
        refused = not outcome.ok
    done = [item["outcome"]["ok"] for item in card["items"]]
    card["state"] = "done" if all(done) else "refused" if not any(done) else "partly"
    card["handled_at"] = now
    return card, once


def cancelled(card: dict[str, Any], now: float) -> dict[str, Any]:
    return {**card, "state": "cancelled", "handled_at": now}
