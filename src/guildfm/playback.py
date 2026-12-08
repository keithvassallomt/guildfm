"""What GuildFM is doing with the speakers, and the commands that change it.

GuildFM is either driving the speakers (it put the music in the Sonos queue and is in control)
or it isn't. While driving, anything else showing up on the speakers means someone took over
from the Sonos or Spotify app; GuildFM then steps aside until an admin presses Play, or until the
speakers are playing GuildFM's queue again. Rooms that drop out of the group and sit there
stopped, as Sonos sometimes leaves them, it puts back.

GuildFM notes down what it put on the speakers, so after a restart it can tell whether they're
still playing its queue and carry on driving them. It keeps the speakers' queue short: a few
songs that have played, for Previous, the song on now and what's lined up after it. When the
speakers stop, Sonos goes back to the start of its queue; GuildFM keeps its own place instead.

The DJ's lines and jingles between songs go into the Sonos queue too, just before the song they
come before, so every room plays them in step. Once played, they come back out.
"""

import asyncio
import json
import logging
import threading
import time
from collections.abc import Awaitable, Callable
from dataclasses import asdict
from enum import StrEnum
from pathlib import Path
from typing import Any

from guildfm.live import LiveHub
from guildfm.speakers import (
    QueueItem,
    Room,
    Snapshot,
    SpeakersRefused,
    SpeakersUnavailable,
    SpeakerSystem,
    item_title,
    track_key,
)

log = logging.getLogger(__name__)

POLL_SECONDS = 1.0
OFFLINE_POLL_SECONDS = 5.0
FULL_EVERY = 5  # rooms and volumes are read on every fifth poll
GRACE_SECONDS = 4.0  # after a GuildFM command, the speakers take a moment to catch up
HEARTBEAT_SECONDS = 5.0  # state is re-sent at least this often, so positions stay fresh
RESTART_SECONDS = 5  # further into a song than this, Previous starts it again
KEEP_PLAYED = 3  # songs that have played kept on the speakers, so Previous can go back
CLIP_STOP_SECONDS = 10  # speakers stopping this soon after a clip was on stopped at its end
TAKE_BACK_READINGS = 3  # readings of the speakers back on GuildFM's queue before it drives them
# Full readings in a row of a room out of the group and stopped before GuildFM puts it back, so
# a room on its way to playing something else isn't caught in between.
DROPPED_READINGS = 2
# A song the speakers stop this few seconds in never really played. Sonos does that when it
# can't get songs from Spotify.
FAILED_START_SECONDS = 10
# Different songs in a row that won't start before GuildFM stops going on to new ones: it isn't
# the songs, the speakers can't start any. It waits, trying the same one again now and then.
FAILED_STARTS_TO_WAIT = 3
# A song the speakers stop by themselves further in than FAILED_START_SECONDS, with at least this
# many seconds still to go, was cut off partway through: GuildFM puts it back on where it stopped.
# From 2026-12-08 the office speakers cut songs off about 64 seconds after the last song ended,
# when a long break came between them, with minutes still to go (dev.md, Stage 32). Songs can end
# a little before the length the speakers give them, which mustn't count.
CUT_LEFT_SECONDS = 30
ACTIVE = ("PLAYING", "TRANSITIONING")


class Status(StrEnum):
    OFFLINE = "offline"  # no speakers answering
    STOPPED = "stopped"  # GuildFM isn't driving the speakers
    PLAYING = "playing"
    PAUSED = "paused"
    IDLE = "idle"  # driving, but GuildFM's queue has run out
    OVERRIDDEN = "overridden"  # someone took over from the Sonos or Spotify app


class NotInControl(Exception):
    """The command needs GuildFM to be driving the speakers."""


class NothingToPlay(Exception):
    """Play was pressed, but GuildFM hasn't queued anything."""


class CantGoBack(Exception):
    """Previous was pressed, but going back would jump over a song already lined up."""


def _in_place(snapshot: Snapshot, items: list[QueueItem]) -> bool:
    """Whether the speakers are on GuildFM's queue where it lines up with `items`: the song on
    them is the one GuildFM has at that place in the queue."""
    track, position = snapshot.track, snapshot.queue_position
    return bool(
        snapshot.playing_our_queue
        and track
        and position
        and position <= len(items)
        and items[position - 1].key == track_key(track.uri)
    )


def _listed(items: list[QueueItem]) -> str:
    """A queue in short, for the journal: Spotify track ids and clip file names."""
    names = (item.key.rsplit("%3a", 1)[-1].rsplit("/", 1)[-1] for item in items)
    return f"[{', '.join(names)}]"


TrackChange = Callable[[str | None, str | None], Awaitable[None]]
Source = Callable[[], Awaitable[list[QueueItem]]]


