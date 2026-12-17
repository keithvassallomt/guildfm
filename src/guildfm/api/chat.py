"""Talk to the DJ: who's on air to chat with, today's chat, and sending the DJ a message. The DJ's
side is in chat.py."""

from datetime import UTC, datetime
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from guildfm import announcement_requests as asks
from guildfm import steering
from guildfm.announcement_requests import AnnouncementRequests
from guildfm.api.queue import refused_as_http
from guildfm.api.schemas import TrackOut
from guildfm.auth import ActiveUser, require
from guildfm.chat import LONGEST, TURN_DOWNS, DJChat, ordinal
from guildfm.db import get_session
from guildfm.listener import KEPT_DAYS
from guildfm.mags.marks import big, lookup, small
from guildfm.models import (
    AnnouncementRequest,
    ChatFlag,
    ChatMessage,
    EntryState,
    ListenerMessage,
    QueueEntry,
    Track,
    User,
)
from guildfm.permissions import Permission
from guildfm.playlists import current_source
from guildfm.prefs import get_pref
from guildfm.queue import waiting
from guildfm.speech import MAX_TEXT

router = APIRouter(prefix="/chat")
Db = Annotated[AsyncSession, Depends(get_session)]


def chat(request: Request) -> DJChat:
    return request.app.state.chat


Chat = Annotated[DJChat, Depends(chat)]


def announcement_requests(request: Request) -> AnnouncementRequests:
    return request.app.state.announcement_requests


Asks = Annotated[AnnouncementRequests, Depends(announcement_requests)]
Admin = Annotated[User, require(Permission.ANNOUNCE)]


class HostOut(BaseModel):
    id: int
    name: str
    art_url: str | None


class StandInOut(BaseModel):
    name: str
    art_url: str
    for_name: str  # the DJ they're covering for


class OnAirOut(BaseModel):
    station: str
    talk: bool  # a talk station: its hosts take turns, and the person can pick one
    hosts: list[HostOut]
    answering_id: int  # the host who'd answer next
    stand_in: StandInOut | None  # covering for the DJ while ElevenLabs is out


class ChatStatusOut(BaseModel):
    can_chat: bool  # Talk to the DJ is on, and for them
    on_air: OnAirOut | None  # who's on air to chat with, if anyone
    listener_messages: bool = False  # the DJ takes listener messages to read out


class CardOut(BaseModel):
    track: TrackOut
    # "open" to request; "playing", "next", "mine" (their request, waiting) or "queued"
    # (someone else's, or the station's).
    state: Literal["open", "playing", "next", "mine", "queued"]
    label: str  # "Playing now", "Up next", "3rd in line", "In the queue", or ""


class ChipOut(BaseModel):
    text: str
    tone: Literal["accent", "info", "warn"]
    # A nudge to the music that's still on, which they can put back to normal.
    undo: bool = False


AskState = Literal["draft", "replaced", "waiting", "approved", "read", "turned_down", "dropped"]


class DraftOut(BaseModel):
    """An announcement the DJ wrote up in the chat, and what's become of it."""

    id: int
    text: str
    state: AskState
    why: str  # why it was turned down or dropped
    read_by: str  # who read it out, or "" for the announcement voice
    read_at: datetime | None


class MessageOut(BaseModel):
    id: int
    kind: Literal["me", "dj", "note"]
    text: str
    at: datetime
    dj_name: str
    dj_art: str | None
    cards: list[CardOut]
    chip: ChipOut | None
    announcement: DraftOut | None = None


class ThreadOut(BaseModel):
    messages: list[MessageOut]


class MessageIn(BaseModel):
    text: str = Field(min_length=1, max_length=LONGEST)
    host_id: int | None = None  # on a talk station, the host they tapped


async def _allowed(db: AsyncSession, dj_chat: DJChat, user: User) -> None:
    if not await dj_chat.can_chat(db, user):
        raise HTTPException(403, "Talk to the DJ isn't on for you.")


