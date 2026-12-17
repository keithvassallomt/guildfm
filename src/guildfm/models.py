import secrets
from datetime import date, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, DateTime, Enum, ForeignKey, String, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from guildfm import __version__

AVATARS = "avatars"  # the folder for people's photos, inside the media folder
JINGLES = "jingles"  # the folder for jingles, inside the media folder
COVERS = "covers"  # the folder for stations' covers, inside the media folder
DJ_AVATARS = "dj-avatars"  # the folder for DJs' painted faces, inside the media folder
# The folder for the jingle generator's drafts, inside the media folder. Left out of backups.
JINGLE_DRAFTS = "jingle-drafts"


class Base(DeclarativeBase):
    """Base class for every table. Alembic reads its metadata to generate migrations."""


def enum_values(enum: type[StrEnum]) -> list[str]:
    """Store enums by value ("curator"), not by member name ("CURATOR")."""
    return [member.value for member in enum]


class Role(StrEnum):
    USER = "user"
    CURATOR = "curator"
    ADMIN = "admin"
    KIOSK = "kiosk"  # the touchscreen in the office, by the kiosk's own rules (kiosk.py)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Stored in lower case; sign-in is case-insensitive.
    username: Mapped[str] = mapped_column(String(32), unique=True)
    display_name: Mapped[str] = mapped_column(String(40))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[Role] = mapped_column(
        Enum(Role, native_enum=False, length=16, values_callable=enum_values),
        default=Role.USER,
    )
    announce_requests: Mapped[bool] = mapped_column(default=True)
    # Their photo's file name in the media folder's avatars, if they've added one.
    avatar: Mapped[str | None] = mapped_column(String(64), default=None)
    must_change_password: Mapped[bool] = mapped_column(default=False)
    # Part of every session cookie. Bumping it signs the user out everywhere. It starts at random:
    # SQLite gives a deleted account's id to the next account made, and the deleted person's
    # browser still has a cookie with that id, which mustn't fit the new account.
    session_version: Mapped[int] = mapped_column(default=lambda: secrets.randbelow(2**31))
    # The newest version whose "What's new" they've seen. A new account starts at the version
    # it was made on, so nobody is told what's new about things they never knew otherwise.
    news_seen: Mapped[str] = mapped_column(String(20), default=__version__)
    # A kiosk account's places count its requests added since this time (seconds since the
    # epoch): when its break ends, they're all free again.
    kiosk_since: Mapped[float] = mapped_column(default=0.0)
    # When a kiosk account's break ends, while it's on one.
    kiosk_break_until: Mapped[float | None] = mapped_column(default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    @property
    def avatar_url(self) -> str | None:
        return f"/media/{AVATARS}/{self.avatar}" if self.avatar else None


class Track(Base):
    """Spotify track details, kept so the queue and play history needn't ask Spotify again."""

    __tablename__ = "tracks"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)  # Spotify's track id
    title: Mapped[str] = mapped_column(String(300))
    artists: Mapped[str] = mapped_column(String(300))
    album: Mapped[str] = mapped_column(String(300))
    duration_ms: Mapped[int]
    explicit: Mapped[bool]
    art_url: Mapped[str | None] = mapped_column(String(500))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Setting(Base):
    """One admin setting. Missing settings fall back to the defaults in prefs.py."""

    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[Any] = mapped_column(JSON)


class SpotifyAccount(Base):
    """The one Spotify account connected for playlist import. Its row id is always 1."""

    __tablename__ = "spotify_account"

    id: Mapped[int] = mapped_column(primary_key=True)
    spotify_user_id: Mapped[str] = mapped_column(String(128))
    display_name: Mapped[str] = mapped_column(String(200))
    refresh_token: Mapped[str] = mapped_column(String(1000))
    access_token: Mapped[str | None] = mapped_column(String(1000))
    # Seconds since the epoch, so time zones never come into it.
    access_expires_at: Mapped[float] = mapped_column(default=0.0)
    connected_at: Mapped[float]


class EntryState(StrEnum):
    WAITING = "waiting"  # in the vote
    NEXT = "next"  # already handed to the speakers, so locked in place
    PLAYING = "playing"


class PlaylistKind(StrEnum):
    CUSTOM = "custom"  # made in GuildFM
    IMPORTED = "imported"  # copied from a Spotify playlist
    BEST_VOTED = "best_voted"  # the one GuildFM keeps itself


