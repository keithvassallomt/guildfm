"""Playlists, the Best Voted playlist GuildFM keeps itself, and the source.

The source fills the gaps between requests: a playlist or an AI station, or a line-up putting
those on by the clock (see lineups.py), which the source notes beside them. A playlist has its own
order each time round (shuffled, or as listed), and one that's switched away from keeps its
place, carrying on from there when it's put back on. A station's order is the songs it has
picked so far, topped up as they play (see radio.py). Either way, songs thumbed down enough are
skipped, for that time round only.
"""

import random
import time

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from guildfm.models import (
    Play,
    Playlist,
    PlaylistKind,
    PlaylistTrack,
    SourceState,
    Station,
    Track,
)
from guildfm.prefs import get_pref
from guildfm.songs import song_key

BEST_VOTED = "Best Voted"
UPCOMING = 3  # how many of the source's next songs the Queue screen shows
COVERS = 4  # album covers shown on a playlist's tile


async def best_voted(db: AsyncSession) -> Playlist:
    """The Best Voted playlist, made on first use. It shuffles unless someone turns that off."""
    playlist = await db.scalar(select(Playlist).where(Playlist.kind == PlaylistKind.BEST_VOTED))
    if playlist is None:
        playlist = Playlist(
            name=BEST_VOTED, kind=PlaylistKind.BEST_VOTED, created_at=time.time(), shuffle=True
        )
        db.add(playlist)
        await db.commit()
    return playlist


async def tracks_of(db: AsyncSession, playlist_id: int) -> list[PlaylistTrack]:
    rows = await db.scalars(
        select(PlaylistTrack)
        .where(PlaylistTrack.playlist_id == playlist_id)
        .order_by(PlaylistTrack.position)
    )
    return list(rows.unique().all())


async def covers(db: AsyncSession, playlist_id: int, count: int = COVERS) -> list[str]:
    """Album art from the playlist's first few songs, each album once, for its tile."""
    rows = await db.scalars(
        select(Track.art_url)
        .join(PlaylistTrack, PlaylistTrack.track_id == Track.id)
        .where(PlaylistTrack.playlist_id == playlist_id, Track.art_url.is_not(None))
        .order_by(PlaylistTrack.position)
    )
    found: list[str] = []
    for url in rows:
        if url not in found:
            found.append(url)
            if len(found) == count:
                break
    return found


async def add_track(db: AsyncSession, playlist: Playlist, track_id: str, upvotes: int = 0) -> bool:
    """Add a track at the end. False if it was already there."""
    if await db.get(PlaylistTrack, (playlist.id, track_id)):
        return False
    last = await db.scalar(
        select(func.max(PlaylistTrack.position)).where(PlaylistTrack.playlist_id == playlist.id)
    )
    db.add(
        PlaylistTrack(
            playlist_id=playlist.id,
            track_id=track_id,
            position=(last or 0) + 1,
            added_at=time.time(),
            upvotes=upvotes,
        )
    )
    source = await db.get(SourceState, 1)
    if source and source.playlist_id == playlist.id:
        # The playlist is playing: the new song joins this time round too, somewhere later.
        order = list(source.order)
        later = random.randint(source.cursor, len(order)) if playlist.shuffle else len(order)
        order.insert(later, track_id)
        source.order = order
    return True


async def consider_for_best_voted(
    db: AsyncSession, track_id: str, upvotes: int, *, more_than: int, size: int
) -> bool:
    """A track has `upvotes`: a request just starting to play, or any song while it plays. If
    that's more than `more_than`, it joins Best Voted, pushing out the track with the fewest
    upvotes (the oldest on a tie) when the playlist is full. A newcomer needs at least as many
    upvotes as the track it replaces. One already in keeps its best count. True only when the
    track has just joined."""
    if upvotes <= more_than:
        return False
    playlist = await best_voted(db)
    existing = await db.get(PlaylistTrack, (playlist.id, track_id))
    if existing:
        existing.upvotes = max(existing.upvotes, upvotes)
        await db.commit()
        return False

    entries = await tracks_of(db, playlist.id)
    if len(entries) >= size:
        weakest = min(entries, key=lambda entry: (entry.upvotes, entry.added_at))
        if upvotes < weakest.upvotes:
            return False
        await db.delete(weakest)
    await add_track(db, playlist, track_id, upvotes=upvotes)
    await db.commit()
    return True