@router.get("/on-air", response_model=ChatStatusOut)
async def on_air(db: Db, user: ActiveUser, dj_chat: Chat) -> ChatStatusOut:
    if not await dj_chat.can_chat(db, user):
        return ChatStatusOut(can_chat=False, on_air=None)
    messages = await get_pref(db, "chat_listener_messages")
    air = await dj_chat.on_air(db)
    if air is None:
        return ChatStatusOut(can_chat=True, on_air=None, listener_messages=messages)
    answering = await dj_chat.answering(db, user.id, air)
    stand_in = (
        StandInOut(name=air.stand_in.name, art_url=air.stand_in.avatar, for_name=air.hosts[0].name)
        if air.stand_in
        else None
    )
    return ChatStatusOut(
        can_chat=True,
        on_air=OnAirOut(
            station=air.station,
            talk=air.talk,
            hosts=[HostOut(id=dj.id, name=dj.name, art_url=dj.art_url) for dj in air.hosts],
            answering_id=answering.id,
            stand_in=stand_in,
        ),
        listener_messages=messages,
    )


async def _thread(db: AsyncSession, dj_chat: DJChat, user: User) -> ThreadOut:
    """Today's chat, each song offered as it stands in the queue now."""
    messages = await dj_chat.thread(db, user.id)
    ids = {track_id for message in messages for track_id in message.cards}
    tracks = {}
    if ids:
        tracks = {t.id: t for t in await db.scalars(select(Track).where(Track.id.in_(ids)))}
    entries = {e.track_id: e for e in (await db.scalars(select(QueueEntry))).unique()}
    ordered, _ = await waiting(db)
    nexts = sum(1 for e in entries.values() if e.state == EntryState.NEXT)
    places = {entry.id: number + nexts for number, entry in enumerate(ordered, 1)}
    explicit = await get_pref(db, "allow_explicit")
    nudge = steering.current(await current_source(db), dj_chat.clock().timestamp())
    undoable = nudge["at"] if nudge and steering.straight_away(user) else None
    drafts = {}
    if messages:
        found = await db.scalars(
            select(AnnouncementRequest).where(
                AnnouncementRequest.message_id.in_([m.id for m in messages])
            )
        )
        drafts = {request.message_id: request for request in found}

    def draft(request: AnnouncementRequest | None) -> DraftOut | None:
        if request is None:
            return None
        return DraftOut(
            id=request.id,
            text=request.text,
            state=request.state,
            why=request.why,
            read_by=request.read_by,
            read_at=_when(request.read_at) if request.read_at else None,
        )

    def card(track: Track) -> CardOut:
        entry = entries.get(track.id)
        if entry is None:
            return CardOut(track=TrackOut.of(track), state="open", label="")
        if entry.state == EntryState.PLAYING:
            return CardOut(track=TrackOut.of(track), state="playing", label="Playing now")
        if entry.state == EntryState.NEXT:
            return CardOut(track=TrackOut.of(track), state="next", label="Up next")
        if entry.requested_by == user.id and entry.id in places:
            label = f"{ordinal(places[entry.id])} in line"
            return CardOut(track=TrackOut.of(track), state="mine", label=label)
        return CardOut(track=TrackOut.of(track), state="queued", label="In the queue")

    def out(message: ChatMessage) -> MessageOut:
        shown = [tracks[i] for i in message.cards if i in tracks]
        return MessageOut(
            id=message.id,
            kind=message.kind,
            text=message.text,
            at=datetime.fromtimestamp(message.at, UTC),
            dj_name=message.dj_name,
            dj_art=message.dj_art,
            cards=[card(track) for track in shown if explicit or not track.explicit],
            chip=ChipOut(
                text=message.chip["text"],
                tone=message.chip["tone"],
                undo=undoable is not None and message.chip.get("nudge") == undoable,
            )
            if message.chip
            else None,
            announcement=draft(drafts.get(message.id)),
        )

    return ThreadOut(messages=[out(message) for message in messages])


@router.get("", response_model=ThreadOut)
async def thread(db: Db, user: ActiveUser, dj_chat: Chat) -> ThreadOut:
    await _allowed(db, dj_chat, user)
    return await _thread(db, dj_chat, user)


