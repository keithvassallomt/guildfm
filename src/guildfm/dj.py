"""The DJ: a voice on an AI station that introduces songs, comments on them and gives shout-outs
for requests, in the station's personality and voice.

GuildFM asks the DJ about each song as it's lined up on the speakers, about a minute and a half
before the current one ends. The DJ talks every so many songs or minutes, as the station says,
and for every request while announcing requests is on, without a name if the person who asked
opted out.
The AI writes the line, which plays between the songs from the Sonos queue, so every room hears
it in step. It never goes over music: Sonos plays a clip over the music one room at a time, with
no way to start the rooms together, so they echo. Lines go through the announcer, so
announcements always go first.

While ElevenLabs is out of credits, or fails, a stand-in covers for a DJ with an ElevenLabs
voice, in an OpenAI one (standins.py).
"""

import asyncio
import logging
import math
import time
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from guildfm.ai import AIClient, AIError, object_schema
from guildfm.announcements import Announcer, Spoken
from guildfm.awareness import Awareness, clock_line
from guildfm.listener import Listener, brief
from guildfm.models import (
    AnnounceMode,
    DJStyle,
    EntryState,
    PickNote,
    Play,
    QueueEntry,
    Role,
    StandIn,
    TalkUnit,
    Track,
)
from guildfm.place import placed
from guildfm.playlists import current_source
from guildfm.prefs import get_pref
from guildfm.queue import in_state, tallies
from guildfm.speech import Clip, SpeechClient, SpeechError, is_eleven
from guildfm.standins import STAND_INS, covering, excuse
from guildfm.steering import owned_up, to_own_up
from guildfm.talk import talks

log = logging.getLogger(__name__)

RECENT_LINES = 3  # what the DJ said lately, so it doesn't repeat itself
HISTORY_DAYS = 7  # how far back the DJ looks at what's played and who asked for it
ROUND_REQUESTS = 10  # the DJ hears someone's request count only on their 10th, 20th and so on
# Credits left in the ElevenLabs account below which a stand-in covers without trying it: about
# a line's worth.
STAND_IN_BELOW = 500

INSTRUCTIONS = placed(
    "You are {dj}, the DJ on {station}, a radio station playing over the speakers at {place}. "
    "Your personality: {personality}\n\n"
    "Write what you say next. {speech} Never make up facts about a song or an artist; leave "
    "trivia out if you aren't sure of it. Be respectful about sad news. "
    "You can comment on requests and the people who make them: if it suits your personality, "
    "a little good-natured teasing about a repeat request or a guilty pleasure is welcome. Keep "
    "it about the music, and never be mean. {style}"
)
PLAIN = (
    "It's read out by text to speech, so write it the way you'd say it: no stage directions, "
    "sound effects, emoji or hashtags."
)
# For an ElevenLabs voice, which understands audio tags.
TAGGED = (
    "It's read out by an expressive text to speech voice, so write it the way you'd say it. You "
    "can steer how it's said with an audio tag in square brackets before the words it's for, "
    "such as [laughs], [chuckles], [sighs], [excited], [whispers] or [sarcastic]. Use one or two "
    "at most, only where they suit your personality and the moment. No other stage directions, "
    "and no sound effects, emoji or hashtags."
)
STYLES = {
    DJStyle.ANNOUNCE: "Keep it short and simple: what just played, and what's next.",
    DJStyle.COMMENTARY: (
        "Add a little colour: some trivia, the weather or the time of day, or a story about the "
        "song. Keep it brief all the same."
    ),
}
WHERE = "It plays between the songs, before the next one starts: keep it under 25 seconds."
LINE = object_schema(script={"type": "string"})


def _ago(seconds: float) -> str:
    minutes = round(seconds / 60)
    if minutes < 2:
        return "a moment ago"
    if minutes < 90:
        return f"{minutes} minutes ago"
    hours = round(minutes / 60)
    return f"{hours} hours ago" if hours < 36 else f"{round(hours / 24)} days ago"


def _listed(items: list[str]) -> str:
    return items[0] if len(items) < 2 else f"{', '.join(items[:-1])} and {items[-1]}"


def _times(count: int) -> str:
    return {1: "once", 2: "twice"}.get(count, f"{count} times")