# The source


def _order(track_ids: list[str], shuffle: bool) -> list[str]:
    order = list(track_ids)
    if shuffle:
        random.shuffle(order)
    return order


async def _set_aside(db: AsyncSession) -> None:
    """Keep the playing playlist's place, so putting it back on carries on from there."""
    source = await current_source(db)
    if source and source.playlist:
        source.playlist.resume = {
            "order": source.order,
            "cursor": source.cursor,
            "skipped": source.skipped,
            "downvotes": source.downvotes,
            "kiosk_downvotes": source.kiosk_downvotes,
        }


async def play_playlist(
    db: AsyncSession, playlist: Playlist, *, lineup_id: int | None = None
) -> SourceState:
    """Make `playlist` the source, for the line-up with `lineup_id` if it's one's slot. It
    carries on where it left off if it was switched away from part way through, otherwise it
    starts from the top (or a fresh shuffle)."""
    await _set_aside(db)
    ids = [entry.track_id for entry in await tracks_of(db, playlist.id)]
    saved = playlist.resume
    if saved:
        present = set(ids) - set(saved["skipped"])
        if not any(track_id in present for track_id in saved["order"][saved["cursor"] :]):
            saved = None  # it was on its last song, so start afresh
    if saved:
        order, cursor = list(saved["order"]), saved["cursor"]
        known = set(order)
        # Songs added since it was set aside join the rest of this time round.
        for track_id in ids:
            if track_id not in known:
                later = random.randint(cursor, len(order)) if playlist.shuffle else len(order)
                order.insert(later, track_id)
        skipped, downvotes = saved["skipped"], saved["downvotes"]
        kiosk_downvotes = saved.get("kiosk_downvotes", {})  # set aside before the kiosk voted
    else:
        order, cursor, skipped, downvotes = _order(ids, playlist.shuffle), 0, [], {}
        kiosk_downvotes = {}
    playlist.resume = None
    source = await db.merge(
        SourceState(
            id=1,
            playlist_id=playlist.id,
            station_id=None,
            order=order,
            cursor=cursor,
            skipped=skipped,
            downvotes=downvotes,
            kiosk_downvotes=kiosk_downvotes,
            lineup_id=lineup_id,
            dj_memory=None,
            steering=None,
        )
    )
    await db.commit()
    return source


def _empty(
    playlist_id: int | None = None,
    station_id: int | None = None,
    lineup_id: int | None = None,
    order: list[str] | None = None,
) -> SourceState:
    return SourceState(
        id=1,
        playlist_id=playlist_id,
        station_id=station_id,
        lineup_id=lineup_id,
        order=order or [],
        cursor=0,
        skipped=[],
        downvotes={},
        kiosk_downvotes={},
        dj_memory=None,
        steering=None,
    )


async def play_station(
    db: AsyncSession, station: Station, *, lineup_id: int | None = None
) -> SourceState:
    """Make `station` the source, for the line-up with `lineup_id` if it's one's show. It starts
    with any songs it picked ahead of its show, or nothing yet, and radio.py tops it up."""
    await _set_aside(db)
    ready, station.ready = list(station.ready), []
    source = await db.merge(_empty(station_id=station.id, lineup_id=lineup_id, order=ready))
    await db.commit()
    return source


async def choose_requests_only(db: AsyncSession) -> None:
    """Nothing fills the gaps between requests, until someone picks a playlist or station."""
    await _set_aside(db)
    await db.merge(_empty())
    await db.commit()


async def give_back(db: AsyncSession, track_id: str) -> None:
    """A song taken from the source that won't play after all is next again."""
    source = await current_source(db)
    if source and source.cursor > 0 and source.order[source.cursor - 1] == track_id:
        source.cursor -= 1


async def current_source(db: AsyncSession) -> SourceState | None:
    """The playlist or station filling the gaps between requests, if any."""
    source = await db.get(SourceState, 1)
    return source if source and (source.playlist_id or source.station_id) else None


