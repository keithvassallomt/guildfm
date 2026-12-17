"""Mags' chats: one running chat a person, kept on the server so it carries on across pages,
tabs and reloads until they start a new one. A message is answered in the background: the
person's open pages hear over the websocket what Mags is doing, and fetch the chat again once
the answer is in.

Each answer is one conversation with tools (ai.py). Lookups and small changes run as Mags calls
them; big changes wait on one card for the message (cards.py). Mags only reaches the tools of
an area once it has opened it, and only areas the person can use (brief.py)."""

import asyncio
import contextlib
import json
import logging
import math
from collections import deque
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import FastAPI
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from guildfm.ai import AIError, ToolCall, Usage
from guildfm.mags import brief, manual
from guildfm.mags.cards import Names, cancelled, card_item, carry_out, new_card, stale, words
from guildfm.mags.tools import Call, Outcome, Toolbox, ToolError, for_ai
from guildfm.models import MagsChange, MagsChat, MagsMessage, User
from guildfm.prefs import get_pref

log = logging.getLogger(__name__)

KEPT_DAYS = 7  # a chat goes a week after its last message
CHANGES_KEPT_DAYS = 30  # the record of the changes Mags made
LONGEST_ASK = 2000
TITLE = 60  # characters of the first ask, for the chat's title
# Mags' last few answers go back to the AI whole, tool calls and all; older ones as their text.
RECENT = 2
PER_HOUR = 20  # messages a person can send Mags in an hour, as the DJ chat
HOUR = 60 * 60
DAY = 24 * HOUR
EVENT = "mags"
THINKING = "Thinking"
TIMED_OUT = "That took me longer than it should. Ask me again, perhaps a step at a time."
LOOKING = {
    "playback": "Checking the speakers",
    "queue": "Looking at the queue",
    "playlists": "Looking through the playlists",
    "stations": "Looking through the stations",
    "lineups": "Looking at the line-ups",
    "announcements": "Looking at the announcements",
    "jingles": "Looking at the jingles",
    "users": "Looking through the accounts",
    "settings": "Looking at the settings",
    "me": "Looking at your account",
}


class Busy(Exception):
    """Mags is still answering their last message."""


OFF = "Mags is off. An admin can turn Mags on in Settings."


class Off(Exception):
    """Mags is turned off in Settings."""


class TooMany(Exception):
    """Their messages this hour are used up. The message is fit to show."""


class CantPress(Exception):
    """A card that isn't there, or can't be pressed any more. The message is fit to show."""


