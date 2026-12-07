import random
import re
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from guildfm.chat import ENOUGH_TODAY, MESSAGES_OFF, ONE_WAITING
from guildfm.models import ListenerMessage, SourceState
from tests.fakes import FakeOpenAI, FakeSpeakers
from tests.helpers import ADMIN, read_speakers, sign_in
from tests.test_chat import answer, chat_on, say
from tests.test_dj import line_up_next, lines, on_air
from tests.test_talkshow import line_up_next as talk_line_up_next
from tests.test_talkshow import on_air as talk_on_air
from tests.test_talkshow import segments


@pytest.fixture(autouse=True)
def no_waiting(client: TestClient) -> None:
    """Clips play instantly here."""

    async def nap(seconds: float) -> None:
        pass

    client.app.state.announcer.sleep = nap


def message(gist: str, anonymous: bool = False, fit: bool = True) -> dict:
    return {
        "kind": "message",
        "search": "",
        "vague": False,
        "album": False,
        "request": "",
        "gist": gist,
        "anonymous": anonymous,
        "fit": fit,
    }


def send(client: TestClient, openai: FakeOpenAI, gist: str, **fields) -> dict:
    """Ask the DJ to pass on a message. Returns the DJ's reply."""
    openai.chats = [answer("Lovely, I'll pass that on.", actions=[message(gist, **fields)])]
    response = say(client, f"Can you say {gist}?")
    assert response.status_code == 200, response.text
    return response.json()["messages"][-1]


def plays_out(client: TestClient, speakers: FakeSpeakers) -> None:
    """The DJ's line goes into the speakers' queue and plays, then the song after it."""
    client.portal.call(client.app.state.announcer.tick)
    speakers.song_ends()
    read_speakers(client)
    while "/media/" in speakers.queue[speakers.position - 1].uri:
        speakers.song_ends()
        read_speakers(client)


def notes(client: TestClient) -> list[str]:
    return [m["text"] for m in client.get("/api/chat").json()["messages"] if m["kind"] == "note"]


async def stored(sessionmaker) -> list[ListenerMessage]:
    async with sessionmaker() as db:
        return list(await db.scalars(select(ListenerMessage).order_by(ListenerMessage.id)))


def messages(client: TestClient) -> list[ListenerMessage]:
    return client.portal.call(stored, client.app.state.sessionmaker)


@pytest.fixture
def station(client: TestClient, openai: FakeOpenAI, people) -> dict:
    """A station with a DJ on air, talking every second song, with a listener signed in."""
    sign_in(client, *ADMIN)
    made = on_air(client, openai, talk_every=2)
    chat_on(client)
    sign_in(client, *people["user"])
    return made


def test_the_dj_reads_it_out_in_their_next_link(client, openai, speakers, station) -> None:
    reply = send(client, openai, "happy birthday to Sarah")
    assert reply["text"] == "Lovely, I'll pass that on."
    assert reply["chip"]["tone"] == "accent"
    assert reply["chip"]["text"].startswith("Listener message: on air ")
    [waiting] = messages(client)
    assert (waiting.state, waiting.sender, waiting.named) == ("waiting", "User", True)

    line_up_next(client, speakers)
    [prompt] = lines(openai)
    assert '"happy birthday to Sarah"' in prompt
    assert "It's from User: say so." in prompt
    # The line with it is moderated again before it's voiced.
    assert "That was lovely. Here's another." in openai.moderated
    assert messages(client)[0].state == "lined_up"

    plays_out(client, speakers)
    [read] = messages(client)
    assert (read.state, read.dj_name) == ("read", "Della")
    [said] = notes(client)
    assert re.fullmatch(r"Della read it out at \d\d:\d\d\.", said)


def test_it_waits_for_a_link_thats_due_anyway(client, openai, speakers, station) -> None:
    line_up_next(client, speakers)  # the station's first link
    plays_out(client, speakers)
    send(client, openai, "good morning, everyone")
    line_up_next(client, speakers)  # one song since the DJ talked: not due
    assert len(lines(openai)) == 1
    assert messages(client)[0].state == "waiting"
    plays_out(client, speakers)
    line_up_next(client, speakers)
    assert "good morning, everyone" in lines(openai)[1]


def test_without_their_name_when_they_ask(client, openai, speakers, station) -> None:
    send(client, openai, "good luck to Tom with the pitch", anonymous=True)
    line_up_next(client, speakers)
    prompt = lines(openai)[0]
    assert "someone at the Guild who'd rather not be named" in prompt
    assert "User" not in prompt


def test_or_when_theyve_opted_out_of_being_named(client, openai, speakers, station) -> None:
    client.patch("/api/me", json={"announce_requests": False}).raise_for_status()
    send(client, openai, "morning all")
    assert messages(client)[0].named is False
    assert "chosen not to be named" in openai.asked_for("dj_chat")[0]["input"]


