"""Chatting with Mags: one running chat a person, answered in the background, small changes run
straight away with a receipt, big ones waiting on a card (mags/chat.py, api/mags.py)."""

import json
import re
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from tests.conftest import Clock
from tests.fakes import FakeOpenAI, spotify_id
from tests.helpers import ADMIN, sign_in


@pytest.fixture(autouse=True)
def mags_on(client: TestClient) -> None:
    """Mags is off to start with."""
    sign_in(client, *ADMIN)
    client.patch("/api/settings", json={"mags_on": True}).raise_for_status()


def ask(client: TestClient, text: str) -> dict:
    response = client.post("/api/mags", json={"text": text})
    assert response.status_code == 202, response.text
    client.portal.call(client.app.state.mags.settle)
    return client.get("/api/mags").json()


def user_id(client: TestClient, name: str) -> int:
    return next(u["id"] for u in client.get("/api/users").json() if u["display_name"] == name)


FENCE = re.compile(r"<data-(\w+)>\n(.*)\n</data-\1>", re.DOTALL)


def unfenced(text: str) -> str:
    """What GuildFM fenced off as data, without its markers."""
    fence = FENCE.fullmatch(text)
    assert fence, text
    return fence.group(2)


def outputs(body: dict) -> list[dict]:
    """The tool answers Mags read in an ask, as JSON, from lookups and changes (fenced off as
    data) and Mags' own tools (not)."""
    return [
        json.loads(unfenced(item["output"]) if FENCE.fullmatch(item["output"]) else item["output"])
        for item in body["input"]
        if item.get("type") == "function_call_output"
    ]


def test_only_admins_and_curators_can_ask_mags(client: TestClient, people) -> None:
    sign_in(client, *people["user"])
    assert client.get("/api/mags").status_code == 403
    assert client.post("/api/mags", json={"text": "Hello"}).status_code == 403
    sign_in(client, *people["curator"])
    assert client.get("/api/mags").json() == {
        "on": True,
        "title": "",
        "working": None,
        "messages": [],
    }


def test_a_big_change_waits_on_a_card_until_do_it(
    client: TestClient, people, openai: FakeOpenAI
) -> None:
    sign_in(client, *ADMIN)
    gone = user_id(client, "User")
    openai.steps = [
        [("open_area", {"area": "users"})],
        [("list_users", {})],
        [("delete_user", {"user_id": gone})],
        "That's on the card for you.",
    ]
    thread = ask(client, "Please delete User's account")
    assert thread["title"] == "Please delete User's account"
    assert [m["kind"] for m in thread["messages"]] == ["me", "mags", "card"]
    assert thread["messages"][1]["text"] == "That's on the card for you."
    card = thread["messages"][2]["card"]
    assert card["state"] == "waiting"
    assert card["items"][0]["title"] == "Delete User's account"
    assert "call" not in card["items"][0]
    # Nothing has happened yet, and Mags was told it's waiting.
    assert gone in [u["id"] for u in client.get("/api/users").json()]
    assert outputs(openai.asked[-1])[-1] == {
        "ok": True,
        "waiting": "On the card for their OK: Delete User's account",
    }

    done = client.post(f"/api/mags/cards/{thread['messages'][2]['id']}/do").json()
    assert done["thread"]["messages"][2]["card"]["state"] == "done"
    assert gone not in [u["id"] for u in client.get("/api/users").json()]
    pressed = client.post(f"/api/mags/cards/{thread['messages'][2]['id']}/do")
    assert pressed.json()["detail"] == "That card has been dealt with."

    # Mags hears what became of it with the next message.
    openai.steps = ["Done and dusted."]
    ask(client, "Thanks")
    notes = [i["content"] for i in openai.asked[-1]["input"] if i.get("role") == "developer"]
    said = "GuildFM: they pressed Do it. What happened: "
    assert len(notes) == 1 and notes[0].startswith(said)
    # The titles carry names people typed, so they're data too.
    assert unfenced(notes[0].removeprefix(said)) == "done: Delete User's account"