@router.post("", response_model=ThreadOut)
async def send(body: MessageIn, db: Db, user: ActiveUser, dj_chat: Chat) -> ThreadOut:
    """Send the DJ a message. Answers once the DJ has replied, with today's chat."""
    text = body.text.strip()
    if not text:
        raise HTTPException(422, "Type a message first.")
    with refused_as_http():
        await dj_chat.send(user.id, text, body.host_id)
    return await _thread(db, dj_chat, user)


@router.post(
    "/steer/normal",
    response_model=ThreadOut,
    openapi_extra=small("back_to_normal", "playback", "Put the music back to normal"),
)
async def back_to_normal(db: Db, user: ActiveUser, dj_chat: Chat) -> ThreadOut:
    """Put the music back to normal after people asked the DJ for it livelier, calmer, older or
    newer: the station picks as usual again, and the DJ says so in your Talk to the DJ chat.
    For curators and admins, with Talk to the DJ on for them and a DJ on air."""
    with refused_as_http():
        await dj_chat.back_to_normal(user.id)
    return await _thread(db, dj_chat, user)


@router.post("/announcements/{request_id}/send", response_model=ThreadOut)
async def send_announcement(
    request_id: int, db: Db, user: ActiveUser, dj_chat: Chat, requests: Asks
) -> ThreadOut:
    """Send the DJ's draft: for an admin to approve, or straight out from an admin."""
    await _allowed(db, dj_chat, user)
    with refused_as_http():
        await requests.send(user, request_id)
    return await _thread(db, dj_chat, user)


@router.post("/announcements/{request_id}/change", response_model=ThreadOut)
async def change_announcement(
    request_id: int, db: Db, user: ActiveUser, dj_chat: Chat, requests: Asks
) -> ThreadOut:
    """Change it: the draft goes, and the DJ asks what it should say."""
    await _allowed(db, dj_chat, user)
    with refused_as_http():
        await requests.change(user, request_id)
    return await _thread(db, dj_chat, user)


class WaitingOut(BaseModel):
    """An announcement someone asked the DJ for, waiting for an admin."""

    id: int
    at: datetime  # when they sent it
    sender: str
    role: str  # theirs: "user", "curator" or "admin"
    dj_name: str  # who they asked
    asked: str  # what they typed
    text: str  # the DJ's draft


class WaitingListOut(BaseModel):
    waiting: list[WaitingOut]  # oldest first


class ApproveIn(BaseModel):
    # The words to read out, if the admin changed them.
    text: str | None = Field(
        default=None, max_length=MAX_TEXT, description="Other words to read out, if they change"
    )


class TurnDownIn(BaseModel):
    why: str = Field(
        default="", max_length=200, description="Why not, for the person who asked to see"
    )


@router.get(
    "/announcements",
    response_model=WaitingListOut,
    openapi_extra=lookup("waiting_announcements", "announcements"),
)
async def waiting_announcements(db: Db, _: Admin) -> WaitingListOut:
    """Announcements people asked the DJ for, waiting for an admin to approve or turn down."""
    rows = (
        await db.execute(
            select(AnnouncementRequest, User.role)
            .join(User, User.id == AnnouncementRequest.user_id)
            .where(AnnouncementRequest.state == asks.WAITING)
            .order_by(AnnouncementRequest.sent_at)
        )
    ).all()
    return WaitingListOut(
        waiting=[
            WaitingOut(
                id=request.id,
                at=_when(request.sent_at or request.at),
                sender=request.sender,
                role=role.value,
                dj_name=request.dj_name,
                asked=request.asked,
                text=request.text,
            )
            for request, role in rows
        ]
    )


@router.post(
    "/announcements/{request_id}/approve",
    status_code=204,
    openapi_extra=big("approve_announcement", "announcements", "Approve {request_id}"),
)
async def approve_announcement(
    request_id: int, body: ApproveIn, user: Admin, requests: Asks
) -> None:
    """Approve an announcement someone asked the DJ for: the DJ on air reads it out after the
    current song."""
    text = (body.text or "").strip() or None
    with refused_as_http():
        await requests.approve(user, request_id, text)


