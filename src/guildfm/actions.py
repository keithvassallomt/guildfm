"""What people can do with a tap, as functions both the API's routes and the chat with the DJ
call, so there's one set of checks: requesting a song or a whole album, taking a request back,
and announcing.

Each takes the app's state (for the queue, Spotify and the schedule) and the person doing it, and
raises Refused with the reason when the app would say no. The routes turn that into an HTTP error;
the chat has the DJ say it.
"""

import time
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from guildfm import kiosk
from guildfm.announcements import CantAnnounce
from guildfm.models import EntryState, QueueEntry, Role, Track, User
from guildfm.permissions import Permission, can
from guildfm.prefs import get_pref
from guildfm.spotify import SpotifyError, SpotifyNotFound, SpotifyTrack, remember


class Refused(Exception):
    """The app says no: `status` is the HTTP status the API answers with, the message why."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


async def find_track(state: Any, db: AsyncSession, track_id: str) -> Track:
    """A track by id, looked up on Spotify if GuildFM hasn't seen it before."""
    track = await db.get(Track, track_id)
    if track is None:
        try:
            found = await state.spotify.track(track_id)
        except SpotifyError as error:
            raise Refused(502, str(error)) from None
        if found is None:
            raise Refused(404, "Spotify doesn't have that track.")
        await remember(db, [found])
        track = await db.get(Track, track_id)
    return track


async def requests_left(db: AsyncSession, user: User) -> int | None:
    """How many more songs `user` can request before the cap, or None for no cap (admins)."""
    if user.role == Role.ADMIN:
        return None
    cap = await get_pref(db, "request_cap")
    # Songs queued with the rest of their album don't count.
    mine = await db.scalar(
        select(func.count())
        .select_from(QueueEntry)
        .where(QueueEntry.requested_by == user.id, QueueEntry.album_id.is_(None))
    )
    return max(cap - mine, 0)


async def request_song(state: Any, db: AsyncSession, user: User, track_id: str) -> Track:
    """Put a song in the queue as `user`'s request, as the Request button does. Returns it."""
    if not can(user.role, Permission.ADD_TRACKS):
        raise Refused(403, "You can't request songs.")
    queue = state.queue
    track = await find_track(state, db, track_id)
    if track.explicit and not await get_pref(db, "allow_explicit"):
        raise Refused(403, "Explicit tracks are turned off.")

    at_kiosk = kiosk.is_kiosk(user)
    async with queue.lock:
        if await db.scalar(select(QueueEntry.id).where(QueueEntry.track_id == track.id)):
            raise Refused(409, "That song is already in the queue.")
        now = time.time()
        if at_kiosk:
            # The kiosk has places and breaks instead of a cap.
            await kiosk.check_room(db, user, now)
        else:
            left = await requests_left(db, user)
            if left == 0:
                cap = await get_pref(db, "request_cap")
                raise Refused(
                    409,
                    f"You have {cap} requests in the queue already. Add more once one has played.",
                )
        db.add(QueueEntry(track_id=track.id, requested_by=user.id, added_at=now))
        try:
            await db.commit()
        except IntegrityError:
            raise Refused(409, "That song is already in the queue.") from None
        if at_kiosk:
            await kiosk.after_request(db, user, now)

    if at_kiosk:
        queue.note(f"Someone at the kiosk requested {track.title}")
    else:
        queue.note_by(user, lambda who: f"{who} requested {track.title}")
    await _started(state)
    return track


@dataclass
class AlbumQueued:
    name: str
    artists: str
    added: int  # songs added; any already in the queue are left where they are


async def album_songs(
    state: Any, db: AsyncSession, album_id: str
) -> tuple[Any, list[SpotifyTrack]]:
    """An album and the songs on it GuildFM can play: explicit ones only if they're allowed."""
    try:
        album, tracks = await state.spotify.album(album_id)
    except SpotifyNotFound as error:
        raise Refused(404, str(error)) from None
    except SpotifyError as error:
        raise Refused(502, str(error)) from None
    await remember(db, tracks)
    if not await get_pref(db, "allow_explicit"):
        tracks = [track for track in tracks if not track.explicit]
    return album, tracks