class Playlist(Base):
    __tablename__ = "playlists"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    kind: Mapped[PlaylistKind] = mapped_column(
        Enum(PlaylistKind, native_enum=False, length=16, values_callable=enum_values)
    )
    # The Spotify playlist or album it was imported from.
    spotify_id: Mapped[str | None] = mapped_column(String(64), default=None)
    created_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
    created_at: Mapped[float]
    shuffle: Mapped[bool] = mapped_column(default=False)
    # Where it left off when something else was put on: its order, cursor, skipped songs and
    # thumbs down, as in SourceState. Putting it back on carries on from there.
    resume: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)

    creator: Mapped[User | None] = relationship(lazy="joined")


class PlaylistTrack(Base):
    __tablename__ = "playlist_tracks"

    playlist_id: Mapped[int] = mapped_column(
        ForeignKey("playlists.id", ondelete="CASCADE"), primary_key=True
    )
    track_id: Mapped[str] = mapped_column(ForeignKey("tracks.id"), primary_key=True)
    position: Mapped[int]
    added_at: Mapped[float]
    # For Best Voted: the most upvotes the track has had as a request.
    upvotes: Mapped[int] = mapped_column(default=0)

    track: Mapped[Track] = relationship(lazy="joined")


class StationKind(StrEnum):
    CUSTOM = "custom"
    AI_PICKS = "ai_picks"  # the one GuildFM keeps itself: songs that fit what's been playing


class TalkUnit(StrEnum):
    TRACKS = "tracks"
    MINUTES = "minutes"


class DJStyle(StrEnum):
    ANNOUNCE = "announce"  # what was playing and what's next
    COMMENTARY = "commentary"  # trivia, the weather, the odd story


class StandIn(StrEnum):
    """Who covers for a DJ with an ElevenLabs voice while ElevenLabs is out (standins.py)."""

    MALE = "male"
    FEMALE = "female"


class JingleKind(StrEnum):
    SYSTEM = "system"  # GuildFM's own, for any AI station
    STATION = "station"  # one station's own


class DJProfile(Base):
    """A DJ, who can host any number of AI stations: who they are and how they sound. How often
    they talk on a station, and about what, is up to the station. Kept when no station has them,
    so they can host another."""

    __tablename__ = "djs"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(40))
    personality: Mapped[str] = mapped_column(String(600), default="")
    # An OpenAI voice ("marin"), or an ElevenLabs one ("elevenlabs:" and its id).
    voice: Mapped[str] = mapped_column(String(64), default="marin")
    # Who fills in, in an OpenAI voice, while an ElevenLabs voice can't be used (standins.py).
    stand_in: Mapped[StandIn] = mapped_column(
        Enum(StandIn, native_enum=False, length=16, values_callable=enum_values),
        default=StandIn.MALE,
    )
    # Hooks for the banter on talk stations, all optional: what the other DJs can wind them up
    # about, what they go soft on, and what they keep coming back to.
    pet_peeves: Mapped[str] = mapped_column(String(300), default="")
    soft_spots: Mapped[str] = mapped_column(String(300), default="")
    obsession: Mapped[str] = mapped_column(String(200), default="")
    # The AI rewrites the hooks one at a time, so each lasts about a month (hooks.py), unless
    # this is off. When each was written, by hook, and the hooks they've had before, so they
    # don't come back.
    fresh_hooks: Mapped[bool] = mapped_column(default=True)
    hooks_at: Mapped[dict[str, float]] = mapped_column(JSON, default=dict)
    old_hooks: Mapped[list[str]] = mapped_column(JSON, default=list)
    # What they look like, for their avatar: optional, such as "Silver quiff, round glasses".
    look: Mapped[str] = mapped_column(String(200), default="")
    # Their avatar's file name in the media folder's dj-avatars, once OpenAI has painted one
    # (dj_avatars.py).
    art: Mapped[str | None] = mapped_column(String(64), default=None)
    # The look it was painted from, as dj_avatars.painted_from has it.
    art_for: Mapped[str | None] = mapped_column(String(32), default=None)
    created_at: Mapped[float]

    @property
    def art_url(self) -> str | None:
        return f"/media/{DJ_AVATARS}/{self.art}" if self.art else None