async def album_under_way(db: AsyncSession, entry: QueueEntry) -> bool:
    """For a song from an album queued whole: whether a song from that album has started since
    its requester queued it. Read from the play history, so a restart doesn't forget, and the
    same album queued again another day gets its shout-out again."""
    played = await db.scalar(
        select(func.count())
        .select_from(Play)
        .join(Track, Play.track_id == Track.id)
        .where(
            Play.requested_by == entry.requested_by,
            Play.played_at >= entry.added_at,
            Track.album == entry.track.album,
        )
    )
    return bool(played)


async def history(
    db: AsyncSession, entry: QueueEntry, requests: bool, named: str | None
) -> list[str]:
    """What the DJ might pick up on about the song coming up: how often it and its artist have
    played lately, and for a request, who asked for it before, how often the requester has asked
    for its artist, and on a round number, how many songs they've asked for. Nothing about
    requests unless the station announces them, and nobody named who opted out. The votes are
    in `votes`."""
    now = time.time()
    since = now - HISTORY_DAYS * 24 * 60 * 60
    track = entry.track
    lines = []

    plays = (
        await db.scalars(
            select(Play)
            .where(Play.track_id == track.id, Play.played_at >= since)
            .order_by(Play.played_at)
        )
    ).unique()
    plays = list(plays)
    if plays:
        line = (
            f"This song has played {_times(len(plays))} in the last week, most recently "
            f"{_ago(now - plays[-1].played_at)}"
        )
        askers = [play.requester for play in plays if play.requester]
        if requests and askers:
            counts = Counter(
                "the kiosk"
                if person.role == Role.KIOSK
                else person.display_name
                if person.announce_requests
                else "someone"
                for person in askers
            )
            asked = [f"{name} ({_times(n)})" if n > 1 else name for name, n in counts.items()]
            line += f", requested by {_listed(asked)}"
        lines.append(line + ".")

    artist = track.artists.split(", ")[0]
    by_artist = or_(Track.artists == artist, Track.artists.like(f"{artist}, %"))
    artist_plays = await db.scalar(
        select(func.count()).select_from(Play).join(Track).where(Play.played_at >= since, by_artist)
    )
    if artist_plays >= 2:
        lines.append(f"{artist} has played {artist_plays} times in the last week.")

    if requests and entry.requested_by and named:
        theirs = list(
            (
                await db.scalars(
                    select(Play).where(
                        Play.requested_by == entry.requested_by, Play.played_at >= since
                    )
                )
            ).unique()
        )
        # How many songs they've asked for is only news at a round number: told it every time,
        # the DJ makes the same joke about how much they request on every one of their songs.
        nth = len(theirs) + 1
        if nth % ROUND_REQUESTS == 0:
            lines.append(f"This is {named}'s {nth}th request to play in the last week.")
        if same := sum(play.track.artists.split(", ")[0] == artist for play in theirs):
            lines.append(f"{named} has asked for {artist} {_times(same)} before in the last week.")
    return lines


async def votes(
    db: AsyncSession,
    entry: QueueEntry,
    playing: QueueEntry | None,
    thumbs_down: int,
    requests: bool,
) -> list[str]:
    """How the office voted, for the DJ to bring up now and then: on the song that just played
    (so far, since the line is written before it ends), and on the song coming up, while it
    waited and the last time it played. `thumbs_down` is how many people thumbed it down while
    it was among a playlist's or station's next songs. Counts only, so the DJ never knows who
    voted, and the song coming up is only called a request while the station announces them."""
    lines = []
    found = await tallies(db, [song.id for song in (playing, entry) if song])
    if playing and (tally := found.get(playing.id)):
        lines.append(
            f"Votes on the song that just played, so far: {tally.up} up, {tally.down} down."
        )
    if entry.requested_by:
        if tally := found.get(entry.id):
            what = "this request" if requests else "the song up next"
            lines.append(f"Votes on {what}: {tally.up} up, {tally.down} down.")
    elif thumbs_down:
        people = "person" if thumbs_down == 1 else "people"
        lines.append(
            f"{thumbs_down} {people} gave the song up next a thumbs down while it was coming "
            "up, not enough to skip it."
        )
    since = time.time() - HISTORY_DAYS * 24 * 60 * 60
    last = await db.scalar(
        select(Play)
        .where(Play.track_id == entry.track_id, Play.played_at >= since)
        .order_by(Play.id.desc())
        .limit(1)
    )
    if last and (last.upvotes or last.downvotes):
        lines.append(
            "Votes on the song up next the last time it played: "
            f"{last.upvotes} up, {last.downvotes} down."
        )
    return lines


