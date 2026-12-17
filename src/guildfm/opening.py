"""The start of the day: GuildFM opens afresh, rather than carrying on from the evening before.

Closing time pauses the speakers with whatever was on them: the rest of the last song, and
often the DJ's next line and the song after it. Play carries on from there, which is right after
a Stop during the day, but not the next morning, when that line was written for the evening
("nearly six"). So at opening time what the evening left goes, and the day opens with one of
GuildFM's own idents and the DJ's welcome, then the first song: requests first, as always,
otherwise the line-up's show or the station that's on. Both are made a few minutes before
opening time (PREPARE_SECONDS, in schedule.py), so they're ready on the hour. Without them, as
with a playlist on, or when they weren't ready in time, the day starts with the first song.
"""

import asyncio
import contextlib
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

from guildfm.announcements import Announcer
from guildfm.dj import DJ
from guildfm.jingles import JinglePlayer
from guildfm.playback import PlaybackController
from guildfm.queue import QueueEngine
from guildfm.speakers import QueueItem

log = logging.getLogger(__name__)

# An opening made ready this long before it's used is let go: its welcome would be out of date.
KEPT = timedelta(minutes=30)


@dataclass(frozen=True)
class Ready:
    at: datetime  # the opening time it was made for
    song: QueueItem  # the day's first song, locked in
    clip: tuple[QueueItem, str] | None  # the ident and the DJ's line, and what kind of clip


class DayOpening:
    def __init__(
        self,
        queue: QueueEngine,
        controller: PlaybackController,
        dj: DJ,
        jingles: JinglePlayer,
        announcer: Announcer,
    ) -> None:
        self._queue = queue
        self._controller = controller
        self._dj = dj
        self._jingles = jingles
        self._announcer = announcer
        self._for: datetime | None = None  # the opening time being made ready for
        self._task: asyncio.Task[Ready | None] | None = None

    def prepare(self, at: datetime, ahead: float) -> None:
        """Get the opening at `at`, `ahead` seconds from now, ready in the background. Asked on
        every check until then, it starts over only if there was nothing to play last time,
        such as a station still picking its first songs."""
        task = self._task
        if self._for == at and task and (not task.done() or _result(task) is not None):
            return
        self._for = at
        self._task = asyncio.create_task(self._make(at, ahead))

    async def _make(self, at: datetime, ahead: float) -> Ready | None:
        try:
            first = await self._queue.start_afresh(ahead)
        except Exception:
            log.exception("Couldn't line up the day's first song")
            return None
        if first is None:
            return None
        entry_id, song, until = first
        clip = None
        try:
            jingle = await self._jingles.day_opening(song.key)
            line = await self._dj.open_day(entry_id, song.key, until, at)
            clip = await self._announcer.opening(jingle, line)
        except Exception:
            log.exception("Couldn't make the day's opening, so it starts with the first song")
        return Ready(at, song, clip)

    async def open(self, now: datetime) -> None:
        """Opening time: start the day afresh, with the ident and the DJ's line if they're
        ready. Raises NothingToPlay with nothing to play yet, to be asked again."""
        task, ready = self._task, None
        if task and task.done():
            ready = _result(task)
        elif task:
            task.cancel()  # not ready in time: the day opens without it
            with contextlib.suppress(asyncio.CancelledError):
                await task
            self._task = None
        if ready and abs(now - ready.at) > KEPT:
            ready = None
        if ready and ready.clip:
            await self._controller.start_with(*ready.clip, ready.song)
        else:
            if ready is None:
                await self._queue.start_afresh(0)
            await self._controller.play_afresh()
        self._task, self._for = None, None

    async def settle(self) -> None:
        """Wait for the opening being made. For tests."""
        if self._task:
            await asyncio.wait([self._task])

    async def close(self) -> None:
        """Stop making an opening, before the database closes."""
        if self._task and not self._task.done():
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task


def _result(task: asyncio.Task[Ready | None]) -> Ready | None:
    return None if task.cancelled() else task.result()