class StationDJ(Base):
    """A DJ on a station, in the station's order. On a music station the first one talks
    between songs; a talk station has them all. Goes with the station, never with the DJ."""

    __tablename__ = "station_djs"

    station_id: Mapped[int] = mapped_column(
        ForeignKey("stations.id", ondelete="CASCADE"), primary_key=True
    )
    dj_id: Mapped[int] = mapped_column(ForeignKey("djs.id", ondelete="CASCADE"), primary_key=True)
    position: Mapped[int] = mapped_column(default=0)

    dj: Mapped[DJProfile] = relationship(lazy="joined")


class Station(Base):
    """An AI radio station: the AI picks its songs from a description, and optional DJs talk
    between them. A talk station is mostly its DJs talking, from a script prompt."""

    __tablename__ = "stations"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    kind: Mapped[StationKind] = mapped_column(
        Enum(StationKind, native_enum=False, length=16, values_callable=enum_values),
        default=StationKind.CUSTOM,
    )
    description: Mapped[str] = mapped_column(String(600))
    global_awareness: Mapped[bool] = mapped_column(default=False)
    # How its DJs get on, for a station with two or more. The station's, not the DJs': the
    # same DJs can get on differently elsewhere.
    dynamic: Mapped[str] = mapped_column(String(1000), default="")
    # A talk station is mostly its DJs talking: this much of its time, in percent (20 to 100),
    # written from its script prompt.
    talk_station: Mapped[bool] = mapped_column(default=False)
    talk_ratio: Mapped[int] = mapped_column(default=40)
    script_prompt: Mapped[str] = mapped_column(String(4000), default="")
    # A talk station's own recurring features, each {"name", "does"}: dealt a link at a time in
    # place of the banter moves (talk.py).
    features: Mapped[list[dict[str, str]]] = mapped_column(JSON, default=list)
    # A talk station's last few shows, oldest first, so a daily show doesn't repeat itself and
    # can call back: each its day, running bits, topics and the hooks it had (see talk.py).
    talk_log: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    talk_every: Mapped[int] = mapped_column(default=3)
    talk_unit: Mapped[TalkUnit] = mapped_column(
        Enum(TalkUnit, native_enum=False, length=16, values_callable=enum_values),
        default=TalkUnit.TRACKS,
    )
    style: Mapped[DJStyle] = mapped_column(
        Enum(DJStyle, native_enum=False, length=16, values_callable=enum_values),
        default=DJStyle.COMMENTARY,
    )
    announce_requests: Mapped[bool] = mapped_column(default=True)
    jingles: Mapped[bool] = mapped_column(default=True)  # plays idents between songs
    # The speakers fade each song into the next while it's on, hiding quiet starts and ends.
    crossfade: Mapped[bool] = mapped_column(default=False)
    created_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
    created_at: Mapped[float]
    # Songs picked ahead of its show in a line-up, waiting for it to come on.
    ready: Mapped[list[str]] = mapped_column(JSON, default=list)
    # Its cover's file name in the media folder's covers, once OpenAI has painted one.
    art: Mapped[str | None] = mapped_column(String(64), default=None)
    # The name and description the cover was painted from, as covers.painted_from has them.
    art_for: Mapped[str | None] = mapped_column(String(32), default=None)

    creator: Mapped[User | None] = relationship(lazy="joined")
    # Its DJs, in order. A DJ can host several stations.
    hosting: Mapped[list[StationDJ]] = relationship(
        order_by=StationDJ.position, cascade="all, delete-orphan", lazy="selectin"
    )

    @property
    def hosts(self) -> list[DJProfile]:
        """Its DJs, in order."""
        return [row.dj for row in self.hosting]

    def set_hosts(self, djs: list[DJProfile]) -> None:
        """Make `djs` its DJs, in that order. Those it already has keep their place on it."""
        rows = []
        for position, dj in enumerate(djs):
            row = next((row for row in self.hosting if row.dj is dj), None) or StationDJ(dj=dj)
            row.position = position
            rows.append(row)
        self.hosting = rows

    @property
    def host(self) -> DJProfile | None:
        """The DJ who talks between songs on a music station: its first."""
        return self.hosting[0].dj if self.hosting else None

    # The DJ's details, as the DJ, the hour preview and the editor's form all see them.
    @property
    def dj(self) -> bool:
        return self.host is not None

    @property
    def dj_name(self) -> str:
        return self.host.name if self.host else ""

    @property
    def personality(self) -> str:
        return self.host.personality if self.host else ""

    @property
    def voice(self) -> str:
        return self.host.voice if self.host else "marin"

    @property
    def art_url(self) -> str | None:
        return f"/media/{COVERS}/{self.art}" if self.art else None