@dataclass(frozen=True)
class Persona:
    """The DJ, as its station sets it up: a saved station or the editor's form."""

    dj: str
    station: str
    personality: str
    style: DJStyle
    tags: bool = False  # its voice understands audio tags such as [laughs]
    covering: str = ""  # for a stand-in: who they're filling in for, and why

    @classmethod
    def of(cls, station) -> Persona:
        return cls(
            station.dj_name,
            station.name,
            station.personality,
            station.style,
            is_eleven(station.voice),
        )


async def write_line(
    ai: AIClient,
    persona: Persona,
    context: str,
    before: Song | None,
    up_next: str,
    remarks: list[str],
    said: list[str],
    *,
    aware: bool,
    votes: Sequence[str] = (),
    listener: str | None = None,
    steer: str | None = None,
) -> str:
    """What the DJ says before the next song. `said` is what it said the last few times.
    `aware` says whether the context has the weather and the news as well as the time. `votes`
    is how the office voted, for the DJ to mention now and then. `listener` is a listener
    message to pass on, as listener.brief has it, and `steer` a nudge to the music to own up
    to, as steering.on_air has it."""
    parts = [context]
    if before:
        parts.append(f"Just played: {before}.")
    parts.append(up_next)
    if remarks:
        parts.append(" ".join(remarks))
    if votes:
        parts.append(
            " ".join(votes) + " Bring up the votes only now and then, not every time, and only "
            "as numbers: you don't know who voted."
        )
    if said:
        parts.append(
            "What you said the last few times, oldest first. Don't repeat yourself, and vary how "
            "you start.\n" + "\n".join(f"- {line}" for line in said)
        )
    topics = "the weather, the time or the news" if aware else "the time"
    parts.append(f"Bring up {topics} only now and then, not every time.")
    if steer:
        parts.append(steer)
    if listener:
        parts.append(listener)
    parts.append(WHERE)
    instructions = INSTRUCTIONS.format(
        dj=persona.dj,
        station=persona.station,
        personality=persona.personality or "friendly",
        speech=TAGGED if persona.tags else PLAIN,
        style=STYLES[persona.style],
    )
    if persona.covering:
        instructions += " " + persona.covering
    line = await ai.json(instructions, "\n\n".join(parts), "dj_line", LINE)
    return line["script"].strip()


def due(songs: int, minutes: float, every: int, unit: TalkUnit) -> bool:
    """Whether it's time to talk, `songs` songs or `minutes` minutes after it last did."""
    return songs >= every if unit == TalkUnit.TRACKS else minutes >= every


def stand_in_for(persona: Persona, who: StandIn) -> tuple[Persona, str]:
    """The stand-in covering for `persona`'s DJ, `who` as the DJ chose, and their voice."""
    sub = STAND_INS[who]
    why = excuse(persona.dj)
    cover = Persona(
        sub.name,
        persona.station,
        sub.personality,
        persona.style,
        covering=covering(persona.dj, persona.station, why),
    )
    return cover, sub.voice


def voice_instructions(dj: str, personality: str) -> str:
    """How the text to speech should deliver the DJ's lines."""
    return f"Speak as {dj}, a radio DJ, live on air. Personality: {personality}"


@dataclass(frozen=True)
class Song:
    title: str
    artists: str

    def __str__(self) -> str:
        return f'"{self.title}" by {self.artists}'