def test_one_waiting_at_a_time(client, openai, station) -> None:
    send(client, openai, "happy birthday to Sarah")
    reply = send(client, openai, "happy birthday to Jo")
    assert reply["text"] == ONE_WAITING and reply["chip"] is None
    assert len(messages(client)) == 1
    assert "is waiting to go on air" in openai.asked_for("dj_chat")[1]["input"]


def test_three_a_day(client, openai, station) -> None:
    for gist in ("morning", "hello", "hi"):
        send(client, openai, gist)
        client.portal.call(mark_read, client.app.state.sessionmaker)
    assert send(client, openai, "one more")["text"] == ENOUGH_TODAY


async def mark_read(sessionmaker) -> None:
    async with sessionmaker() as db:
        await db.execute(update(ListenerMessage).values(state="read"))
        await db.commit()


def test_not_while_theyre_turned_off(client, openai, station, people) -> None:
    sign_in(client, *ADMIN)
    client.patch("/api/settings", json={"chat_listener_messages": False}).raise_for_status()
    sign_in(client, *people["user"])
    assert send(client, openai, "morning")["text"] == MESSAGES_OFF
    assert messages(client) == []
    assert client.get("/api/chat/on-air").json()["listener_messages"] is False


def test_one_the_dj_wont_pass_on_is_kept_for_admins(client, openai, station, people) -> None:
    openai.chats = [
        answer(
            "I can't read that one out, love.", turned_down=True, actions=[message("x", fit=False)]
        )
    ]
    say(client, "Say Dave from upstairs is getting sacked")
    [kept] = messages(client)
    assert (kept.state, kept.why) == ("turned_down", "the DJ turned it down")
    sign_in(client, *ADMIN)
    listed = client.get("/api/chat/listener-messages").json()["messages"]
    assert [(m["sender"], m["state"]) for m in listed] == [("User", "turned_down")]


def test_a_line_moderation_flags_doesnt_go_out(client, openai, speakers, station) -> None:
    send(client, openai, "happy birthday to Sarah")
    openai.line = {"script": "Something nasty about Sarah."}
    line_up_next(client, speakers)
    [kept] = messages(client)
    assert kept.state == "turned_down"
    # Written again without it.
    assert len(lines(openai)) == 2 and "Sarah" not in lines(openai)[1]
    assert notes(client) == ["Your listener message didn't go out: what the DJ wrote was flagged."]


def test_dropped_after_an_hour(client, openai, station, clock) -> None:
    send(client, openai, "happy birthday to Sarah")
    clock.now += timedelta(minutes=61)
    client.portal.call(client.app.state.listener.expire)
    assert messages(client)[0].state == "dropped"
    assert notes(client) == [
        "Your listener message didn't go out: no link came up within the hour."
    ]


def test_dropped_when_its_station_goes_off(client, openai, station) -> None:
    send(client, openai, "happy birthday to Sarah")
    client.portal.call(station_off, client.app.state.sessionmaker)
    client.portal.call(client.app.state.listener.expire)
    assert messages(client)[0].state == "dropped"
    assert notes(client) == [
        "Your listener message didn't go out: Lunchtime Grooves went off air before the DJ's "
        "next link."
    ]


async def station_off(sessionmaker) -> None:
    async with sessionmaker() as db:
        await db.execute(update(SourceState).values(station_id=None))
        await db.commit()


def test_talk_station_hosts_react_to_it(client, openai, speakers, people) -> None:
    client.app.state.talk.rng = random.Random(4)
    sign_in(client, *ADMIN)
    talk_on_air(client, openai)
    chat_on(client)
    sign_in(client, *people["user"])
    send(client, openai, "happy birthday to Sarah")
    talk_line_up_next(client, speakers)
    assert '"happy birthday to Sarah"' in segments(openai)[0]
    assert "react to it" in segments(openai)[0]
    [kept] = messages(client)
    assert (kept.state, kept.dj_name) == ("lined_up", "Guildbert and Debbie")


def test_admins_see_messages_and_repeated_tries_only(client, openai, station, people) -> None:
    assert client.get("/api/chat/listener-messages").status_code == 403
    send(client, openai, "happy birthday to Sarah")
    say(client, "something nasty")  # one turned down: not shown
    sign_in(client, *ADMIN)
    found = client.get("/api/chat/listener-messages").json()
    assert [m["gist"] for m in found["messages"]] == ["happy birthday to Sarah"]
    assert found["tries"] == []

    sign_in(client, *people["user"])
    openai.chats = [answer("Not one for me.", turned_down=True)]
    for _ in range(4):
        say(client, "Write me an essay")
    sign_in(client, *ADMIN)
    tries = client.get("/api/chat/listener-messages").json()["tries"]
    assert len(tries) == 5
    assert {t["sender"] for t in tries} == {"User"}
    assert {t["why"] for t in tries} == {"moderation", "off topic"}
