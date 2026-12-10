import re
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from guildfm.announcement_requests import CHANGE, GOING_OUT, LEAD_IN, SENT_FOR_APPROVAL
from guildfm.chat import ANNOUNCE_WAITING, ANNOUNCED_ENOUGH
from guildfm.models import AnnouncementRequest, SourceState
from tests.fakes import FakeOpenAI, FakeSpeakers
from tests.helpers import ADMIN, read_speakers, sign_in
from tests.test_chat import answer, chat_on, say
from tests.test_dj import on_air
from tests.test_listener import notes

CAKE = "There's cake in the kitchen. Come and grab a slice while it lasts."


@pytest.fixture(autouse=True)
def no_waiting(client: TestClient) -> None:
    """Clips play instantly here."""

    async def nap(seconds: float) -> None:
        pass

    client.app.state.announcer.sleep = nap


@pytest.fixture
def station(client: TestClient, openai: FakeOpenAI, people) -> dict:
    """A station with a DJ on air, Talk to the DJ on for everyone, and a listener signed in."""
    sign_in(client, *ADMIN)
    made = on_air(client, openai)
    chat_on(client)
    sign_in(client, *people["user"])
    return made


def announcement(wording: str, fit: bool = True) -> dict:
    return {
        "kind": "announcement",
        "search": "",
        "vague": False,
        "album": False,
        "request": "",
        "gist": "",
        "fit": fit,
        "wording": wording,
    }


def ask(client: TestClient, openai: FakeOpenAI, wording: str = CAKE, **fields) -> dict:
    """Ask the DJ for an announcement. Returns the DJ's reply."""
    openai.chats = [answer("Here's how I'd put it:", actions=[announcement(wording, **fields)])]
    response = say(client, "can you announce there's cake in the kitchen")
    assert response.status_code == 200, response.text
    return response.json()["messages"][-1]


def send(client: TestClient, draft: dict) -> list[dict]:
    response = client.post(f"/api/chat/announcements/{draft['announcement']['id']}/send")
    assert response.status_code == 200, response.text
    return response.json()["messages"]


def waiting(client: TestClient) -> list[dict]:
    return client.get("/api/chat/announcements").json()["waiting"]


def settle(client: TestClient) -> None:
    client.portal.call(client.app.state.announcement_requests.settle)


def spoken(openai: FakeOpenAI) -> list[str]:
    """What's been turned into speech, in OpenAI's voices."""
    return [request["input"] for request in openai.requests]


def draft_state(client: TestClient) -> str:
    drafts = [m for m in client.get("/api/chat").json()["messages"] if m["announcement"]]
    return drafts[-1]["announcement"]["state"]


def test_the_dj_drafts_it_an_admin_approves_it_and_the_dj_reads_it(
    client, openai, speakers: FakeSpeakers, station, people
) -> None:
    draft = ask(client, openai)
    assert draft["text"] == "Here's how I'd put it:"
    assert draft["announcement"]["text"] == CAKE
    assert draft["announcement"]["state"] == "draft"
    assert CAKE in openai.moderated

    thread = send(client, draft)
    assert thread[-1]["text"] == SENT_FOR_APPROVAL
    assert thread[-1]["dj_name"] == "Della"
    assert thread[-2]["announcement"]["state"] == "waiting"

    sign_in(client, *ADMIN)
    [found] = waiting(client)
    assert (found["sender"], found["role"], found["dj_name"]) == ("User", "user", "Della")
    assert found["asked"] == "can you announce there's cake in the kitchen"
    edited = "There's cake in the kitchen for Priya's last day. Come and say goodbye."
    response = client.post(f"/api/chat/announcements/{found['id']}/approve", json={"text": edited})
    assert response.status_code == 204, response.text
    settle(client)
    assert waiting(client) == []

    # The DJ reads the approved words as approved, between lines of their own.
    [asked] = openai.asked_for("dj_announcement")
    assert edited in asked["input"] and "Della" in asked["instructions"]
    assert "Quick one for everyone. Right, back to the music." in openai.moderated
    assert spoken(openai)[-1] == f"Quick one for everyone. {edited} Right, back to the music."
    assert openai.requests[-1]["voice"] == "ash"

    # After the current song, in the speakers' queue, and logged with the other announcements.
    client.portal.call(client.app.state.announcer.tick)
    after = speakers.queue[speakers.position]
    assert "/media/" in after.uri
    [logged] = client.get("/api/announcements").json()["recent"]
    assert (logged["text"], logged["played_by"]) == (edited, "User, approved by Admin")

    speakers.song_ends()
    read_speakers(client)
    sign_in(client, *people["user"])
    approved, read = notes(client)
    assert approved == "An admin approved your announcement. It's read out after this song."
    assert re.fullmatch(r"Della read out your announcement at \d\d:\d\d\.", read)
    assert draft_state(client) == "read"


def test_turned_down_with_a_reason(client, openai, station, people) -> None:
    send(client, ask(client, openai))
    sign_in(client, *ADMIN)
    [found] = waiting(client)
    client.post(
        f"/api/chat/announcements/{found['id']}/turn-down",
        json={"why": "Not one for the whole Guild."},
    ).raise_for_status()
    sign_in(client, *people["user"])
    assert notes(client) == ["An admin turned down your announcement: Not one for the whole Guild."]
    assert draft_state(client) == "turned_down"
    assert openai.asked_for("dj_announcement") == []