class Jingle(Base):
    """A short ident played between songs on AI stations: a system ident, GuildFM's own, or a
    station ident, one station's. Deleting the station deletes its jingles."""

    __tablename__ = "jingles"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[JingleKind] = mapped_column(
        Enum(JingleKind, native_enum=False, length=16, values_callable=enum_values)
    )
    # The station a station ident belongs to; None for a system ident.
    station_id: Mapped[int | None] = mapped_column(
        ForeignKey("stations.id", ondelete="CASCADE"), default=None
    )
    name: Mapped[str] = mapped_column(String(100))
    file: Mapped[str] = mapped_column(String(64))  # its file name in the media folder's jingles
    seconds: Mapped[float]
    created_at: Mapped[float]
    # What it was made from, for one the jingle generator made; None for an uploaded MP3.
    prompt: Mapped[str | None] = mapped_column(String(1000), default=None)
    instrumental: Mapped[bool] = mapped_column(default=False)  # made with no voice at all

    @property
    def url(self) -> str:
        return f"/media/{JINGLES}/{self.file}"


class DraftStatus(StrEnum):
    MAKING = "making"  # ElevenLabs is on it
    READY = "ready"  # to listen to, then keep or turn down
    FAILED = "failed"  # ElevenLabs couldn't make it, and the problem says why
    KEPT = "kept"  # now a jingle
    TURNED_DOWN = "turned_down"


class JingleDraft(Base):
    """A jingle the generator is making, or has made, for a system ident or a station's own,
    until whoever asked for it keeps it or turns it down. Drafts last until the generator is done
    with them, or a day."""

    __tablename__ = "jingle_drafts"

    id: Mapped[int] = mapped_column(primary_key=True)
    # The station it's for; None for a system ident.
    station_id: Mapped[int | None] = mapped_column(
        ForeignKey("stations.id", ondelete="CASCADE"), default=None
    )
    name: Mapped[str] = mapped_column(String(100))
    prompt: Mapped[str] = mapped_column(String(1000))  # what ElevenLabs makes it from
    length: Mapped[int]  # the seconds asked for
    instrumental: Mapped[bool] = mapped_column(default=False)
    status: Mapped[DraftStatus] = mapped_column(
        Enum(DraftStatus, native_enum=False, length=16, values_callable=enum_values),
        default=DraftStatus.MAKING,
    )
    # Its file name in the media folder's jingle drafts, once made, until it's kept.
    file: Mapped[str | None] = mapped_column(String(64), default=None)
    seconds: Mapped[float | None] = mapped_column(default=None)  # how long it plays, once made
    # Why it failed, or what's wrong with one that was made: its words can't be heard, say.
    problem: Mapped[str | None] = mapped_column(String(300), default=None)
    # ElevenLabs' own wording, when it refused the prompt and offered one.
    suggestion: Mapped[str | None] = mapped_column(String(1000), default=None)
    # The jingle it became, once kept.
    jingle_id: Mapped[int | None] = mapped_column(
        ForeignKey("jingles.id", ondelete="SET NULL"), default=None
    )
    created_at: Mapped[float]


class TurnedDownJingle(Base):
    """What a jingle the generator made and someone turned down was made from, so the AI steers
    clear of it next time."""

    __tablename__ = "turned_down_jingles"

    id: Mapped[int] = mapped_column(primary_key=True)
    station_id: Mapped[int | None] = mapped_column(
        ForeignKey("stations.id", ondelete="CASCADE"), default=None
    )
    prompt: Mapped[str] = mapped_column(String(1000))
    turned_down_at: Mapped[float]


class LineupSlot(Base):
    """A stretch of a line-up's day, in minutes after midnight on quarter hours: an AI station
    (a show) or a playlist. Deleting the station or playlist deletes the slot, leaving a gap."""

    __tablename__ = "lineup_slots"

    id: Mapped[int] = mapped_column(primary_key=True)
    lineup_id: Mapped[int] = mapped_column(ForeignKey("lineups.id", ondelete="CASCADE"), index=True)
    start: Mapped[int]
    end: Mapped[int]
    station_id: Mapped[int | None] = mapped_column(
        ForeignKey("stations.id", ondelete="CASCADE"), default=None
    )
    playlist_id: Mapped[int | None] = mapped_column(
        ForeignKey("playlists.id", ondelete="CASCADE"), default=None
    )

    station: Mapped[Station | None] = relationship(lazy="joined")
    playlist: Mapped[Playlist | None] = relationship(lazy="joined")