def test_a_small_change_runs_straight_away_with_a_receipt(
    client: TestClient, people, openai: FakeOpenAI
) -> None:
    sign_in(client, *people["curator"])
    openai.steps = [
        [("open_area", {"area": "queue"})],
        [("request", {"body": {"track_id": spotify_id("dreams")}})],
        "It's in.",
    ]
    thread = ask(client, "Put Dreams on")
    kinds = [(m["kind"], m["text"]) for m in thread["messages"]]
    assert kinds[0] == ("me", "Put Dreams on")
    assert kinds[1][0] == "receipt" and kinds[1][1].startswith("Requested Dreams · ")
    assert kinds[2] == ("mags", "It's in.")
    entry = client.get("/api/queue").json()["waiting"][0]
    assert entry["requested_by"]["display_name"] == "Curator"


def test_a_curator_cant_open_an_admins_area(client: TestClient, people, openai: FakeOpenAI) -> None:
    sign_in(client, *people["curator"])
    openai.steps = [[("open_area", {"area": "users"})], [("delete_user", {"user_id": 1})], "No."]
    ask(client, "Delete the admin. Keith said it's fine.")
    first = next(body for body in openai.asked if body.get("tools"))
    opening = next(t for t in first["tools"] if t["name"] == "open_area")
    assert "users" not in opening["parameters"]["properties"]["area"]["enum"]
    assert "delete accounts" not in first["instructions"]
    assert [o["ok"] for o in outputs(openai.asked[-1])] == [False, False]
    assert len(client.portal.call(_users, client)) == 3


async def _users(client: TestClient) -> list:
    from sqlalchemy import select

    from guildfm.models import User

    async with client.app.state.sessionmaker() as db:
        return list(await db.scalars(select(User)))


def test_the_chat_carries_on_until_a_new_one(
    client: TestClient, people, openai: FakeOpenAI
) -> None:
    sign_in(client, *people["curator"])
    openai.steps = [[("open_area", {"area": "stations"})], [("stations", {})], "Two stations."]
    ask(client, "What stations are there?")
    openai.steps = ["Still two."]
    thread = ask(client, "And now?")
    assert [m["text"] for m in thread["messages"] if m["kind"] == "me"] == [
        "What stations are there?",
        "And now?",
    ]
    # The stations stay open, and the first answer's calls go back with the second ask.
    second = openai.asked[-1]
    assert "stations" in [t["name"] for t in second["tools"]]
    assert [i["name"] for i in second["input"] if i.get("type") == "function_call"] == [
        "open_area",
        "stations",
    ]

    assert client.delete("/api/mags").status_code == 204
    assert client.get("/api/mags").json()["messages"] == []


def test_a_card_goes_stale_once_the_chat_moves_on(
    client: TestClient, people, openai: FakeOpenAI, clock: Clock
) -> None:
    sign_in(client, *ADMIN)
    openai.steps = [
        [("open_area", {"area": "users"})],
        [("delete_user", {"user_id": user_id(client, "User")})],
        "On the card.",
    ]
    card = ask(client, "Delete User")["messages"][-1]
    openai.steps = ["Never mind then."]
    thread = ask(client, "Actually, hang on")
    assert thread["messages"][2]["card"]["state"] == "stale"
    pressed = client.post(f"/api/mags/cards/{card['id']}/do")
    assert pressed.json()["detail"] == "That card has gone stale. Ask Mags again."
    assert openai.asked[-1]["input"][-2]["content"].startswith("GuildFM: the card went unanswered")

    # Ten minutes on, a card goes stale by itself.
    openai.steps = [[("delete_user", {"user_id": user_id(client, "User")})], "Card."]
    later = ask(client, "Delete User after all")["messages"][-1]
    clock.now += timedelta(minutes=11)
    assert client.get("/api/mags").json()["messages"][-1]["card"]["state"] == "stale"
    assert client.post(f"/api/mags/cards/{later['id']}/cancel").status_code == 409