async def request_album(state: Any, db: AsyncSession, user: User, album_id: str) -> AlbumQueued:
    """Every song on an album, in order, as `user`'s requests: for curators and admins. They
    don't count towards the request cap, and votes move them like any other request."""
    if not can(user.role, Permission.MANAGE_QUEUE):
        raise Refused(403, "Only curators and admins can queue a whole album.")
    queue = state.queue
    album, tracks = await album_songs(state, db, album_id)
    if not tracks:
        raise Refused(409, "None of that album's songs can play here.")
    async with queue.lock:
        queued = set(await db.scalars(select(QueueEntry.track_id)))
        adding = [track for track in tracks if track.id not in queued]
        if not adding:
            raise Refused(409, "Every song on that album is already in the queue.")
        now = time.time()
        for number, track in enumerate(adding):
            # A moment apart, so with equal votes they play in the album's order.
            db.add(
                QueueEntry(
                    track_id=track.id,
                    requested_by=user.id,
                    added_at=now + number / 1000,
                    album_id=album_id,
                )
            )
        try:
            await db.commit()
        except IntegrityError:
            raise Refused(409, "One of those songs was added just now. Try again.") from None

    songs = f"{len(adding)} {'song' if len(adding) == 1 else 'songs'}"
    queue.note_by(user, lambda who: f"{who} queued {album.name} by {album.artists} ({songs})")
    await _started(state)
    return AlbumQueued(album.name, album.artists, len(adding))


async def waiting_entry(db: AsyncSession, entry_id: int) -> QueueEntry:
    entry = await db.get(QueueEntry, entry_id)
    if entry is None:
        raise Refused(404, "That request isn't in the queue any more.")
    if entry.state != EntryState.WAITING:
        raise Refused(409, "That one's already on its way to the speakers.")
    return entry


async def take_back(state: Any, db: AsyncSession, user: User, entry_id: int) -> str:
    """Take a request out of the queue: your own, or anyone's for curators and admins. The kiosk
    can only take its own back, just after adding it. Returns the song's title."""
    queue = state.queue
    async with queue.lock:
        entry = await db.get(QueueEntry, entry_id)
        if entry is None:
            raise Refused(404, "That request isn't in the queue any more.")
        own = entry.requested_by == user.id
        at_kiosk = kiosk.is_kiosk(user)
        if at_kiosk:
            if not own:
                raise Refused(403, "You can only remove your own requests.")
            kiosk.check_undo(entry, time.time())
        else:
            allowed = Permission.REMOVE_OWN_TRACKS if own else Permission.MANAGE_QUEUE
            if not can(user.role, allowed):
                raise Refused(403, "You can only remove your own requests.")
        entry = await waiting_entry(db, entry_id)
        title = entry.track.title
        await db.delete(entry)
        if at_kiosk:
            # That gives a place back, so taking back the request that started a break ends it.
            user.kiosk_break_until = None
        await db.commit()

    if at_kiosk:
        queue.note(f"Someone at the kiosk took {title} back")
    elif own:
        queue.note_by(user, lambda who: f"{who} removed {title}")
    else:
        queue.note(f"{user.display_name} took {title} out of the queue")
    await queue.changed()
    return title


async def _started(state: Any) -> None:
    """After a request: the queue screens refresh, and if the speakers had run out of things to
    play, or GuildFM opened with nothing to play, this starts it."""
    await state.queue.changed()
    await state.queue.keep_fed()
    await state.schedule.try_start()


def announces_straight_out(user: User) -> bool:
    """Whether `user`'s announcements go straight out (admins, with Announce). Anyone else's
    asked for in the chat wait for an admin."""
    return can(user.role, Permission.ANNOUNCE)


def check_announcing(announcer: Any) -> None:
    """Raises Refused when an announcement can't play just now, as Play now on the Announcements
    page would say: GuildFM stopped, taken over in the Sonos app, or the speakers offline."""
    try:
        announcer.check_can_play()
    except CantAnnounce as error:
        raise Refused(409, str(error)) from None