class Lineup(Base):
    """A plan for the day: which AI station or playlist fills the gaps between requests at each
    time of day, like a radio station's schedule. See lineups.py."""

    __tablename__ = "lineups"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(String(600), default="")
    created_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
    created_at: Mapped[float]
    # When it was last put on, so the most recent comes first.
    last_on_at: Mapped[float | None] = mapped_column(default=None)
    # Its cover's file name in the media folder's covers, once OpenAI has painted one.
    art: Mapped[str | None] = mapped_column(String(64), default=None)
    # The name and description the cover was painted from, as covers.painted_from has them.
    art_for: Mapped[str | None] = mapped_column(String(32), default=None)

    creator: Mapped[User | None] = relationship(lazy="joined")
    slots: Mapped[list[LineupSlot]] = relationship(
        lazy="selectin",
        order_by=LineupSlot.start,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    @property
    def art_url(self) -> str | None:
        return f"/media/{COVERS}/{self.art}" if self.art else None


class SourceState(Base):
    """What fills the gaps between requests: a playlist and how far through it GuildFM is, or a
    station and the songs it has picked so far. A row with neither means "requests only" was
    chosen; no row at all means nothing was, so the "when the queue runs out" setting decides.
    There's at most one row, with id 1."""

    __tablename__ = "playback_source"

    id: Mapped[int] = mapped_column(primary_key=True)
    playlist_id: Mapped[int | None] = mapped_column(
        ForeignKey("playlists.id", ondelete="CASCADE"), default=None
    )
    station_id: Mapped[int | None] = mapped_column(
        ForeignKey("stations.id", ondelete="CASCADE"), default=None
    )
    # This time round's order of track ids: shuffled, or as listed. For a station, its picks.
    order: Mapped[list[str]] = mapped_column(JSON, default=list)
    cursor: Mapped[int] = mapped_column(default=0)
    # Tracks thumbed down enough to skip this time round, and who thumbed them down.
    skipped: Mapped[list[str]] = mapped_column(JSON, default=list)
    downvotes: Mapped[dict[str, list[int]]] = mapped_column(JSON, default=dict)
    # The kiosk's thumbs down by track: each tap counts, up to kiosk.VOTES, where a person counts
    # once. Counted with the people above.
    kiosk_downvotes: Mapped[dict[str, int]] = mapped_column(JSON, default=dict)
    # A line-up that's on: it puts its slots' stations and playlists on by the clock, as the
    # station or playlist above.
    lineup_id: Mapped[int | None] = mapped_column(
        ForeignKey("lineups.id", ondelete="CASCADE"), default=None
    )
    # For a station with a DJ: songs since the DJ last talked, when that was, and where it
    # talked and what it said lately. None until it's first asked, each time the station comes on.
    dj_memory: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)
    # For a station: a nudge from Talk to the DJ, and people's asks for one (steering.py), as
    # {"station_id", "nudge", "asks"}.
    steering: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)

    playlist: Mapped[Playlist | None] = relationship(lazy="joined")
    station: Mapped[Station | None] = relationship(lazy="joined")
    lineup: Mapped[Lineup | None] = relationship(lazy="joined")


class QueueEntry(Base):
    """A song in the queue: someone's request, or the next from the playing playlist.
    Deleting the requester deletes their requests."""

    __tablename__ = "queue"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Unique: a song can only be in the queue once.
    track_id: Mapped[str] = mapped_column(ForeignKey("tracks.id"), unique=True)
    # None for songs from the playing playlist.
    requested_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), default=None
    )
    playlist_id: Mapped[int | None] = mapped_column(
        ForeignKey("playlists.id", ondelete="SET NULL"), default=None
    )
    station_id: Mapped[int | None] = mapped_column(
        ForeignKey("stations.id", ondelete="SET NULL"), default=None
    )
    added_at: Mapped[float]
    state: Mapped[EntryState] = mapped_column(
        Enum(EntryState, native_enum=False, length=16, values_callable=enum_values),
        default=EntryState.WAITING,
    )
    # Set when a curator moves the entry; from then on votes don't move it.
    pinned_position: Mapped[int | None] = mapped_column(default=None)
    # The Spotify album, for a song a curator or admin queued with the rest of its album. Those
    # don't count towards their request cap.
    album_id: Mapped[str | None] = mapped_column(String(22), default=None)

    track: Mapped[Track] = relationship(lazy="joined")
    requester: Mapped[User | None] = relationship(lazy="joined")
    playlist: Mapped[Playlist | None] = relationship(lazy="joined")
    station: Mapped[Station | None] = relationship(lazy="joined")


