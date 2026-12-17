"""Mags, the station manager: the way in, a chat with a receipt and a card waiting for an OK,
and Mags in Settings and on the Status page."""

import re

from playwright.async_api import Locator

from tools.screenshots.camera import Frame, Scene, shot
from tools.screenshots.shots.common import ADMINS, CURATORS, open_now
from tools.screenshots.shots.running import open_settings, section

# The sidebar's button on desktops, and the face in the page's header on phones.
ASK = re.compile(r"^Ask Mags")


async def open_mags(s: Scene) -> Locator:
    """Now Playing with Mags open and the reader's chat in. Returns Mags' pop-up."""
    page = s.page
    await open_now(s)
    await page.get_by_role("button", name=ASK).click()
    bar = page.get_by_role("dialog", name="Ask Mags")
    await bar.get_by_role("button", name="Do it").wait_for()
    await s.settle()
    return bar


@shot("mags-button", CURATORS, phase="mags")
async def mags_button(s: Scene) -> Frame:
    await open_now(s)
    await s.ring(s.page.get_by_role("button", name=ASK), pad=3)
    return None


@shot("mags", CURATORS, phase="mags")
async def mags(s: Scene) -> Frame:
    await open_mags(s)
    return s.sheet()


@shot("mags-card", CURATORS, phase="mags")
async def mags_card(s: Scene) -> Frame:
    bar = await open_mags(s)
    await s.ring(bar.get_by_role("button", name="Do it"))
    return bar.get_by_role("region", name="Needs your OK")


@shot("settings-mags", ADMINS, phase="mags")
async def settings_mags(s: Scene) -> Frame:
    await open_settings(s)
    return section(s, "Mags")


@shot("status-mags", ADMINS, phase="mags")
async def status_mags(s: Scene) -> Frame:
    page = s.page
    await s.open("/admin/status", page.get_by_role("heading", name="Changes made by Mags"))
    await s.settle()
    return section(s, "Changes made by Mags")