class Mags:
    def __init__(
        self, app: FastAPI, *, clock: Callable[[], datetime] = lambda: datetime.now(UTC)
    ) -> None:
        self._app = app
        self._state = app.state
        self.clock = clock
        self._answering: dict[int, asyncio.Task] = {}  # by person, the answer under way
        self._doing: dict[int, str] = {}  # by person, what Mags is doing, for the progress line
        self._starting: set[int] = set()  # people whose message is being taken in
        # By person, when they asked in the last hour. Starting a new chat doesn't clear it.
        self._asked: dict[int, deque[float]] = {}
        self._toolbox: Toolbox | None = None

    @property
    def toolbox(self) -> Toolbox:
        # Made on first use, once every route is in place.
        if self._toolbox is None:
            self._toolbox = Toolbox(self._app)
        return self._toolbox

    def _now(self) -> float:
        return self.clock().timestamp()

    async def close(self) -> None:
        for task in self._answering.values():
            task.cancel()
        for task in list(self._answering.values()):
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task

    async def settle(self) -> None:
        """Wait for every answer under way, for tests."""
        while self._answering:
            await asyncio.gather(*self._answering.values(), return_exceptions=True)

    # Reading

    async def thread(self, db: AsyncSession, user: User) -> dict[str, Any]:
        """Their chat as the page shows it: its title, what Mags is doing, and its messages,
        with cards as GuildFM wrote them."""
        chat = await _chat(db, user.id)
        messages = await _messages(db, chat)
        now = self._now()
        last_ask = max((m.id for m in messages if m.kind == "me"), default=0)
        return {
            "on": await get_pref(db, "mags_on"),
            "title": chat.title if chat else "",
            "working": self._doing.get(user.id) if self._busy(user.id) else None,
            "messages": [_shown(message, now, last_ask) for message in messages],
        }

    # Asking

    def _busy(self, user_id: int) -> bool:
        return user_id in self._answering or user_id in self._starting

    def _count(self, user_id: int) -> None:
        """Count a message towards their hour, unless the hour's are used up."""
        now = self._now()
        asked = self._asked.setdefault(user_id, deque())
        while asked and asked[0] <= now - HOUR:
            asked.popleft()
        if len(asked) >= PER_HOUR:
            wait = math.ceil((asked[0] + HOUR - now) / 60)
            raise TooMany(
                f"That's {PER_HOUR} messages to Mags in an hour, the most there can be. "
                f"Try again in {wait} minute{'' if wait == 1 else 's'}."
            )
        asked.append(now)

    async def ask(self, db: AsyncSession, user: User, text: str, session: str) -> None:
        """Take their message and start answering it, as them, with `session`."""
        if not await get_pref(db, "mags_on"):
            raise Off
        if self._busy(user.id):
            raise Busy
        self._count(user.id)
        self._starting.add(user.id)
        try:
            text = text.strip()[:LONGEST_ASK]
            now = self._now()
            chat = await _chat(db, user.id)
            if chat is None:
                chat = MagsChat(user_id=user.id, title=_title(text), started_at=now, last_at=now)
                db.add(chat)
                await db.flush()
            chat.last_at = now
            db.add(MagsMessage(chat_id=chat.id, at=now, kind="me", text=text))
            await db.commit()
            self._doing[user.id] = THINKING
            # Their other open pages show it too. Told before the answer starts, so it can't
            # arrive after the answer's own news.
            await self._tell(user.id, THINKING)
            task = asyncio.create_task(self._answer(user.id, chat.id, session))
            self._answering[user.id] = task
        finally:
            self._starting.discard(user.id)

    async def start_again(self, db: AsyncSession, user: User) -> None:
        """A new chat: the running one goes, with any answer under way."""
        task = self._answering.pop(user.id, None)
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
        self._doing.pop(user.id, None)
        await db.execute(delete(MagsChat).where(MagsChat.user_id == user.id))
        await db.commit()
        await self._tell(user.id)

    async def clear_old(self) -> None:
        """Delete chats a week after their last message, and the record of a change after 30
        days. Hourly, with the housekeeping."""
        async with self._state.sessionmaker() as db:
            now = self._now()
            await db.execute(delete(MagsChat).where(MagsChat.last_at < now - KEPT_DAYS * DAY))
            await db.execute(
                delete(MagsChange).where(MagsChange.at < now - CHANGES_KEPT_DAYS * DAY)
            )
            await db.commit()

    # Cards

    async def do_it(
        self, db: AsyncSession, user: User, message_id: int, session: str
    ) -> list[dict[str, Any]]:
        """Run a card's changes, as them. Returns what's shown once for each, never kept."""
        message = await self._card(db, user, message_id)
        asked = await db.scalar(
            select(MagsMessage.text)
            .where(
                MagsMessage.chat_id == message.chat_id,
                MagsMessage.kind == "me",
                MagsMessage.id < message.id,
            )
            .order_by(MagsMessage.id.desc())
            .limit(1)
        )

        def ran(item: dict[str, Any], call: Call | None, outcome: Outcome) -> None:
            db.add(_change(user, asked or "", "big", item["title"], call, outcome, self._now()))

        card, once = await carry_out(self.toolbox, message.card, session, self._now(), ran)
        message.card = card
        await db.commit()
        await self._tell(user.id)
        return once

    async def cancel(self, db: AsyncSession, user: User, message_id: int) -> None:
        message = await self._card(db, user, message_id)
        message.card = cancelled(message.card, self._now())
        await db.commit()
        await self._tell(user.id)

    async def _card(self, db: AsyncSession, user: User, message_id: int) -> MagsMessage:
        chat = await _chat(db, user.id)
        message = await db.get(MagsMessage, message_id)
        if not await get_pref(db, "mags_on"):
            raise CantPress(OFF)
        if chat is None or message is None or message.chat_id != chat.id or not message.card:
            raise CantPress("That card isn't there any more.")
        if message.card["state"] != "waiting":
            raise CantPress("That card has been dealt with.")
        later = await db.scalar(
            select(MagsMessage.id)
            .where(
                MagsMessage.chat_id == chat.id,
                MagsMessage.kind == "me",
                MagsMessage.id > message.id,
            )
            .limit(1)
        )
        if stale(message.card, message.at, self._now(), moved_on=later is not None):
            raise CantPress("That card has gone stale. Ask Mags again.")
        return message

    # Answering

    async def _tell(self, user_id: int, working: str | None = None) -> None:
        """Tell their open pages the chat has changed, or what Mags is doing."""
        await self._state.live.send_to(user_id, EVENT, {"working": working})

    async def _answer(self, user_id: int, chat_id: int, session: str) -> None:
        try:
            await self._answer_as(user_id, chat_id, session)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Mags couldn't answer")
            await self._note(chat_id, "Something went wrong at my end. Try me again.")
        finally:
            self._answering.pop(user_id, None)
            self._doing.pop(user_id, None)
            with contextlib.suppress(Exception):
                await self._tell(user_id)

    async def _answer_as(self, user_id: int, chat_id: int, session: str) -> None:
        sessions = self._state.sessionmaker
        async with sessions() as db:
            user = await db.get(User, user_id)
            chat = await db.get(MagsChat, chat_id)
            if user is None or chat is None:
                return
            messages = await _messages(db, chat)
            zone = ZoneInfo(await get_pref(db, "timezone"))
        allowed = brief.permissions(user)
        topics = [topic for topic in manual.topics() if topic.readable(allowed)]
        areas = brief.areas_for(user)
        opened = _opened(messages, areas)
        asked = next((m.text for m in reversed(messages) if m.kind == "me"), "")
        cards: list[dict[str, Any]] = []
        toolbox = self.toolbox

        def offered() -> list[dict[str, Any]]:
            tools = brief.own_tools(areas, topics)
            for area in opened:
                tools += [tool.definition() for tool in toolbox.in_area(area)]
            return tools

        async def run(call: ToolCall) -> str:
            if call.arguments is None:
                return _no("Those arguments weren't a JSON object.")
            if call.name == "open_area":
                area = call.arguments.get("area")
                if area not in areas:
                    return _no(f"There's no area called {area} you can open.")
                if area not in opened:
                    opened.append(area)
                return json.dumps({"ok": True, "opened": area})
            if call.name == "read_help":
                topic = next((t for t in topics if t.id == call.arguments.get("topic")), None)
                if topic is None:
                    return _no("There's no such help topic.")
                await self._working(user_id, f"Reading the help on {topic.title}")
                return json.dumps({"ok": True, "topic": manual.read(topic, allowed)})
            tool = toolbox.tools.get(call.name)
            if tool is None or tool.area not in opened:
                return _no(f"There's no tool called {call.name} open. Open its area first.")
            if tool.kind == "lookup":
                await self._working(user_id, LOOKING[tool.area])
                return brief.fence(
                    for_ai(tool, await toolbox.run(call.name, call.arguments, session))
                )
            try:
                prepared = await toolbox.prepare(call.name, call.arguments, session)
            except ToolError as error:
                return _no(str(error))
            if tool.kind == "small":
                outcome = await toolbox.send(prepared, session)
                async with sessions() as db:
                    line = await words(tool.receipt or tool.name, prepared, Names(db, self._state))
                    at = self._now()
                    db.add(_change(user, asked, "small", line, prepared, outcome, at))
                    if outcome.ok:
                        db.add(MagsMessage(chat_id=chat_id, at=at, kind="receipt", text=line))
                    await db.commit()
                if outcome.ok:
                    await self._tell(user_id, self._doing.get(user_id))
                return brief.fence(for_ai(tool, outcome))
            async with sessions() as db:
                item = await card_item(prepared, Names(db, self._state))
            cards.append(item)
            waiting = {"ok": True, "waiting": f"On the card for their OK: {item['title']}"}
            return brief.fence(json.dumps(waiting, ensure_ascii=False))

        now = self.clock().astimezone(zone)
        try:
            exchange = await self._state.ai.converse(
                brief.instructions(user, now, topics),
                _conversation(messages),
                offered,
                run,
                usage=Usage(),
            )
        except AIError as error:
            await self._note(chat_id, f"I can't answer just now: {error}")
            return
        text = exchange.text or (TIMED_OUT if exchange.stopped == "time" else "")
        async with sessions() as db:
            at = self._now()
            db.add(
                MagsMessage(chat_id=chat_id, at=at, kind="mags", text=text, items=exchange.items)
            )
            if cards:
                db.add(MagsMessage(chat_id=chat_id, at=at, kind="card", card=new_card(cards)))
            chat = await db.get(MagsChat, chat_id)
            if chat is not None:
                chat.last_at = at
            await db.commit()

    async def _working(self, user_id: int, doing: str) -> None:
        self._doing[user_id] = doing
        await self._tell(user_id, doing)

    async def _note(self, chat_id: int, text: str) -> None:
        async with self._state.sessionmaker() as db:
            if await db.get(MagsChat, chat_id) is not None:
                db.add(MagsMessage(chat_id=chat_id, at=self._now(), kind="mags", text=text))
                await db.commit()