class KioskVote(Base):
    """A kiosk's thumbs on a request or the playing song: each tap is a vote, up to kiosk.VOTES
    each way, counted with everyone's."""

    __tablename__ = "kiosk_votes"

    entry_id: Mapped[int] = mapped_column(
        ForeignKey("queue.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    up: Mapped[int] = mapped_column(default=0)
    down: Mapped[int] = mapped_column(default=0)


class Vote(Base):
    """One person's thumbs up (+1) or down (-1) on a request."""

    __tablename__ = "votes"

    entry_id: Mapped[int] = mapped_column(
        ForeignKey("queue.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    value: Mapped[int]


class Play(Base):
    """A track GuildFM played, kept for the play history, "recently played" and Best Voted."""

    __tablename__ = "plays"

    id: Mapped[int] = mapped_column(primary_key=True)
    track_id: Mapped[str] = mapped_column(ForeignKey("tracks.id"), index=True)
    requested_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
    # The playlist or station it came from, when it wasn't a request.
    playlist_id: Mapped[int | None] = mapped_column(
        ForeignKey("playlists.id", ondelete="SET NULL"), default=None, index=True
    )
    station_id: Mapped[int | None] = mapped_column(
        ForeignKey("stations.id", ondelete="SET NULL"), default=None, index=True
    )
    played_at: Mapped[float] = mapped_column(index=True)
    upvotes: Mapped[int] = mapped_column(default=0)
    downvotes: Mapped[int] = mapped_column(default=0)

    track: Mapped[Track] = relationship(lazy="joined")
    requester: Mapped[User | None] = relationship(lazy="joined")
    playlist: Mapped[Playlist | None] = relationship(lazy="joined")
    station: Mapped[Station | None] = relationship(lazy="joined")


class PickNote(Base):
    """Why the AI picked a song for a station, for the DJ to mention, and the kind of jingle it
    wants before it, if any. Kept for the newest few hundred picks."""

    __tablename__ = "pick_notes"

    track_id: Mapped[str] = mapped_column(ForeignKey("tracks.id"), primary_key=True)
    note: Mapped[str] = mapped_column(String(500))
    ident: Mapped[str | None] = mapped_column(String(16), default=None)  # "system" or "station"
    picked_at: Mapped[float] = mapped_column(index=True)


class AnnounceMode(StrEnum):
    OVER = "over"  # over the music, which goes quiet and comes back up
    AFTER = "after"  # between songs, once the current one finishes


class Repeat(StrEnum):
    ONCE = "once"
    DAILY = "daily"
    WEEKDAYS = "weekdays"
    DAYS = "days"  # the chosen days of the week
    HOURLY = "hourly"  # every hour, at the same minutes past, in playback hours


class Announcement(Base):
    """An announcement an admin scheduled, once or on repeat. One played straight away isn't
    kept here, only in the log of what played."""

    __tablename__ = "announcements"

    id: Mapped[int] = mapped_column(primary_key=True)
    text: Mapped[str] = mapped_column(String(600))
    # The rooms it plays in, as [{"uid": ..., "name": ...}], or None for every room.
    rooms: Mapped[list[dict[str, str]] | None] = mapped_column(JSON, default=None)
    mode: Mapped[AnnounceMode] = mapped_column(
        Enum(AnnounceMode, native_enum=False, length=16, values_callable=enum_values)
    )
    # When it first plays, in the office's time zone.
    start_date: Mapped[date]
    at: Mapped[str] = mapped_column(String(5))  # "13:55"
    repeat: Mapped[Repeat] = mapped_column(
        Enum(Repeat, native_enum=False, length=16, values_callable=enum_values)
    )
    days: Mapped[list[str]] = mapped_column(JSON, default=list)  # "mon" to "sun", for DAYS
    ends_on: Mapped[date | None] = mapped_column(default=None)  # the last day it plays
    active: Mapped[bool] = mapped_column(default=True)
    created_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
    # The admin who last changed it, if anyone has. Its plays are put down to them, since the
    # words are theirs, or else to whoever scheduled it.
    edited_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
    created_at: Mapped[float]
    # Times up to this one, in seconds since the epoch, have been dealt with: played, or let go.
    handled_until: Mapped[float]


class AnnouncementPlay(Base):
    """An announcement that played, or was due and didn't, for "Recently played"."""

    __tablename__ = "announcement_plays"

    id: Mapped[int] = mapped_column(primary_key=True)
    text: Mapped[str] = mapped_column(String(600))
    rooms: Mapped[list[str] | None] = mapped_column(JSON, default=None)  # names; None is all
    played_at: Mapped[float] = mapped_column(index=True)
    problem: Mapped[str | None] = mapped_column(String(300), default=None)  # why it didn't play
    # Who it's down to, as their names stood then: the admin who played it, or who scheduled or
    # last changed it, or for one asked for in Talk to the DJ, who asked and who approved it.
    # None for GuildFM's own, such as saying the speakers won't start songs.
    played_by: Mapped[str | None] = mapped_column(String(200), default=None)


class ChatMessage(Base):
    """A line in someone's chat with the DJ (chat.py): theirs, the DJ's, or a note such as who's
    on now. Only today's are kept: the chat starts fresh each day."""

    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    day: Mapped[str] = mapped_column(String(10))  # the office's date, "2026-12-04"
    at: Mapped[float]
    kind: Mapped[str] = mapped_column(String(8))  # "me", "dj" or "note"
    text: Mapped[str] = mapped_column(String(1000))
    # Who answered: the DJ, or for a stand-in, the DJ they covered for. Their name and face as
    # shown, a stand-in's own.
    dj_id: Mapped[int | None] = mapped_column(
        ForeignKey("djs.id", ondelete="SET NULL"), default=None
    )
    dj_name: Mapped[str] = mapped_column(String(40), default="")
    dj_art: Mapped[str | None] = mapped_column(String(200), default=None)
    # Songs offered with a reply, by track id, each with a Request button until it's queued.
    cards: Mapped[list[str]] = mapped_column(JSON, default=list)
    # What became of it, such as a request queued, as {"text", "tone"}.
    chip: Mapped[dict[str, str] | None] = mapped_column(JSON, default=None)


class ChatFlag(Base):
    """A message to the DJ that was turned down: by moderation, as not about GuildFM, or as a
    trick. Shown to admins with the listener messages, and five in a day earn an hour's break
    from the chat. Kept 30 days."""

    __tablename__ = "chat_flags"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    at: Mapped[float]
    text: Mapped[str] = mapped_column(String(1000))
    why: Mapped[str] = mapped_column(String(16))  # "moderation", "off topic" or "reply"


class ListenerMessage(Base):
    """A shout-out, happy birthday or good morning sent through Talk to the DJ, for the DJ to pass
    on in their next link (listener.py). Kept 30 days, for admins."""

    __tablename__ = "listener_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    at: Mapped[float] = mapped_column(index=True)
    text: Mapped[str] = mapped_column(String(1000))  # what they typed
    gist: Mapped[str] = mapped_column(String(300))  # what to pass on, as the DJ put it
    sender: Mapped[str] = mapped_column(String(40))  # their name when they sent it
    # Whether the DJ says who it's from: always, since 2026-12-10. Older ones could be unnamed.
    named: Mapped[bool]
    # The station on air when it was sent: it's dropped if that goes off first.
    station_id: Mapped[int | None] = mapped_column(
        ForeignKey("stations.id", ondelete="SET NULL"), default=None
    )
    station: Mapped[str] = mapped_column(String(100))  # its name, for admins
    # "waiting", "lined_up" (in a line that hasn't played yet), "read", "dropped" or
    # "turned_down".
    state: Mapped[str] = mapped_column(String(12), default="waiting", index=True)
    why: Mapped[str] = mapped_column(String(200), default="")  # why it was dropped or turned down
    # While lined up: the clip it's in, and the song that clip plays before (None at all talk).
    clip: Mapped[str | None] = mapped_column(String(200), default=None)
    for_key: Mapped[str | None] = mapped_column(String(300), default=None)
    dj_name: Mapped[str] = mapped_column(String(100), default="")  # who read it out
    read_at: Mapped[float | None] = mapped_column(default=None)


class AnnouncementRequest(Base):
    """An announcement someone asked the DJ for in Talk to the DJ (announcement_requests.py):
    the DJ's draft, then once it's sent, waiting for an admin, approved and read out by the DJ,
    or turned down. An admin's own goes straight out. Drafts go with the day's chat; the rest
    are kept 30 days, for admins."""

    __tablename__ = "announcement_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    at: Mapped[float] = mapped_column(index=True)  # when they asked
    asked: Mapped[str] = mapped_column(String(1000))  # what they typed
    text: Mapped[str] = mapped_column(String(600))  # the announcement, as the DJ or an admin put it
    sender: Mapped[str] = mapped_column(String(40))  # their name when they asked
    # The DJ who took it in the chat, to read it out if they're still on air, and the name they
    # went by (a stand-in's own).
    dj_id: Mapped[int | None] = mapped_column(
        ForeignKey("djs.id", ondelete="SET NULL"), default=None
    )
    dj_name: Mapped[str] = mapped_column(String(100), default="")
    station: Mapped[str] = mapped_column(String(100), default="")  # on air when they asked
    # "draft", "replaced" (changed before it was sent), "waiting" (for an admin), "approved"
    # (going on air), "read", "turned_down" or "dropped".
    state: Mapped[str] = mapped_column(String(12), default="draft", index=True)
    why: Mapped[str] = mapped_column(String(200), default="")  # why it was turned down or dropped
    handled_by: Mapped[str] = mapped_column(String(40), default="")  # the admin who approved it
    sent_at: Mapped[float | None] = mapped_column(default=None)  # sent for approval
    # The DJ's line in the chat with the draft, while the chat's kept.
    message_id: Mapped[int | None] = mapped_column(
        ForeignKey("chat_messages.id", ondelete="SET NULL"), default=None
    )
    clip: Mapped[str | None] = mapped_column(String(200), default=None)  # once it's voiced
    read_by: Mapped[str] = mapped_column(String(100), default="")  # the DJ, or the announcer
    read_at: Mapped[float | None] = mapped_column(default=None)


class MagsChat(Base):
    """Someone's running chat with Mags, the station manager (mags/): one a person, carrying on
    across pages and reloads until they start a new one, and gone a week after its last
    message."""

    __tablename__ = "mags_chats"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True
    )
    title: Mapped[str] = mapped_column(String(80), default="")  # from the first ask
    started_at: Mapped[float]
    last_at: Mapped[float]


class MagsMessage(Base):
    """A line in a chat with Mags: theirs ("me"), Mags' answer ("mags"), a receipt for a small
    change ("receipt"), or a card of big changes waiting for their OK ("card")."""

    __tablename__ = "mags_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    chat_id: Mapped[int] = mapped_column(
        ForeignKey("mags_chats.id", ondelete="CASCADE"), index=True
    )
    at: Mapped[float]
    kind: Mapped[str] = mapped_column(String(8))
    text: Mapped[str] = mapped_column(String(4000), default="")
    # For Mags' answers: the AI's tool calls and their answers on the way, so the next message
    # carries on from them.
    items: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    # For a card: its state and its changes, each as GuildFM shows it and the call it makes
    # (mags/cards.py).
    card: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)


class MagsChange(Base):
    """A change Mags made, small or big, for admins on the Status page: who asked and what, what
    ran and how it went. Kept 30 days, whether or not the chat it came from is."""

    __tablename__ = "mags_changes"

    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[float] = mapped_column(index=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
    who: Mapped[str] = mapped_column(String(80))  # their name at the time
    asked: Mapped[str] = mapped_column(String(300), default="")  # the message it came from
    kind: Mapped[str] = mapped_column(String(5))  # "small", straight away, or "big", on a card
    title: Mapped[str] = mapped_column(String(300))  # in GuildFM's words
    call: Mapped[str] = mapped_column(String(300), default="")  # such as "DELETE /api/users/14"
    ok: Mapped[bool]
    problem: Mapped[str | None] = mapped_column(String(500), default=None)  # why not
