"""Talk to the DJ: the button, the chat, and what admins see of it on the Announcements page."""

import re

from playwright.async_api import Locator

from tools.screenshots.camera import Frame, Scene, shot
from tools.screenshots.office import CHATS
from tools.screenshots.shots.common import ADMINS, EVERYONE, open_now

TALK_TO = re.compile(r"^Talk to Guildbert")


def mine(chat: Locator, said: str) -> Locator:
    """Something the reader said, in the chat (not a suggestion to tap)."""
    return chat.locator("p").filter(has_text=re.compile(f"^{re.escape(said)}$"))


def asked(s: Scene) -> list[str]:
    """What the reader has said to the DJ today, in order."""
    return [said.text for said in CHATS if said.who == s.reader]


async def open_chat(s: Scene) -> Locator:
    """Now Playing with the chat open and the reader's chat in. Returns the chat."""
    page = s.page
    await open_now(s)
    await page.get_by_role("button", name=TALK_TO).click()
    chat = page.get_by_role("dialog", name="Guildbert")
    await mine(chat, asked(s)[-1]).wait_for()
    await s.settle()
    return chat


def exchange(chat: Locator, said: str, inside: Locator) -> list[Locator]:
    """Something the reader said, and the DJ's answer holding `inside`, with his face."""
    answer = inside.locator("xpath=ancestor::div[parent::div[@aria-live]]")
    return [mine(chat, said), answer]


@shot("chat-button", EVERYONE, phase="chat")
async def chat_button(s: Scene) -> Frame:
    await open_now(s)
    await s.ring(s.page.get_by_role("button", name=TALK_TO), pad=3)
    return None


@shot("chat", EVERYONE, phase="chat")
async def chat(s: Scene) -> Frame:
    await open_chat(s)
    return None


@shot("chat-cards", EVERYONE, phase="chat")
async def chat_cards(s: Scene) -> Frame:
    chat = await open_chat(s)
    cards = chat.get_by_role("list").first
    await s.ring(cards.get_by_role("listitem").first)
    return exchange(chat, asked(s)[0], cards)


@shot("chat-steer", ("user", "curator"), phase="chat")
async def chat_steer(s: Scene) -> Frame:
    chat = await open_chat(s)
    chip = chat.get_by_text(re.compile(r"^Livelier"))
    undo = chat.get_by_role("button", name="Back to normal")
    await s.ring(undo if await undo.count() else chip)
    said = next(text for text in asked(s) if "Liven it up" in text)
    return exchange(chat, said, chip)


@shot("chat-announcement", EVERYONE, phase="chat")
async def chat_announcement(s: Scene) -> Frame:
    chat = await open_chat(s)
    send = chat.get_by_role("button", name=re.compile(r"^(Send for approval|Read it out)$"))
    await s.ring(send)
    return exchange(chat, asked(s)[-1], send)


@shot("announcements-waiting", ADMINS, phase="chat")
async def announcements_waiting(s: Scene) -> Frame:
    page = s.page
    await s.open(
        "/admin/announcements?tab=waiting", page.get_by_text("The car park barrier is stuck open")
    )
    await s.ring(page.get_by_role("button", name="Approve").first)
    return None


@shot("listener-messages", ADMINS, phase="chat")
async def listener_messages(s: Scene) -> Frame:
    page = s.page
    await s.open(
        "/admin/announcements?tab=messages", page.get_by_text("whoever did the coffee run")
    )
    return None


@shot("settings-chat", ADMINS, phase="chat")
async def settings_chat(s: Scene) -> Frame:
    page = s.page
    await s.open("/admin/settings", page.get_by_role("heading", name="Playback hours"))
    await s.settle()
    return page.get_by_role("region", name="Talk to the DJ")