class PlaybackController:
    def __init__(
        self,
        speakers: SpeakerSystem,
        hub: LiveHub,
        clock: Callable[[], float] = time.monotonic,
        memory: Path | None = None,
    ) -> None:
        self._speakers = speakers
        self._hub = hub
        self._clock = clock
        self._memory = memory  # where GuildFM notes what it put on the speakers
        self._lock = asyncio.Lock()

        self._snapshot: Snapshot | None = None
        self._read_at = 0.0  # when `_snapshot` was read
        self._rooms: list[Room] = []
        self._error: str | None = None
        self._polls = 0

        self._in_control = False
        self._overridden = False
        # Paused, from GuildFM or the Sonos app. Speakers that stop after that, as they do when
        # they restart, haven't run out of GuildFM's queue, so nothing starts by itself until
        # Play, or until a song starts on the speakers.
        self._held = False
        # Moved to other speakers since GuildFM last drove them, so Play takes them over afresh.
        self._switched = False
        self._items: list[QueueItem] = []  # GuildFM's part of the Sonos queue, in order
        self._position = 1  # where in `_items` the speakers last were, 1-based
        # Clips in `_items`, by key: what each is ("dj", "jingle" or "announcement"), and the song
        # it comes before ("" for an announcement, which goes straight after the current track).
        self._clips: dict[str, tuple[str, str]] = {}
        # Whether the source asks for crossfade, and what the speakers were last set to (None
        # for not known).
        self._wants_crossfade = False
        self._crossfading: bool | None = None
        self._grace_until = 0.0
        self._mismatches = 0
        self._back_readings = 0  # in a row, of the speakers back on GuildFM's queue
        self._dropped: dict[str, int] = {}  # full readings in a row of each room stopped, out
        self._clip_heard_at = float("-inf")  # when the speakers were last read playing a clip
        # Songs in a row the speakers stopped as soon as they started, each once, in order.
        self._failed: list[str] = []
        self._skipped: str | None = None  # the song Skip was last pressed on
        # A song the speakers just cut off partway through, and how many seconds in, waiting to
        # be put back on; and the last one put back, which is let go if it's cut off again.
        self._cut: tuple[str, int] | None = None
        self._put_back: str | None = None

        self._last_compared: dict[str, Any] | None = None
        self._last_sent_at = float("-inf")
        self.on_track_change: list[TrackChange] = []
        # Told the song's key when the speakers stop it as soon as it started, and whether GuildFM
        # has just started waiting for them. Run before the change of song that comes with it, as
        # the speakers go back to the start of their queue.
        self.on_failed_start: list[Callable[[str, bool], Awaitable[None]]] = []
        # Run after every reading of the speakers, so the queue can keep them fed.
        self.on_poll: list[Callable[[], Awaitable[None]]] = []
        # What to play when GuildFM takes the speakers over with nothing of its own left.
        self.source: Source | None = None
        # Asked when Play finds nothing to play: whether something is on its way, such as a
        # 100% talk station's first talk, which takes the speakers once it's ready.
        self.warm_up: Callable[[], Awaitable[bool]] | None = None
        # Whether playback hours are open and when that next changes, kept up by the scheduler.
        self.hours: dict[str, Any] | None = None
        # An announcement, the DJ or a jingle is on the speakers. Set by the announcer.
        self.announcing = False
        self.dj_talking = False
        self.jingle = False
        # Who or what that is, when the announcer plays it straight away: the DJ's name, a talk
        # show's or jingle's title. One lined up in the queue carries it as its track title.
        self.clip_title: str | None = None
        # The avatars of whoever's talking in it, while the DJ is on: the same way.
        self.clip_avatars: list[str] = []
        # Playing in browsers instead of on the speakers (monitor mode).
        self.monitoring = False

    # Remembering what's on the speakers, for after a restart

    def _remember(self) -> None:
        if self._memory is None:
            return
        notes = {
            "driving": self._in_control,
            "overridden": self._overridden,
            "items": [asdict(item) for item in self._items],
            "clips": self._clips,
        }
        draft = self._memory.with_suffix(".tmp")
        draft.write_text(json.dumps(notes))
        draft.replace(self._memory)

    async def pick_up(self) -> bool:
        """At startup: if the speakers are still playing the queue GuildFM put on them before a
        restart, carry on driving them rather than starting out stopped. The same song has to be
        playing at the same place in the queue, so a queue built in the Sonos app isn't mistaken
        for GuildFM's. True when it picked them up. A takeover from the Sonos app, before the
        restart or while GuildFM was down, still counts as one afterwards."""
        try:
            notes = json.loads(self._memory.read_text()) if self._memory else None
        except OSError, ValueError:
            notes = None
        if not notes:
            return False
        self._overridden = bool(notes.get("overridden"))
        if not notes.get("driving") or not notes.get("items"):
            return False
        try:
            snapshot = await self._call(self._speakers.snapshot, True)
        except SpeakersUnavailable, SpeakersRefused:
            return False
        # Taken as the starting point, so the next reading doesn't count as a change of song.
        self._snapshot, self._rooms = snapshot, snapshot.rooms
        items = [QueueItem(**item) for item in notes["items"]]
        position = snapshot.queue_position
        track = snapshot.track
        if not _in_place(snapshot, items):
            # Something else is on the speakers, put there while GuildFM was down.
            ours = snapshot.playing_our_queue and (
                track is None or track_key(track.uri) in {item.key for item in items}
            )
            if not ours:
                self._overridden = True
                self._remember()
            return False
        self._items, self._position, self._in_control = items, position, True
        self._held = snapshot.transport not in ACTIVE
        self._clips = {key: tuple(clip) for key, clip in notes.get("clips", {}).items()}
        self._settle()  # the first readings can catch the speakers changing songs
        log.info("Picked the speakers back up where GuildFM left them")
        return True

    @property
    def current_key(self) -> str | None:
        """The song on the speakers, while GuildFM is driving them."""
        track = self._snapshot.track if self._snapshot else None
        return track_key(track.uri) if self._in_control and track else None

    @property
    def upcoming_keys(self) -> set[str]:
        """The songs GuildFM has lined up after the current one."""
        return {item.key for item in self._items[self._position :]} if self._in_control else set()

    # Reading the speakers

    async def _call(self, fn, *args):
        """Speaker calls block, so they run in a thread, one at a time."""
        async with self._lock:
            return await asyncio.to_thread(fn, *args)

    async def run(self) -> None:
        while True:
            try:
                await self.poll(full=self._polls % FULL_EVERY == 0)
                for callback in self.on_poll:
                    await callback()
            except Exception:
                log.exception("Reading the speakers failed")
            self._polls += 1
            await asyncio.sleep(OFFLINE_POLL_SECONDS if self._error else POLL_SECONDS)

    async def poll(self, full: bool = False) -> None:
        previous = self._snapshot
        try:
            snapshot = await self._call(self._speakers.snapshot, full or not self._rooms)
        except SpeakersUnavailable as error:
            if self._error is None:
                log.info("Lost the speakers: %s", error)
            self._error = str(error)
            await self._publish()
            return
        if self._error:
            log.info("The speakers are answering again")
        self._error = None
        self._snapshot, self._read_at = snapshot, self._clock()
        if snapshot.rooms:
            self._rooms = snapshot.rooms
        self._follow(snapshot)
        if snapshot.transport in ACTIVE:
            self._held = False
        elif snapshot.transport == "PAUSED_PLAYBACK" and self._in_control:
            self._held = True
        moved = previous and previous.transport != snapshot.transport
        if moved and not {previous.transport, snapshot.transport} <= set(ACTIVE):
            # Stopping and pausing, and starting again, but not the moment between two songs.
            log.info(
                "The speakers went from %s to %s: %s",
                previous.transport,
                snapshot.transport,
                self.where(),
            )
        if snapshot.transport in ACTIVE and self.current_key in self._clips:
            self._clip_heard_at = self._clock()
        self._played_through(snapshot)
        failed = self._failed_start(previous, snapshot)
        cut = self._cut_off(previous, snapshot)
        await self._trim()
        await self._fit_crossfade()
        await self._bring_back(snapshot)

        if failed:
            for callback in self.on_failed_start:
                await callback(*failed)
        before = previous.track.uri if previous and previous.track else None
        after = snapshot.track.uri if snapshot.track else None
        # A song cut off isn't over: the speakers going back to the start of their queue isn't
        # a change of song while it waits to go back on.
        if before != after and not cut:
            for callback in self.on_track_change:
                await callback(before, after)
        await self._publish()

    def _is_ours(self, snapshot: Snapshot) -> bool:
        if not snapshot.playing_our_queue:
            return False
        if snapshot.track is None:
            return True
        return track_key(snapshot.track.uri) in {item.key for item in self._items}

    def _follow(self, snapshot: Snapshot) -> None:
        """Keep track of where GuildFM's queue has got to, and notice outside takeovers."""
        if not self._in_control:
            self._mismatches = 0
            self._take_back(snapshot)
            return
        if self._is_ours(snapshot):
            self._mismatches = 0
            # Stopped, the speakers go back to the start of their queue: GuildFM keeps its place.
            if snapshot.queue_position and snapshot.transport != "STOPPED":
                self._position = snapshot.queue_position
            return
        if self._clock() < self._grace_until:
            return
        # Two readings in a row, so a speaker mid-change doesn't count as a takeover.
        self._mismatches += 1
        log.info(
            "Not GuildFM's queue on the speakers: %s, %s, %s",
            snapshot.transport,
            snapshot.media_uri or "no media",
            snapshot.track.uri if snapshot.track else "no track",
        )
        if self._mismatches >= 2:
            log.info("Someone took over the speakers, so GuildFM stepped aside")
            self._in_control = False
            self._overridden = True
            self._mismatches = 0
            self._remember()

    def _take_back(self, snapshot: Snapshot) -> None:
        """After a takeover, drive the speakers again once they're playing GuildFM's queue where
        it lines up: the takeover wasn't one, or someone put GuildFM's queue back on from the
        Sonos app. Not while they're paused or stopped, which someone may want."""
        back = (
            self._overridden and snapshot.transport in ACTIVE and _in_place(snapshot, self._items)
        )
        self._back_readings = self._back_readings + 1 if back else 0
        if self._back_readings < TAKE_BACK_READINGS:
            return
        self._back_readings = 0
        self._in_control, self._overridden = True, False
        self._position = snapshot.queue_position
        self._remember()
        log.info("The speakers are back on GuildFM's queue, so it's driving them again")

    async def _bring_back(self, snapshot: Snapshot) -> None:
        """While driving, put rooms back in the group once they've sat stopped outside it for a
        few seconds, but only when the group has come apart, leaving the room GuildFM plays to
        on its own. Sonos sometimes splits the group up like that by itself, which leaves the
        other rooms silent. A room taken out while the rest stay together was someone's choice,
        such as a soundbar on its way to the TV, so it stays out. Rooms on the TV or
        playing something else are left alone either way. Only full readings have the rooms."""
        if not snapshot.rooms:
            return
        apart = sum(room.in_group for room in snapshot.rooms) == 1
        if not self._in_control or not apart:
            self._dropped = {}
            return
        out = [room for room in snapshot.rooms if room.idle and not room.on_tv]
        self._dropped = {room.uid: self._dropped.get(room.uid, 0) + 1 for room in out}
        back = [room for room in out if self._dropped[room.uid] >= DROPPED_READINGS]
        if not back:
            return
        names = ", ".join(room.name for room in back)
        try:
            await self._call(self._speakers.rejoin, [room.uid for room in back])
        except SpeakersUnavailable, SpeakersRefused:
            log.warning("Couldn't put %s back in the group", names, exc_info=True)
            return
        for room in back:
            del self._dropped[room.uid]
        log.info("%s dropped out of the group, so GuildFM put them back", names)

    def _failed_start(
        self, previous: Snapshot | None, snapshot: Snapshot
    ) -> tuple[str, bool] | None:
        """The song GuildFM was at, if the speakers just stopped it a few seconds after it
        started, and whether that makes GuildFM start waiting for them. The song never really
        played, so GuildFM's place goes back to before it, where it's lined up again rather than
        over. Not when Skip stopped it."""
        if not self._in_control or snapshot.transport != "STOPPED" or not previous:
            return None
        track = previous.track
        if previous.transport not in ACTIVE or track is None:
            return None
        if not 0 < self._position <= len(self._items):
            return None
        key = self._items[self._position - 1].key
        if key in self._clips or key == self._skipped or track_key(track.uri) != key:
            return None
        if track.position >= FAILED_START_SECONDS:
            return None
        new = key not in self._failed
        if new:
            self._failed.append(key)
        self._position -= 1
        self._remember()
        log.warning(
            "%s stopped %ss after it started, so it didn't play (%s different songs in a row): %s",
            track.title,
            track.position,
            len(self._failed),
            self.where(),
        )
        # Once, as GuildFM starts waiting: the same song failing on each try doesn't count again.
        began_waiting = new and len(self._failed) == FAILED_STARTS_TO_WAIT
        if began_waiting:
            log.warning("The speakers won't start any songs, so GuildFM is waiting for them")
        return key, began_waiting

    def _cut_off(self, previous: Snapshot | None, snapshot: Snapshot) -> bool:
        """Whether the speakers just stopped the song GuildFM was at by themselves, partway
        through, with nothing lined up after it. It's noted to go back on where it stopped
        (`put_back`). Not a song they stopped as it started (a failed start) or near its end, nor
        one after Skip, nor a clip. One cut off again after going back on is let go, so GuildFM
        goes on to the next song instead."""
        if snapshot.transport in ACTIVE:
            self._cut = None
            if self.current_key != self._put_back:
                self._put_back = None
        track = previous.track if previous else None
        if not self._in_control or snapshot.transport != "STOPPED" or track is None:
            return False
        if previous.transport not in ACTIVE or not 0 < self._position == len(self._items):
            return False
        key = self._items[self._position - 1].key
        if key in self._clips or key == self._skipped or track_key(track.uri) != key:
            return False
        left = (track.duration or 0) - track.position
        if track.position < FAILED_START_SECONDS or left < CUT_LEFT_SECONDS:
            return False
        leading = previous.coordinator_name or "the speakers"
        if key == self._put_back:
            log.warning(
                "The speakers cut %s off again, %ss in, so GuildFM goes on (%s leading): %s",
                track.title,
                track.position,
                leading,
                self.where(),
            )
            return False
        self._cut = (key, track.position)
        log.warning(
            "The speakers cut %s off %ss in, %ss before its end, so it goes back on where it "
            "stopped (%s leading): %s",
            track.title,
            track.position,
            left,
            leading,
            self.where(),
        )
        return True

    async def put_back(self) -> bool:
        """Put the song the speakers just cut off back on where it stopped. False when there's
        none, or it couldn't go back on: GuildFM then goes on to the next song."""
        cut, self._cut = self._cut, None
        if cut is None or self.status != Status.IDLE or not 0 < self._position <= len(self._items):
            return False
        key, at = cut
        if self._items[self._position - 1].key != key:
            return False
        try:
            await self._call(self._speakers.play_position, self._position, at)
        except (SpeakersUnavailable, SpeakersRefused) as error:
            log.warning("Couldn't put a song that was cut off back on: %s", error)
            return False
        self._put_back = key
        self._settle()
        await self.poll()
        return True

    def _played_through(self, snapshot: Snapshot) -> None:
        """A song of GuildFM's playing well past its start means the speakers can play again."""
        track = snapshot.track
        if not self._failed or snapshot.transport != "PLAYING" or track is None:
            return
        if self.current_key in self._clips or track.position < FAILED_START_SECONDS:
            return
        if len(self._failed) >= FAILED_STARTS_TO_WAIT:
            log.info("The speakers are playing songs again")
        self._failed = []

    async def _trim(self) -> None:
        """Take what has played off the speakers: clips straight away, so Previous goes back a
        song rather than to the DJ, and songs once a few more have. The speakers can't wander
        back through the day, and the queue in the Sonos app stays short."""
        if not self._in_control or (self._snapshot and self._snapshot.transport == "STOPPED"):
            return
        before = range(min(self._position - 1, len(self._items)))
        clips = [index for index in before if self._items[index].key in self._clips]
        songs = [index for index in before if self._items[index].key not in self._clips]
        played = clips + songs[: max(0, len(songs) - KEEP_PLAYED)]
        for index in sorted(played, reverse=True):
            try:
                await self._call(self._speakers.remove, index + 1)
            except SpeakersUnavailable, SpeakersRefused:
                log.warning("Couldn't take what has played off the speakers", exc_info=True)
                break
            self._clips.pop(self._items.pop(index).key, None)
            self._position -= 1
        if played:
            self._remember()

    def _stray(self, keep: set[str]) -> list[int]:
        """Where songs come after the current one in GuildFM's copy of the speakers' queue,
        other than `keep` and the clips."""
        return [
            index
            for index in range(self._position, len(self._items))
            if self._items[index].key not in keep and self._items[index].key not in self._clips
        ]

    async def clear_ahead(self, keep: set[str]) -> None:
        """Take songs off the speakers that come after the current one but that GuildFM hasn't
        lined up, leaving `keep` and the clips. They're songs that had played, which the speakers
        went back to. Their queue is read first: songs only in GuildFM's copy of it, which the
        speakers lost along the way, just come out of the copy."""
        if not self._in_control or not self._stray(keep):
            return
        try:
            await self._match_queue()
        except SpeakersUnavailable, SpeakersRefused:
            log.warning("Couldn't read the speakers' queue", exc_info=True)
            return
        removed = 0
        for index in reversed(self._stray(keep)):
            try:
                await self._call(self._speakers.remove, index + 1)
            except SpeakersUnavailable, SpeakersRefused:
                log.warning("Couldn't take a stray song off the speakers", exc_info=True)
                break
            del self._items[index]
            removed += 1
        if removed:
            log.info("Took %s songs that had played back off the speakers", removed)
            self._remember()

    @property
    def in_control(self) -> bool:
        return self._in_control and not self._error

    @property
    def cant_start(self) -> bool:
        """Whether the speakers won't start any songs just now: several different ones in a row
        stopped as soon as they started. GuildFM then waits instead of going on to new ones."""
        return len(self._failed) >= FAILED_STARTS_TO_WAIT

    @property
    def previous_action(self) -> str | None:
        """What Previous does now: "back" to the song before near the start of a song, as on
        any music player, or "restart" this one. None while GuildFM isn't driving, or when
        going back would jump over a song already lined up after this one: that song would
        then play in between with no place in the queue."""
        if not self._in_control:
            return None
        track = self._snapshot.track if self._snapshot else None
        early = track is None or track.position <= RESTART_SECONDS
        if not early or self._position == 1:
            return "restart"
        return "back" if len(self._items) <= self._position else None

    @property
    def time_left(self) -> int | None:
        """Seconds left in the current track, or None when the speakers don't know."""
        track = self._snapshot.track if self._snapshot else None
        if track is None or not track.duration:
            return None
        return max(0, track.duration - track.position)

    @property
    def stopped_after_clip(self) -> bool:
        """Whether the speakers stopped as one of GuildFM's clips ended. Sonos often does that
        at the end of the DJ, instead of going on to the song after it."""
        recent = self._clock() - self._clip_heard_at <= CLIP_STOP_SECONDS
        return self.status == Status.IDLE and recent

    @property
    def position(self) -> int:
        """Where in GuildFM's queue the speakers are, 1-based."""
        return self._position

    def where(self) -> str:
        """Where the speakers and GuildFM have got to, for the journal."""
        snapshot = self._snapshot
        track = snapshot.track if snapshot else None
        speakers = (
            f"speakers at {snapshot.queue_position or '-'} ({track.title if track else 'no track'})"
            if snapshot
            else "speakers not read yet"
        )
        return (
            f"{speakers}; GuildFM {self.status.value}, at {self._position} of "
            f"{_listed(self._items)}"
        )

    def seconds_left(self) -> float | None:
        """Like `time_left`, but counting on from when the speakers were last read."""
        left = self.time_left
        if left is None or self._snapshot.transport not in ACTIVE:
            return left
        return max(0.0, left - (self._clock() - self._read_at))

    @property
    def status(self) -> Status:
        if self._error:
            return Status.OFFLINE
        if self._overridden:
            return Status.OVERRIDDEN
        if not self._in_control or self._snapshot is None:
            return Status.STOPPED
        if self._snapshot.transport in ACTIVE:
            return Status.PLAYING
        if self._snapshot.transport == "PAUSED_PLAYBACK" or self._held:
            return Status.PAUSED
        return Status.IDLE

    def state(self) -> dict[str, Any]:
        snapshot = self._snapshot
        track = snapshot.track if snapshot else None
        clip = self._clips.get(self.current_key or "")
        lined_up = (
            next((item for item in self._items if item.key == self.current_key), None)
            if clip
            else None
        )
        return {
            "status": self.status.value,
            "error": self._error,
            "coordinator": snapshot.coordinator_name if snapshot else None,
            "track": None
            if track is None
            else {
                "title": track.title,
                "artist": track.artist,
                "album": track.album,
                "art_url": track.art_url,
                "duration": track.duration,
                "position": track.position,
                "ours": track_key(track.uri) in {item.key for item in self._items},
                # Whether the speakers are playing it, whoever put it on: GuildFM can be
                # stopped while someone else's music plays.
                "playing": snapshot.transport in ACTIVE,
            },
            "previous": self.previous_action,
            # Shown while GuildFM waits for the speakers, including during each try.
            "cant_start": self.cant_start and self.status in (Status.IDLE, Status.PLAYING),
            "announcing": self.announcing or (clip is not None and clip[0] == "announcement"),
            "dj_talking": self.dj_talking or (clip is not None and clip[0] == "dj"),
            "jingle": self.jingle or (clip is not None and clip[0] == "jingle"),
            # Who's talking or what's playing, for screens that show it in place of a song.
            "clip_title": self.clip_title or (item_title(lined_up) if lined_up else None),
            # Their faces, for Now Playing to show in place of GuildFM's logo.
            "clip_avatars": self.clip_avatars or (list(lined_up.avatars) if lined_up else []),
            "group_volume": snapshot.group_volume if snapshot else None,
            "rooms": [asdict(room) for room in self._rooms],
            "hours": self.hours,
            "monitor": self.monitoring,
        }

    async def publish(self) -> None:
        """Broadcast the state now, such as when an announcement starts or ends."""
        self._last_compared = None
        await self._publish()

    async def _publish(self) -> None:
        """Broadcast the state when something other than the play position changed."""
        state = self.state()
        compared = {**state, "track": state["track"] and {**state["track"], "position": None}}
        now = self._clock()
        if compared != self._last_compared or now - self._last_sent_at >= HEARTBEAT_SECONDS:
            self._last_compared = compared
            self._last_sent_at = now
            await self._hub.broadcast("playback", state)

    # Commands

    def _settle(self) -> None:
        self._grace_until = self._clock() + GRACE_SECONDS
        self._mismatches = 0

    def _require_control(self) -> None:
        if not self._in_control:
            raise NotInControl

    async def play(self) -> None:
        """Resume, or take the speakers back and carry on from where GuildFM left off."""
        snapshot = self._snapshot
        # After a Stop, the speakers may still hold GuildFM's queue, paused where it was.
        untouched = bool(snapshot and self._items and self._is_ours(snapshot))
        resume = self._in_control or (untouched and not self._switched)
        # Stopped, the speakers went back to the start of their queue: GuildFM goes on from its
        # own place instead, with what it has lined up, or else what's next from the source.
        stopped = bool(snapshot and snapshot.transport == "STOPPED")
        if resume and stopped and snapshot.track and self._position < len(self._items):
            await self._call(self._speakers.play_position, self._position + 1)
        elif resume and not stopped:
            await self._call(self._speakers.play)
        else:
            remaining = [] if resume and stopped else self._items[self._position - 1 :]
            if not remaining and self.source:
                remaining = await self.source()
            if not remaining and self.warm_up and await self.warm_up():
                # An all-talk station opens with a song, or else its talk starts when it's ready.
                remaining = await self.source() if self.source else []
                if not remaining:
                    return
            if not remaining:
                raise NothingToPlay
            await self._call(self._speakers.take_over, remaining)
            self._items, self._position = remaining, 1
            keys = {item.key for item in remaining}
            self._clips = {key: clip for key, clip in self._clips.items() if key in keys}
        self._in_control, self._overridden, self._switched = True, False, False
        self._held = False
        self._remember()
        self._settle()
        await self.poll()

    async def pause(self) -> None:
        self._require_control()
        if self._snapshot and self._snapshot.transport in ACTIVE:
            await self._call(self._speakers.pause)
        self._held = True
        self._settle()
        await self.poll()

    async def skip(self) -> None:
        self._require_control()
        # Skipping the last song stops the speakers, which isn't a song failing to start.
        self._skipped = self.current_key
        await self._call(self._speakers.skip)
        self._settle()
        await self.poll()

    async def previous(self, action: str | None) -> None:
        """Carry out `previous_action`, read beforehand so the queue can get ready for it."""
        self._require_control()
        if action is None:
            raise CantGoBack
        position = self._position - 1 if action == "back" else self._position
        await self._call(self._speakers.play_position, position)
        self._settle()
        await self.poll()

    async def resume_after_break(self, ended: int) -> None:
        """Carry on after an announcement between songs: the song after the one at `ended`,
        from its start, or the end of that one if nothing follows it."""
        self._require_control()
        if ended < len(self._items):
            await self._call(self._speakers.play_position, ended + 1)
        else:
            await self._call(self._speakers.play)
        self._held = False
        self._settle()
        await self.poll()

    async def stop(self) -> None:
        """Silence the speakers and stop driving them, whoever was playing."""
        if self._snapshot and self._snapshot.transport in ACTIVE:
            await self._call(self._speakers.pause)
        self._in_control, self._overridden, self._held = False, False, False
        self._failed = []
        self._remember()
        await self.poll()

    async def use(self, speakers: SpeakerSystem, monitoring: bool) -> None:
        """Play through `speakers` from now on: the Sonos system, or the monitor that plays in
        browsers. Whatever GuildFM was playing stops, and Play carries on from the same song in
        the new place."""
        if self._in_control and self._snapshot and self._snapshot.transport in ACTIVE:
            try:
                await self._call(self._speakers.pause)
            except SpeakersUnavailable, SpeakersRefused:
                log.warning("Couldn't pause the speakers on the way out", exc_info=True)
        async with self._lock:  # so no call to the old speakers is still under way
            self._speakers = speakers
        self.monitoring = monitoring
        self._in_control = self._overridden = self._held = False
        self._crossfading = None
        self._failed = []
        self._switched = True
        self._snapshot, self._rooms, self._error, self._mismatches = None, [], None, 0
        self._remember()
        # The starting point, read without counting as a change of song.
        try:
            snapshot = await self._call(self._speakers.snapshot, True)
        except SpeakersUnavailable as error:
            self._error = str(error)
        else:
            self._snapshot, self._read_at, self._rooms = snapshot, self._clock(), snapshot.rooms
        await self.publish()

    def _next_slot(self) -> int:
        """Where the next thing goes on the speakers: straight after the current track and any
        announcements waiting to play after it."""
        index = self._position
        while (
            index < len(self._items)
            and self._clips.get(self._items[index].key, ("", ""))[0] == "announcement"
        ):
            index += 1
        return index + 1

    async def queue_next(self, item: QueueItem) -> None:
        """Line `item` up to play after the current track, and after any announcement waiting."""
        self._require_control()
        position = await self._call(self._speakers.add_at, item, self._next_slot())
        self._items.insert(position - 1, item)
        self._remember()

    @property
    def anything_ahead(self) -> bool:
        """Whether anything is lined up on the speakers after the current track."""
        return self._in_control and self._position < len(self._items)

    async def queue_talk(self, item: QueueItem, start: bool) -> None:
        """Line up a 100% talk station's talk after everything else on the speakers, there being
        no song for it to go before; with `start`, play it now, nothing being on, taking the
        speakers over if need be."""
        if start:
            await self.play_now(item)
        else:
            self._require_control()
            position = await self._call(self._speakers.add_at, item, len(self._items) + 1)
            self._items.insert(position - 1, item)
        self._clips[item.key] = ("dj", "")
        self._remember()

    async def queue_announcement(self, item: QueueItem) -> None:
        """Line the clip `item` up to play straight after the current track, ahead of the next
        song and its jingle and DJ, and after any announcement already waiting there."""
        self._require_control()
        position = await self._call(self._speakers.add_at, item, self._next_slot())
        self._items.insert(position - 1, item)
        self._clips[item.key] = ("announcement", "")
        self._remember()
        await self._fit_crossfade()

    async def play_again(self, item: QueueItem) -> bool:
        """Have stopped speakers try the lined-up `item` once more, at its place in their queue
        as they have it. False if it isn't on them any more."""
        self._require_control()
        await self._match_queue()
        ahead = range(self._position, len(self._items))
        index = next((i for i in ahead if self._items[i].key == item.key), None)
        if index is None:
            return False
        await self._call(self._speakers.play_position, index + 1)
        self._settle()
        await self.poll()
        return True

    async def _match_queue(self) -> None:
        """Read the speakers' queue, and if GuildFM's copy has drifted from it, take theirs, so
        a position GuildFM sends them is the one it means. GuildFM's place stays with the song
        it was at, or the nearest one before it that's still there."""
        real = await self._call(self._speakers.queued)
        keys = [item.key for item in real]
        if keys == [item.key for item in self._items]:
            return
        log.warning(
            "GuildFM's copy of the speakers' queue was out of step: it had %s, at %s, and the "
            "speakers have %s",
            _listed(self._items),
            self._position,
            _listed(real),
        )
        place = 0  # before the start, when none of it is still there
        for item in reversed(self._items[: self._position]):
            places = [n for n, key in enumerate(keys, 1) if key == item.key]
            if places:
                place = min(places, key=lambda n: abs(n - self._position))
                break
        known = {item.key: item for item in self._items}
        self._items = [known.get(item.key, item) for item in real]
        self._position = place
        self._clips = {key: clip for key, clip in self._clips.items() if key in keys}
        self._remember()

    async def queue_before(self, item: QueueItem, key: str, kind: str) -> bool:
        """Line the clip `item` up to play just before the song `key`, which is lined up after
        the current track. `kind` is "dj" or "jingle". False if that song isn't lined up."""
        self._require_control()
        upcoming = range(self._position, len(self._items))
        index = next((i for i in upcoming if self._items[i].key == key), None)
        if index is None:
            return False
        position = await self._call(self._speakers.add_at, item, index + 1)
        self._items.insert(position - 1, item)
        self._clips[item.key] = (kind, key)
        self._remember()
        await self._fit_crossfade()
        return True

    def clip_before(self, key: str) -> QueueItem | None:
        """The DJ's line or jingle lined up straight before the song `key`, if neither has
        started yet."""
        upcoming = range(self._position, len(self._items))
        index = next((i for i in upcoming if self._items[i].key == key), None)
        if index is None or index - 1 < self._position:
            return None
        before = self._items[index - 1]
        clip = self._clips.get(before.key)
        return before if clip and clip[0] in ("dj", "jingle") and clip[1] == key else None

    async def unqueue(self, item: QueueItem) -> None:
        """Take `item` back off the speakers, if it's still to come, with any clips lined up to
        play just before it."""
        self._require_control()
        # Everything after the current track, latest first.
        for index in range(len(self._items) - 1, self._position - 1, -1):
            if self._items[index].key == item.key:
                first = index
                while (
                    first > self._position
                    and self._clips.get(self._items[first - 1].key, ("", ""))[1] == item.key
                ):
                    first -= 1
                for doomed in range(index, first - 1, -1):
                    await self._call(self._speakers.remove, doomed + 1)
                    self._clips.pop(self._items.pop(doomed).key, None)
                self._remember()
                return

    async def play_now(self, item: QueueItem) -> None:
        """Play `item` straight away, taking the speakers over if GuildFM isn't driving them."""
        if self._in_control:
            # After GuildFM's place, not wherever stopped speakers went back to.
            position = await self._call(self._speakers.add_at, item, self._position + 1)
            self._items.insert(position - 1, item)
            await self._call(self._speakers.play_position, position)
        else:
            await self._call(self._speakers.take_over, [item])
            self._items, self._position, self._clips = [item], 1, {}
        self._in_control, self._overridden, self._switched = True, False, False
        self._held = False
        self._remember()
        self._settle()
        await self.poll()

    async def play_clip(self, uids: list[str] | None, url: str) -> list[str]:
        """Play the MP3 at `url` over whatever is on, in the rooms with `uids`, or every room for
        None, each at its own volume. Rooms on the TV are left out. Rooms go at the same time,
        outside the lock, so polling carries on. Returns the names of the rooms it played in.
        In monitor mode the browser plays it, whichever rooms it was for."""
        everywhere = uids is None or self.monitoring
        rooms = [r for r in self._rooms if not r.on_tv and (everywhere or r.uid in uids)]
        if not rooms:
            raise SpeakersUnavailable("None of its rooms can play it: they're off or on the TV.")
        # The rooms connect, then start together, so they're in step.
        start = threading.Barrier(len(rooms))
        results = await asyncio.gather(
            *(
                asyncio.to_thread(self._speakers.play_clip, r.uid, url, r.volume, start)
                for r in rooms
            ),
            return_exceptions=True,
        )
        played = [room.name for room, result in zip(rooms, results, strict=True) if result is None]
        for room, result in zip(rooms, results, strict=True):
            if isinstance(result, Exception):
                log.warning("Couldn't play a clip in %s: %s", room.name, result)
        if not played:
            failure = next(result for result in results if result is not None)
            if isinstance(failure, SpeakersUnavailable | SpeakersRefused):
                raise failure
            raise SpeakersUnavailable(f"The speakers couldn't play it: {failure}")
        return played

    async def own_address(self) -> str:
        """This machine's address on the speakers' network."""
        return await self._call(self._speakers.own_address)

    async def set_crossfade(self, on: bool) -> None:
        """Have the speakers fade each song into the next, or not, while GuildFM drives them.
        Never into or out of a clip, though: see `_fit_crossfade`."""
        self._wants_crossfade = on
        await self._fit_crossfade()

    async def _fit_crossfade(self) -> None:
        """Crossfade as the source asks, except while a clip is on or still to come. Sonos fades
        for ten seconds or more, longer than most clips, so the DJ, a jingle or an announcement
        would play under the songs either side. It comes back on once the song after the last
        clip is playing. Someone else's music keeps its own setting."""
        if not self._in_control:
            self._crossfading = None
            return
        ahead = self._items[max(self._position - 1, 0) :]
        on = self._wants_crossfade and not any(item.key in self._clips for item in ahead)
        if on == self._crossfading:
            return
        try:
            await self._call(self._speakers.set_crossfade, on)
        except SpeakersUnavailable, SpeakersRefused:
            log.warning("Couldn't change the speakers' crossfade", exc_info=True)
            return
        self._crossfading = on

    async def set_group_volume(self, volume: int) -> None:
        await self._call(self._speakers.set_group_volume, volume)
        await self.poll(full=True)

    async def set_room_volume(self, uid: str, volume: int) -> None:
        await self._call(self._speakers.set_room_volume, uid, volume)
        await self.poll(full=True)