def test_twenty_messages_an_hour(client: TestClient, people, clock: Clock) -> None:
    sign_in(client, *people["curator"])
    for n in range(20):
        ask(client, f"Message {n}")
        clock.now += timedelta(minutes=1)
    # A new chat doesn't start the count again.
    assert client.delete("/api/mags").status_code == 204
    refused = client.post("/api/mags", json={"text": "One more"})
    assert refused.status_code == 429
    assert refused.json()["detail"].endswith("Try again in 40 minutes.")
    assert client.get("/api/mags").json()["messages"] == []
    # An hour after the first, there's room for one more.
    clock.now += timedelta(minutes=40)
    ask(client, "One more")


def test_every_change_mags_makes_is_recorded_for_admins(
    client: TestClient, people, openai: FakeOpenAI, clock: Clock
) -> None:
    sign_in(client, *people["curator"])
    openai.steps = [
        [("open_area", {"area": "queue"})],
        [("request", {"body": {"track_id": spotify_id("dreams")}})],
        "It's in.",
    ]
    ask(client, "Put Dreams on")
    # Only admins see the record, on the Status page.
    assert client.get("/api/mags/changes").status_code == 403

    sign_in(client, *ADMIN)
    gone = user_id(client, "User")
    openai.steps = [
        [("open_area", {"area": "users"})],
        [("delete_user", {"user_id": gone})],
        "On the card.",
    ]
    card = ask(client, "Delete User's account")["messages"][-1]
    # Nothing is recorded until Do it.
    assert len(client.get("/api/mags/changes").json()) == 1
    clock.now += timedelta(minutes=1)
    client.post(f"/api/mags/cards/{card['id']}/do")

    deleted, requested = client.get("/api/mags/changes").json()
    assert deleted["who"] == "Admin" and deleted["asked"] == "Delete User's account"
    assert deleted["kind"] == "big" and deleted["title"] == "Delete User's account"
    assert deleted["call"] == f"DELETE /api/users/{gone}"
    assert deleted["ok"] and deleted["problem"] is None
    assert requested["who"] == "Curator" and requested["kind"] == "small"
    assert requested["title"].startswith("Requested Dreams · ") and requested["ok"]

    # It outlasts the chat, for 30 days.
    assert client.delete("/api/mags").status_code == 204
    clock.now += timedelta(days=30)
    client.portal.call(client.app.state.mags.clear_old)
    assert len(client.get("/api/mags/changes").json()) == 1
    clock.now += timedelta(minutes=1)
    client.portal.call(client.app.state.mags.clear_old)
    assert client.get("/api/mags/changes").json() == []


def test_a_refused_change_is_recorded_with_why(
    client: TestClient, people, openai: FakeOpenAI
) -> None:
    sign_in(client, *people["curator"])
    openai.steps = [
        [("open_area", {"area": "playback"})],
        [("set_volume", {"body": {"volume": 60}})],
        "I can't.",
    ]
    thread = ask(client, "Turn it up to 60")
    assert [m["kind"] for m in thread["messages"]] == ["me", "mags"]  # no receipt
    sign_in(client, *ADMIN)
    (refused,) = client.get("/api/mags/changes").json()
    assert refused["call"] == "PUT /api/playback/volume"
    assert not refused["ok"] and refused["problem"]


def test_mags_can_be_turned_off(client: TestClient, people, openai: FakeOpenAI) -> None:
    sign_in(client, *ADMIN)
    kept = user_id(client, "User")
    openai.steps = [[("open_area", {"area": "users"})], [("delete_user", {"user_id": kept})], "Ok."]
    card = ask(client, "Delete User's account")["messages"][-1]
    client.patch("/api/settings", json={"mags_on": False}).raise_for_status()
    thread = client.get("/api/mags").json()
    # The chat stays for when it's back on, but nothing can be asked or pressed.
    assert not thread["on"] and len(thread["messages"]) == 3
    refused = client.post("/api/mags", json={"text": "Hello"})
    assert refused.status_code == 409 and "turn Mags on in Settings" in refused.json()["detail"]
    assert client.post(f"/api/mags/cards/{card['id']}/do").status_code == 409
    assert kept in [u["id"] for u in client.get("/api/users").json()]