async def requests_only(db: AsyncSession) -> bool:
    """Whether someone chose to have nothing fill the gaps between requests."""
    source = await db.get(SourceState, 1)
    return source is not None and not (source.playlist_id or source.station_id or source.lineup_id)


async def _still_in(db: AsyncSession, source: SourceState) -> set[str] | None:
    """The songs still in a playing playlist, as songs can be taken out of it while it plays.
    None for a station, whose picks are all still in."""
    if source.playlist_id is None:
        return None
    return {entry.track_id for entry in await tracks_of(db, source.playlist_id)}


async def _played_lately(db: AsyncSession, source: SourceState) -> set[str]:
    """For a station, the songs it has lined up that played within the "recently played" time,
    in any version. A request can play a song the station picked a while ago, and the station
    shouldn't play it again straight after. A playlist keeps its own order, so it's empty for
    one."""
    if source.station_id is None:
        return set()
    since = time.time() - await get_pref(db, "recently_played_hours") * 3600
    played = select(Play.track_id).where(Play.played_at >= since)
    heard = {
        song_key(track) for track in await db.scalars(select(Track).where(Track.id.in_(played)))
    }
    ahead = await db.scalars(select(Track).where(Track.id.in_(source.order[source.cursor :])))
    return {track.id for track in ahead if song_key(track) in heard}


def _playable(track_id: str, still_in: set[str] | None, played: set[str]) -> bool:
    return (still_in is None or track_id in still_in) and track_id not in played


async def upcoming(db: AsyncSession, queued: set[str], count: int = UPCOMING) -> list[str]:
    """The source's next `count` songs, leaving out skipped ones, any already queued, and
    for a station, any played lately."""
    source = await current_source(db)
    if source is None:
        return []
    still_in = await _still_in(db, source)
    played = await _played_lately(db, source)
    found = []
    for track_id in source.order[source.cursor :]:
        playable = _playable(track_id, still_in, played)
        if playable and track_id not in source.skipped and track_id not in queued:
            found.append(track_id)
            if len(found) == count:
                break
    return found


async def take_next(db: AsyncSession, queued: set[str], *, restart: bool) -> str | None:
    """The source's next song, moving past it. At the end of a playlist, start it over if
    `restart`, otherwise stop playing it. A station that's run out of picks stays on, waiting
    for more. In a line-up a playlist always starts over, and stays on until its slot ends.
    None when there's nothing to take."""
    source = await current_source(db)
    if source is None:
        return None
    in_lineup = source.lineup_id is not None
    played = await _played_lately(db, source)
    for attempt in range(2):
        still_in = await _still_in(db, source)
        while source.cursor < len(source.order):
            track_id = source.order[source.cursor]
            source.cursor += 1
            playable = _playable(track_id, still_in, played)
            if playable and track_id not in source.skipped and track_id not in queued:
                await db.commit()
                return track_id
        if still_in is None:
            await db.commit()
            return None
        if attempt == 0 and (restart or in_lineup) and still_in:
            source.order = _order(
                [entry.track_id for entry in await tracks_of(db, source.playlist_id)],
                source.playlist.shuffle,
            )
            source.cursor, source.skipped, source.downvotes = 0, [], {}
            source.kiosk_downvotes = {}
            continue
        break
    if in_lineup:
        await db.commit()
        return None
    await db.delete(source)
    await db.commit()
    return None


async def thumb_down(
    db: AsyncSession, track_id: str, user_id: int, down: bool, threshold: int
) -> bool:
    """Record (or take back) a thumbs down on one of the source's upcoming songs. True when
    that's enough to skip it this time round."""
    source = await current_source(db)
    if source is None or track_id not in source.order[source.cursor :]:
        return False
    voters = set(source.downvotes.get(track_id, []))
    if down:
        voters.add(user_id)
    else:
        voters.discard(user_id)
    source.downvotes = {**source.downvotes, track_id: sorted(voters)}
    skipped = len(voters) + source.kiosk_downvotes.get(track_id, 0) >= -threshold
    if skipped and track_id not in source.skipped:
        source.skipped = [*source.skipped, track_id]
    await db.commit()
    return skipped