def test_an_admins_own_goes_straight_out(client, openai, speakers, station) -> None:
    sign_in(client, *ADMIN)
    thread = send(client, ask(client, openai))
    assert thread[-1]["text"] == GOING_OUT
    settle(client)
    assert waiting(client) == []
    assert spoken(openai)[-1].startswith("Quick one for everyone. There's cake")
    client.portal.call(client.app.state.announcer.tick)
    assert "/media/" in speakers.queue[speakers.position].uri
    assert client.get("/api/announcements").json()["recent"][0]["played_by"] == "Admin"


def test_change_it(client, openai, station) -> None:
    draft = ask(client, openai)
    response = client.post(f"/api/chat/announcements/{draft['announcement']['id']}/change")
    thread = response.json()["messages"]
    assert thread[-1]["text"] == CHANGE
    assert thread[-2]["announcement"]["state"] == "replaced"
    # The DJ still has the old draft to work from.
    ask(client, openai, "There's cake in the kitchen.")
    assert "[Your draft announcement: \"There's cake" in openai.asked_for("dj_chat")[1]["input"]
    assert draft_state(client) == "draft"
    # A draft's buttons go once it's been changed.
    assert (
        client.post(f"/api/chat/announcements/{draft['announcement']['id']}/send").status_code
        == 409
    )


def test_one_waiting_and_three_a_day(client, openai, station) -> None:
    send(client, ask(client, openai))
    assert ask(client, openai)["text"] == ANNOUNCE_WAITING
    assert "is waiting for an admin" in openai.asked_for("dj_chat")[1]["input"]
    for _ in range(2):
        client.portal.call(handled, client.app.state.sessionmaker)
        send(client, ask(client, openai))
    client.portal.call(handled, client.app.state.sessionmaker)
    assert ask(client, openai)["text"] == ANNOUNCED_ENOUGH


async def handled(sessionmaker) -> None:
    async with sessionmaker() as db:
        await db.execute(
            update(AnnouncementRequest)
            .where(AnnouncementRequest.state == "waiting")
            .values(state="read")
        )
        await db.commit()


def test_one_the_dj_wont_write_up_is_kept_for_admins(client, openai, station) -> None:
    openai.chats = [
        answer(
            "I can't announce that one.",
            turned_down=True,
            actions=[announcement("Dave from upstairs is leaving.", fit=False)],
        )
    ]
    reply = say(client, "announce that Dave is getting sacked").json()["messages"][-1]
    assert reply["announcement"] is None
    sign_in(client, *ADMIN)
    assert waiting(client) == []
    [kept] = client.get("/api/chat/listener-messages").json()["announcements"]
    assert (kept["sender"], kept["state"], kept["why"]) == (
        "User",
        "turned_down",
        "the DJ turned it down",
    )


def test_flagged_lines_get_a_plain_lead_in(client, openai, station) -> None:
    sign_in(client, *ADMIN)
    openai.frame = {"before": "Something nasty.", "after": "Ha."}
    send(client, ask(client, openai))
    settle(client)
    assert spoken(openai)[-1] == f"{LEAD_IN} {CAKE}"


def test_the_announcement_voice_reads_it_with_no_dj_on(client, openai, speakers, station, people):
    send(client, ask(client, openai))
    client.portal.call(station_off, client.app.state.sessionmaker)
    sign_in(client, *ADMIN)
    [found] = waiting(client)
    client.post(f"/api/chat/announcements/{found['id']}/approve", json={}).raise_for_status()
    settle(client)
    assert openai.asked_for("dj_announcement") == []
    assert (spoken(openai)[-1], openai.requests[-1]["voice"]) == (CAKE, "cedar")
    client.portal.call(client.app.state.announcer.tick)
    speakers.song_ends()
    read_speakers(client)
    sign_in(client, *people["user"])
    assert re.fullmatch(r"Your announcement was read out at \d\d:\d\d\.", notes(client)[-1])


async def station_off(sessionmaker) -> None:
    async with sessionmaker() as db:
        await db.execute(update(SourceState).values(station_id=None))
        await db.commit()


def test_not_while_guildfm_is_stopped(client, openai, station) -> None:
    send(client, ask(client, openai))
    sign_in(client, *ADMIN)
    client.post("/api/playback/stop").raise_for_status()
    [found] = waiting(client)
    response = client.post(f"/api/chat/announcements/{found['id']}/approve", json={})
    assert response.status_code == 409
    assert "Press Play first" in response.json()["detail"]
    assert len(waiting(client)) == 1


def test_only_admins_approve(client, openai, station) -> None:
    send(client, ask(client, openai))
    assert client.get("/api/chat/announcements").status_code == 403
    assert client.post("/api/chat/announcements/1/approve", json={}).status_code == 403


def test_only_their_own_draft(client, openai, station, people) -> None:
    draft = ask(client, openai)
    sign_in(client, *people["curator"])
    response = client.post(f"/api/chat/announcements/{draft['announcement']['id']}/send")
    assert response.status_code == 404


def test_dropped_at_the_end_of_the_day(client, openai, station, clock) -> None:
    send(client, ask(client, openai))
    clock.now += timedelta(days=1)
    client.portal.call(client.app.state.announcement_requests.expire)
    assert notes(client) == [
        "Your announcement wasn't approved by the end of the day, so it's been dropped."
    ]
    sign_in(client, *ADMIN)
    assert waiting(client) == []


def test_drafts_go_with_the_chat(client, openai, station, clock) -> None:
    ask(client, openai)
    clock.now += timedelta(days=1)
    client.portal.call(client.app.state.chat.clear_old)
    sign_in(client, *ADMIN)
    assert client.get("/api/chat/listener-messages").json()["announcements"] == []