async def _chat(db: AsyncSession, user_id: int) -> MagsChat | None:
    return await db.scalar(select(MagsChat).where(MagsChat.user_id == user_id))


async def _messages(db: AsyncSession, chat: MagsChat | None) -> list[MagsMessage]:
    if chat is None:
        return []
    found = await db.scalars(
        select(MagsMessage).where(MagsMessage.chat_id == chat.id).order_by(MagsMessage.id)
    )
    return list(found)


def _title(text: str) -> str:
    first = " ".join(text.split())
    if len(first) <= TITLE:
        return first
    return first[:TITLE].rsplit(" ", 1)[0] + "…"


def _change(
    user: User,
    asked: str,
    kind: str,
    title: str,
    call: Call | None,
    outcome: Outcome,
    at: float,
) -> MagsChange:
    """The record of a change Mags made, or tried to."""
    return MagsChange(
        at=at,
        user_id=user.id,
        who=user.display_name,
        asked=_cut(asked, 300),
        kind=kind,
        title=_cut(title, 300),
        call=_cut(f"{call.tool.method} {call.path}", 300) if call else "",
        ok=outcome.ok,
        problem=outcome.problem and _cut(outcome.problem, 500),
    )


def _cut(text: str, most: int) -> str:
    return text if len(text) <= most else text[: most - 1].rstrip() + "…"