@router.post(
    "/announcements/{request_id}/turn-down",
    status_code=204,
    openapi_extra=big("turn_down_announcement", "announcements", "Turn down {request_id}"),
)
async def turn_down_announcement(
    request_id: int, body: TurnDownIn, user: Admin, requests: Asks
) -> None:
    """Turn down an announcement someone asked the DJ for. They're told, with the reason if
    there is one."""
    with refused_as_http():
        await requests.turn_down(user, request_id, body.why.strip())


class ListenerMessageOut(BaseModel):
    id: int
    at: datetime
    sender: str
    named: bool  # whether the DJ says who it's from
    text: str  # what they typed
    gist: str  # what the DJ passes on
    station: str
    state: Literal["waiting", "lined_up", "read", "dropped", "turned_down"]
    why: str  # why it was dropped or turned down
    dj_name: str  # who read it out
    read_at: datetime | None


class TryOut(BaseModel):
    """A message to the DJ that was turned down, from someone turned down five times in a day."""

    at: datetime
    sender: str
    text: str
    why: Literal["moderation", "off topic", "reply"]


class AskedOut(BaseModel):
    """An announcement someone asked the DJ for, once sent or turned down by the DJ."""

    id: int
    at: datetime
    sender: str
    asked: str  # what they typed
    text: str  # the announcement
    state: Literal["waiting", "approved", "read", "turned_down", "dropped"]
    why: str
    handled_by: str  # the admin who approved or turned it down
    read_by: str
    read_at: datetime | None


class ListenerMessagesOut(BaseModel):
    messages: list[ListenerMessageOut]
    announcements: list[AskedOut]
    tries: list[TryOut]


def _when(at: float) -> datetime:
    return datetime.fromtimestamp(at, UTC)


@router.get(
    "/listener-messages",
    response_model=ListenerMessagesOut,
    openapi_extra=lookup("listener_messages", "announcements"),
)
async def listener_messages(db: Db, user: Admin, dj_chat: Chat) -> ListenerMessagesOut:
    """The last month's listener messages and announcements people asked the DJ for, with
    what became of each, and the turned-down tries of anyone who earned a break from the chat.
    Nothing else of anyone's chat."""
    since = dj_chat.clock().timestamp() - KEPT_DAYS * 24 * 60 * 60
    messages = await db.scalars(
        select(ListenerMessage)
        .where(ListenerMessage.at >= since)
        .order_by(ListenerMessage.at.desc())
    )
    asked = await db.scalars(
        select(AnnouncementRequest)
        .where(
            AnnouncementRequest.at >= since,
            AnnouncementRequest.state.not_in((asks.DRAFT, asks.REPLACED)),
        )
        .order_by(AnnouncementRequest.at.desc())
    )
    rows = (
        await db.execute(
            select(ChatFlag, User.display_name)
            .join(User, User.id == ChatFlag.user_id)
            .where(ChatFlag.at >= since)
            .order_by(ChatFlag.at.desc())
        )
    ).all()
    zone = ZoneInfo(await get_pref(db, "timezone"))
    days: dict[tuple[int, str], int] = {}
    for flag, _ in rows:
        key = (flag.user_id, datetime.fromtimestamp(flag.at, zone).date().isoformat())
        days[key] = days.get(key, 0) + 1
    tries = [
        TryOut(at=_when(flag.at), sender=name, text=flag.text, why=flag.why)
        for flag, name in rows
        if days[(flag.user_id, datetime.fromtimestamp(flag.at, zone).date().isoformat())]
        >= TURN_DOWNS
    ]
    return ListenerMessagesOut(
        messages=[
            ListenerMessageOut(
                id=m.id,
                at=_when(m.at),
                sender=m.sender,
                named=m.named,
                text=m.text,
                gist=m.gist,
                station=m.station,
                state=m.state,
                why=m.why,
                dj_name=m.dj_name,
                read_at=_when(m.read_at) if m.read_at else None,
            )
            for m in messages
        ],
        announcements=[
            AskedOut(
                id=a.id,
                at=_when(a.at),
                sender=a.sender,
                asked=a.asked,
                text=a.text,
                state=a.state,
                why=a.why,
                handled_by=a.handled_by,
                read_by=a.read_by,
                read_at=_when(a.read_at) if a.read_at else None,
            )
            for a in asked
        ],
        tries=tries,
    )
