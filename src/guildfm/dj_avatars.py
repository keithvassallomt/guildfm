"""DJs' avatars: OpenAI paints a face for each DJ, head and shoulders, all in one style so they
look like a set (gouache and warm lamplight, like a vintage radio poster), from their name and
personality and an optional look.

A DJ gets one when they're made, and a new one when their look changes, or when someone asks for
another. Asking from the DJ's details paints from the look there, saved or not, and saving that
look afterwards doesn't paint another. A new personality or name doesn't paint one, so a DJ keeps
their face. DJs without one get theirs at startup. The images live in the media folder, like
covers. If OpenAI can't paint one, the DJ keeps the one they had, or their initial.

The stand-ins, Clive and Bev, aren't in the database: theirs were painted once, in the same
style, and are kept with the front end (web/public/djs).
"""

import asyncio
import hashlib
import logging
import secrets
from collections.abc import Awaitable, Callable
from pathlib import Path

from sqlalchemy import select

from guildfm.ai import AIClient, AIError
from guildfm.models import DJ_AVATARS, DJProfile

log = logging.getLogger(__name__)

STYLE = (
    "Style: a painted portrait in gouache, with visible brushwork and warm lamplight, like the "
    "art on a vintage radio station poster. The background is one plain, deep, warm colour."
)


def prompt(name: str, personality: str, look: str = "") -> str:
    parts = [
        f"Square avatar of {name}, a radio DJ. Who they are: "
        f"{personality or 'a friendly, upbeat radio host.'}"
    ]
    if look:
        parts.append(f"How they look: {look}")
    parts.append(
        "Show them head and shoulders, facing the viewer, with an expression that fits their "
        "personality. Centre them with room round the head, so the picture still works cropped "
        "to a circle and shown as small as 28 pixels. Just the person: no headphones, "
        "microphones or radios. No text, letters or logos. Not a likeness of any real person or "
        "celebrity."
    )
    parts.append(STYLE)
    return "\n\n".join(parts)


def painted_from(look: str) -> str:
    """The look an avatar was painted from, short, to tell whether it's changed since."""
    return hashlib.sha256(look.encode()).hexdigest()[:32]


def needs_painting(dj: DJProfile) -> bool:
    """Whether a saved DJ needs a new avatar: they have none, or their look has changed since."""
    return dj.art is None or dj.art_for != painted_from(dj.look)


class AvatarPainter:
    def __init__(self, sessionmaker, ai: AIClient, media_dir: Path) -> None:
        self._sessions = sessionmaker
        self._ai = ai
        self._folder = media_dir / DJ_AVATARS
        # Painting in the background, by DJ.
        self._tasks: dict[int, asyncio.Task] = {}
        # Run after a DJ gets a new avatar, so browsers show it.
        self.on_painted: list[Callable[[], Awaitable[None]]] = []

    async def close(self) -> None:
        """Stop painting, before the database closes."""
        for task in self._tasks.values():
            task.cancel()
        await asyncio.gather(*self._tasks.values(), return_exceptions=True)

    async def settle(self) -> None:
        """Wait for avatars being painted in the background. For tests."""
        await asyncio.gather(*self._tasks.values())

    def paint_later(self, dj_id: int) -> None:
        """Paint a new avatar in the background, unless that's happening already; it notices a
        change of look and paints again."""
        task = self._tasks.get(dj_id)
        if task is None or task.done():
            self._tasks[dj_id] = asyncio.create_task(self._quietly(dj_id))

    async def fill_in(self) -> None:
        """Paint avatars for the DJs who have none, one at a time. At startup."""
        async with self._sessions() as db:
            waiting = list(await db.scalars(select(DJProfile.id).where(DJProfile.art.is_(None))))
        for dj_id in waiting:
            await self._quietly(dj_id)

    async def _quietly(self, dj_id: int) -> None:
        try:
            await self.paint(dj_id)
        except AIError as error:
            log.warning("Couldn't paint an avatar for DJ %s: %s", dj_id, error)
        except Exception:
            log.exception("Painting a DJ's avatar failed")

    async def paint(self, dj_id: int, look: str | None = None) -> bool:
        """Paint a new avatar and wait for it: half a minute or so. From `look`, such as the
        DJ's details' unsaved one, or else the saved one. False if the DJ has gone. Raises
        AIError when OpenAI can't paint it."""
        while True:
            async with self._sessions() as db:
                dj = await db.get(DJProfile, dj_id)
                if dj is None:
                    return False
                wanted = dj.look if look is None else look
                name, personality = dj.name, dj.personality
            data = await self._ai.image(prompt(name, personality, wanted))
            self._folder.mkdir(parents=True, exist_ok=True)
            file = f"{secrets.token_urlsafe(12)}.webp"
            (self._folder / file).write_bytes(data)

            async with self._sessions() as db:
                dj = await db.get(DJProfile, dj_id)
                if dj is None:
                    (self._folder / file).unlink(missing_ok=True)
                    return False
                old, dj.art = dj.art, file
                dj.art_for = painted_from(wanted)
                await db.commit()
                now = dj.look
            if old:
                (self._folder / old).unlink(missing_ok=True)
            for callback in self.on_painted:
                await callback()
            if look is not None or now == wanted:
                return True
            # Given a new look while it was painting: paint it again.
