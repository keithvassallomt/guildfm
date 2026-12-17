"""The marks on GuildFM's routes that say which ones Mags may use, and how.

A route is marked in its decorator, `openapi_extra=big("delete_user", "users", "Delete
{user_id}'s account")`, and the mark lands in the app's OpenAPI as `x-mags`, beside the route's
docstring, its parameters and its body. Mags' tools are made from those. A route nobody has
marked is left out, so nothing new reaches Mags by accident.

The kinds:

- a lookup reads and changes nothing, and runs straight away;
- a small change runs straight away, with a receipt line in the chat;
- a big change waits for the person's OK on a card GuildFM writes from the call.

Receipts and cards are GuildFM's words, never Mags'. Their `{names}` are the call's own: a path
parameter (`{user_id}` becomes the person's name, `{station_id}` the station's, and so on) or a
field of the body.

`secret` names fields of a big change's answer that are for the person's eyes only, such as a
temporary password: they show once on the card and are neither kept nor passed to the AI.

`whole` marks a change that takes the thing whole, as the lookup at the same path reads it,
such as a station: Mags gives only what changes, and the tool lays that over the thing as it is
(tools.py)."""

from typing import Any, Literal

KEY = "x-mags"

Kind = Literal["lookup", "small", "big"]

# Mags is told the areas up front and loads an area's tools when an ask needs them.
AREAS: dict[str, str] = {
    "playback": (
        "What's playing and the speakers: play, pause, skip, back, stop, volume, today's plays, "
        "the playback hours, monitor mode, and putting the music back to normal after people "
        "asked the DJ for it livelier, calmer, older or newer."
    ),
    "queue": (
        "Requests: searching Spotify for songs, the queue, requesting songs and albums, votes, "
        "taking requests back, reordering, and the office's favourites."
    ),
    "playlists": (
        "Playlists: making them, importing them from Spotify, changing them and their songs, "
        "putting one on, and stopping what fills the gaps between requests."
    ),
    "stations": (
        "AI stations and their DJs: making, changing and deleting stations, new covers and DJ "
        "avatars, putting a station on, and the voices a DJ can have."
    ),
    "lineups": (
        "Line-ups: a day planned as stations and playlists at set times. Making, changing and "
        "deleting them, and putting one on."
    ),
    "announcements": (
        "Announcements: scheduled and one-off ones, playing one now, announcements people asked "
        "the DJ for that wait for an admin, and listener messages."
    ),
    "jingles": "Jingles: the system idents and each station's own idents, and deleting one.",
    "users": (
        "Accounts: everyone's names and roles, what each role may do, adding people, renaming "
        "them, changing roles, password resets and deleting accounts."
    ),
    "settings": (
        "GuildFM's settings (request limits, votes, the schedule and playback hours, the "
        "timezone, the weather place, the kiosk, the DJ chat) and the Status page."
    ),
    "me": "The person asking: their own account, name and photo.",
}


def _mark(tool: str, area: str, kind: Kind, **more: Any) -> dict[str, Any]:
    if area not in AREAS:
        raise ValueError(f"{area!r} isn't one of Mags' areas")
    return {KEY: {"tool": tool, "area": area, "kind": kind, **more}}


def lookup(tool: str, area: str) -> dict[str, Any]:
    """Reads and changes nothing: runs straight away."""
    return _mark(tool, area, "lookup")


def small(tool: str, area: str, receipt: str) -> dict[str, Any]:
    """Runs straight away, with `receipt` in the chat to say so."""
    return _mark(tool, area, "small", receipt=receipt)


def big(
    tool: str, area: str, card: str, *, secret: tuple[str, ...] = (), whole: bool = False
) -> dict[str, Any]:
    """Waits for an OK on a card titled `card`."""
    more: dict[str, Any] = {"card": card}
    if secret:
        more["secret"] = list(secret)
    if whole:
        more["whole"] = True
    return _mark(tool, area, "big", **more)


def marked(openapi: dict[str, Any]) -> list[tuple[str, str, dict[str, Any], dict[str, Any]]]:
    """Every marked route in an OpenAPI document: its method, path, operation and mark."""
    found = []
    for path, operations in openapi.get("paths", {}).items():
        for method, operation in operations.items():
            if isinstance(operation, dict) and KEY in operation:
                found.append((method.upper(), path, operation, operation[KEY]))
    return found