def _no(problem: str) -> str:
    return json.dumps({"ok": False, "problem": problem})


def _opened(messages: list[MagsMessage], areas: list[str]) -> list[str]:
    """The areas Mags has opened in this chat so far, still open to it."""
    opened: list[str] = []
    for message in messages:
        for item in message.items or []:
            if item.get("type") == "function_call" and item.get("name") == "open_area":
                with contextlib.suppress(ValueError, AttributeError):
                    area = json.loads(item.get("arguments") or "{}").get("area")
                    if area in areas and area not in opened:
                        opened.append(area)
    return opened


def _conversation(messages: list[MagsMessage]) -> list[dict[str, Any]]:
    """The chat so far, as the AI reads it: their messages, Mags' last few answers whole and
    older ones as text, and what became of each card."""
    answers = [message.id for message in messages if message.kind == "mags"]
    whole = set(answers[-RECENT:])
    last_ask = max((message.id for message in messages if message.kind == "me"), default=0)
    items: list[dict[str, Any]] = []
    for message in messages:
        if message.kind == "me":
            items.append({"role": "user", "content": message.text})
        elif message.kind == "mags" and message.id in whole and message.items:
            items.extend(message.items)
        elif message.kind == "mags" and message.text:
            items.append({"role": "assistant", "content": message.text})
        elif message.kind == "card" and message.card:
            if message.card["state"] != "waiting":
                items.append({"role": "developer", "content": _what_became(message.card)})
            elif message.id < last_ask:
                titles = "; ".join(item["title"] for item in message.card["items"])
                unanswered = "GuildFM: the card went unanswered, so none of it was done: "
                items.append({"role": "developer", "content": unanswered + brief.fence(titles)})
    return items


def _what_became(card: dict[str, Any]) -> str:
    """What became of a card, for Mags."""
    titles = [item["title"] for item in card["items"]]
    if card["state"] == "cancelled":
        return "GuildFM: they cancelled the card: " + brief.fence("; ".join(titles))
    lines = []
    for item in card["items"]:
        outcome = item.get("outcome") or {}
        if outcome.get("ok"):
            lines.append(f"done: {item['title']}")
        else:
            lines.append(f"not done: {item['title']} ({outcome.get('problem')})")
    return "GuildFM: they pressed Do it. What happened: " + brief.fence("\n".join(lines))


def _shown(message: MagsMessage, now: float, last_ask: int) -> dict[str, Any]:
    shown: dict[str, Any] = {
        "id": message.id,
        "kind": message.kind,
        "at": datetime.fromtimestamp(message.at, UTC),
        "text": message.text,
        "card": None,
    }
    if message.card:
        card = message.card
        state = card["state"]
        if stale(card, message.at, now, moved_on=last_ask > message.id):
            state = "stale"
        shown["card"] = {
            "state": state,
            "items": [{k: v for k, v in item.items() if k != "call"} for item in card["items"]],
        }
    return shown