class DJ:
    def __init__(
        self,
        sessionmaker,
        announcer: Announcer,
        ai: AIClient,
        speech: SpeechClient,
        awareness: Awareness,
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        listener: Listener | None = None,
    ) -> None:
        self._sessions = sessionmaker
        self._announcer = announcer
        self._ai = ai
        self._speech = speech
        self._awareness = awareness
        self._clock = clock
        self._listener = listener
        self._tasks: set[asyncio.Task] = set()

    async def close(self) -> None:
        """Stop writing lines, before the database closes."""
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)

    async def settle(self) -> None:
        """Wait for lines being written. For tests."""
        await asyncio.gather(*self._tasks)

    async def lined_up(self, entry_id: int, key: str, opens: int | None = None) -> None:
        """A song was lined up on the speakers: maybe say something about it. Writing and
        voicing the line takes a few seconds, so it happens in the background."""
        task = asyncio.create_task(self._talk_safely(entry_id, key, opens))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _talk_safely(self, entry_id: int, key: str, opens: int | None) -> None:
        try:
            await self.talk(entry_id, key, opens)
        except (AIError, SpeechError) as error:
            log.warning("The DJ couldn't say anything this time: %s", error)
        except Exception:
            log.exception("The DJ failed")

    async def talk(self, entry_id: int, key: str, opens: int | None = None) -> Spoken | None:
        """Say something about the song lined up as `entry_id`, if it's time to. A song that
        `opens` a line-up's show, which runs until that minute, always gets a line opening the
        show. Returns the line queued, if any."""
        spoken = await self._line(entry_id, key, opens)
        if spoken:
            self._announcer.say(spoken)
        return spoken

    async def open_day(
        self, entry_id: int, key: str, opens: int | None, at: datetime
    ) -> Spoken | None:
        """The line that opens the day at `at`, before the song lined up as `entry_id`, for the
        caller to put on the speakers: a welcome, and what's on, until the minute `opens` when
        it's a line-up's show. None if there's no DJ or the line couldn't be made."""
        try:
            return await self._line(entry_id, key, opens, day=at)
        except (AIError, SpeechError) as error:
            log.warning("The DJ couldn't open the day: %s", error)
        except Exception:
            log.exception("The DJ failed to open the day")
        return None

    async def _line(
        self, entry_id: int, key: str, opens: int | None, day: datetime | None = None
    ) -> Spoken | None:
        """The DJ's line before the song lined up as `entry_id`, if it's time for one; always
        when it opens a show, or the day at `day`."""
        async with self._sessions() as db:
            source = await current_source(db)
            station = source.station if source and source.station_id else None
            entry = await db.get(QueueEntry, entry_id)
            # A talk station's DJs talk through talkshow.py instead.
            if station is None or not station.dj or entry is None or talks(station):
                return None
            # Nothing has played yet when the day opens.
            playing = None if day else await in_state(db, EntryState.PLAYING)
            before = playing and Song(playing.track.title, playing.track.artists)
            after = Song(entry.track.title, entry.track.artists)
            requester = entry.requester
            # A request from the kiosk has nobody's name on it.
            at_kiosk = bool(requester) and requester.role == Role.KIOSK
            named = (
                requester.display_name
                if requester
                and not at_kiosk
                and station.announce_requests
                and requester.announce_requests
                else None
            )
            remarks = await history(db, entry, station.announce_requests, named)
            thumbs_down = len(source.downvotes.get(entry.track_id, []))
            voted = await votes(db, entry, playing, thumbs_down, station.announce_requests)
            picked = await db.get(PickNote, entry.track_id)
            note = picked.note if picked else None
            album = entry.track.album if entry.album_id else None
            starts_album = bool(album) and not await album_under_way(db, entry)
            zone = ZoneInfo(await get_pref(db, "timezone"))
            location = await get_pref(db, "weather_location")
            persona, voice = Persona.of(station), station.voice
            stand_in, avatar = station.host.stand_in, station.host.art_url
            every, unit, aware = station.talk_every, station.talk_unit, station.global_awareness
            announcing, station_id = station.announce_requests, station.id
            memory = source.dj_memory or {}
            lineup = source.lineup.name if source.lineup else None
            # A nudge from Talk to the DJ the DJ hasn't owned up to yet.
            steer = to_own_up(source, self._clock().timestamp())

        # Talks on the first song after the station comes on, then as often as it says, and
        # for a request, named or not: for an album queued whole, on its first song only.
        shout_out = bool(requester) and announcing and not at_kiosk and (not album or starts_album)
        songs = memory.get("songs", every - 1) + 1
        now = (day or self._clock()).astimezone(zone)
        talked_at = memory.get("talked_at")
        minutes = math.inf if talked_at is None else (now.timestamp() - talked_at) / 60
        opening = opens is not None or day is not None
        if not (due(songs, minutes, every, unit) or shout_out or opening):
            await self._remember(station_id, {**memory, "songs": songs})
            return None

        # The DJ always knows the time, so it doesn't say good morning at four.
        context = await self._awareness.context(location, now) if aware else clock_line(now)
        up_next = f"Up next: {after}."
        until = f"{opens // 60:02d}:{opens % 60:02d}" if opens is not None else None
        part = f", part of the {lineup} line-up," if lineup else ""
        if day is not None:
            # Not carrying on from the evening before, which is what the last lines were.
            on = (
                f"Your show, {persona.station}{part} runs until {until}."
                if until
                else f"You're on {persona.station}."
            )
            up_next = (
                "GuildFM is just coming on for the day: this is the first thing the office hears "
                f"today. {on} Open the day: welcome everyone in, and say what's on"
                + (" and until when. " if until else ". ")
                + up_next
            )
        elif until:
            up_next = (
                f"Your show, {persona.station}{part} starts now and runs until {until}. Open it: "
                "welcome everyone, and say what's on and until when. " + up_next
            )
        if requester and announcing and album:
            if starts_album:
                up_next += f" {named or 'Someone'} put on the whole of the album {album}, "
                up_next += "starting with this. Say their name." if named else "starting with this."
            else:
                up_next += f" It's from the album {album}, which {named or 'someone'} put on."
        elif requester and announcing and at_kiosk:
            up_next += " Someone picked it on the kiosk, the touchscreen in the building."
        elif requester and announcing:
            up_next += (
                f" {named} requested it: say their name."
                if named
                else " It's a request, from someone who'd rather not be named."
            )
        if note and not requester:
            up_next += f" Why it was picked: {note}"
        said = memory.get("said", [])
        # A listener message rides along with a line that's due anyway.
        message = await self._listener.next_for(station_id) if self._listener else None

        async def voiced(persona: Persona, voice: str) -> tuple[str, Clip | None]:
            nonlocal message

            async def written() -> str:
                return await write_line(
                    self._ai,
                    persona,
                    context,
                    before,
                    up_next,
                    remarks,
                    said,
                    aware=aware,
                    votes=voted,
                    listener=brief(message) if message else None,
                    steer=steer[0] if steer else None,
                )

            script = await written()
            if message and not await self._clean(script, message.id):
                message = None
                script = await written()
            if not script:
                return script, None
            instructions = voice_instructions(persona.dj, persona.personality)
            return script, await self._speech.say(script, voice, instructions)

        if is_eleven(voice) and await self._eleven_out():
            persona, voice = stand_in_for(persona, stand_in)
        try:
            script, clip = await voiced(persona, voice)
        except SpeechError as error:
            if not is_eleven(voice):
                raise
            # Written for the usual DJ, so it's written again, for the stand-in.
            log.warning(
                "ElevenLabs couldn't read out %s's line, so a stand-in did: %s", persona.dj, error
            )
            persona, voice = stand_in_for(persona, stand_in)
            script, clip = await voiced(persona, voice)
        if clip is None:
            return None

        await self._remember(
            station_id,
            {
                "songs": 0,
                "talked_at": now.timestamp(),
                "said": [*said, script][-RECENT_LINES:],
            },
        )
        if persona.covering:
            avatar = STAND_INS[stand_in].avatar
        if message and self._listener:
            await self._listener.lined_up(message.id, clip.media_path, key, persona.dj)
        if steer:
            await owned_up(self._sessions, steer[1])
        spoken = Spoken(
            script,
            clip,
            None,
            AnnounceMode.AFTER,
            dj=True,
            for_key=key,
            title=persona.dj,
            avatars=(avatar,) if avatar else (),
        )
        return spoken

    async def _clean(self, script: str, message_id: int) -> bool:
        """Whether a line with a listener message in it passes moderation, to be read out. A
        flagged one turns the message down; if moderation won't say, it waits for another link."""
        try:
            if not await self._ai.flagged(script):
                return True
        except AIError as error:
            log.warning("Couldn't moderate a line with a listener message, so it waits: %s", error)
            return False
        if self._listener:
            await self._listener.turned_down(message_id, "what the DJ wrote was flagged")
        return False

    async def _eleven_out(self) -> bool:
        """Whether the ElevenLabs account is as good as out of credits, so a stand-in covers
        without trying it. False when it won't say: a stand-in still covers if it fails."""
        credits = await self._speech.eleven_credits()
        return credits is not None and credits.limit - credits.used < STAND_IN_BELOW

    async def _remember(self, station_id: int, memory: dict[str, Any]) -> None:
        """Keep what the DJ knows on the source, so a restart doesn't lose it. Let go if the
        station went off meanwhile."""
        async with self._sessions() as db:
            source = await current_source(db)
            if source and source.station_id == station_id:
                source.dj_memory = memory
                await db.commit()
