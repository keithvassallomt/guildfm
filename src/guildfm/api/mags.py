"""Mags, the station manager, for admins and curators: their running chat, asking, starting
again, and Do it or Cancel on a card; and for admins, the record of what Mags changed. None of
these are Mags' own tools."""

from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from guildfm.auth import require
from guildfm.db import get_session
from guildfm.mags.chat import LONGEST_ASK, OFF, Busy, CantPress, Mags, Off, TooMany
from guildfm.mags.tools import SESSION_COOKIE
from guildfm.models import MagsChange, User
from guildfm.permissions import Permission

router = APIRouter(prefix="/mags")
Db = Annotated[AsyncSession, Depends(get_session)]
Asker = Annotated[User, require(Permission.ASK_MAGS)]
# The record is on the Status page, for the admins who can see it.
Admin = Annotated[User, require(Permission.CHANGE_SETTINGS)]


def mags(request: Request) -> Mags:
    return request.app.state.mags


Desk = Annotated[Mags, Depends(mags)]

Ask = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=LONGEST_ASK)]


class DetailOut(BaseModel):
    label: str
    value: str


class ChangeOut(BaseModel):
    label: str
    before: str
    after: str


class OutcomeOut(BaseModel):
    ok: bool
    problem: str | None


class CardItemOut(BaseModel):
    title: str  # in GuildFM's words, from the call
    about: str  # what the route does
    danger: bool = False  # deleting one thing, such as an account
    details: list[DetailOut] = Field(default_factory=list)  # for something new: what it's given
    changes: list[ChangeOut] = Field(default_factory=list)  # for a change: before and after
    outcome: OutcomeOut | None  # once Do it has been pressed


class CardOut(BaseModel):
    state: Literal["waiting", "done", "partly", "refused", "cancelled", "stale"]
    items: list[CardItemOut]


class MessageOut(BaseModel):
    id: int
    kind: Literal["me", "mags", "receipt", "card"]
    at: datetime
    text: str
    card: CardOut | None


class ThreadOut(BaseModel):
    on: bool  # Mags is turned on in Settings: off, Ask Mags isn't shown
    title: str
    working: str | None  # what Mags is doing while it answers, such as "Looking at the queue"
    messages: list[MessageOut]


class AskIn(BaseModel):
    text: Ask


class DoneOut(BaseModel):
    thread: ThreadOut
    # For each change on the card, what's shown this once and never kept, such as a new
    # account's temporary password.
    once: list[dict[str, Any]]


class ChangeRecordOut(BaseModel):
    at: datetime
    who: str  # who asked, by their name at the time
    asked: str  # the message it came from
    kind: Literal["small", "big"]  # straight away, or OK'd on a card
    title: str  # in GuildFM's words
    call: str  # such as "DELETE /api/users/14"
    ok: bool
    problem: str | None  # why not


def _session(request: Request) -> str:
    return request.cookies.get(SESSION_COOKIE, "")


@router.get("")
async def thread(user: Asker, desk: Desk, db: Db) -> ThreadOut:
    """Their running chat with Mags."""
    return ThreadOut.model_validate(await desk.thread(db, user))


@router.post("", status_code=202)
async def ask(body: AskIn, user: Asker, desk: Desk, request: Request, db: Db) -> ThreadOut:
    """Ask Mags something. Mags answers in the background: the page hears over the websocket
    what Mags is doing, and when the answer is in."""
    try:
        await desk.ask(db, user, body.text, _session(request))
    except Off:
        raise HTTPException(409, OFF) from None
    except Busy:
        raise HTTPException(409, "Mags is still on your last message.") from None
    except TooMany as error:
        raise HTTPException(429, str(error)) from None
    return ThreadOut.model_validate(await desk.thread(db, user))


@router.delete("", status_code=204)
async def start_again(user: Asker, desk: Desk, db: Db) -> Response:
    """A new chat: the running one goes."""
    await desk.start_again(db, user)
    return Response(status_code=204)


@router.post("/cards/{message_id}/do")
async def do_it(message_id: int, user: Asker, desk: Desk, request: Request, db: Db) -> DoneOut:
    """Make the changes on a card, in order, as the person pressing Do it."""
    try:
        once = await desk.do_it(db, user, message_id, _session(request))
    except CantPress as error:
        raise HTTPException(409, str(error)) from None
    return DoneOut(thread=ThreadOut.model_validate(await desk.thread(db, user)), once=once)


@router.post("/cards/{message_id}/cancel")
async def cancel(message_id: int, user: Asker, desk: Desk, db: Db) -> ThreadOut:
    """Leave a card's changes undone."""
    try:
        await desk.cancel(db, user, message_id)
    except CantPress as error:
        raise HTTPException(409, str(error)) from None
    return ThreadOut.model_validate(await desk.thread(db, user))


@router.get("/changes")
async def changes(_: Admin, db: Db) -> list[ChangeRecordOut]:
    """Every change Mags made, or tried to, in the last 30 days, newest first."""
    found = await db.scalars(
        select(MagsChange).order_by(MagsChange.at.desc(), MagsChange.id.desc())
    )
    return [
        ChangeRecordOut(
            at=datetime.fromtimestamp(change.at, UTC),
            who=change.who,
            asked=change.asked,
            kind=change.kind,
            title=change.title,
            call=change.call,
            ok=change.ok,
            problem=change.problem,
        )
        for change in found
    ]
