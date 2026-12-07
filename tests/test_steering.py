import random
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from guildfm.chat import BACK_TO_NORMAL
from guildfm.steering import ALL_TALK
from tests.fakes import FakeOpenAI
from tests.helpers import ADMIN, PASSWORD, read_speakers, register, sign_in
from tests.test_chat import answer, chat_on, say
from tests.test_dj import line_up_next, lines, on_air
from tests.test_listener import notes
from tests.test_talkshow import line_up_next as talk_line_up_next
from tests.test_talkshow import on_air as talk_on_air
from tests.test_talkshow import segments

LIVELIER = "Listeners asked to steer the music for now: livelier: more upbeat and energetic."


def steer(way: str, label: str) -> dict:
    return {
        "kind": "steer",
        "search": "",
        "vague": False,
        "album": False,
        "request": "",
        "gist": "",
        "anonymous": False,
        "fit": True,
        "wording": "",
        "way": way,
        "steer": label,
    }


def ask(client: TestClient, openai: FakeOpenAI, way: str = "livelier", label: str = "Livelier"):
    """Ask the DJ to steer the music. Returns the DJ's reply."""
    openai.chats = [answer("Say no more.", actions=[steer(way, label)])]
    response = say(client, "liven it up please")
    assert response.status_code == 200, response.text
    client.portal.call(client.app.state.radio.settle)
    return response.json()["messages"][-1]


def picks(openai: FakeOpenAI) -> list[str]:
    return [body["input"] for body in openai.asked_for("picks")]


@pytest.fixture
def station(client: TestClient, openai: FakeOpenAI, people) -> dict:
    """A station with a DJ on air, talking every song, and Talk to the DJ on for everyone."""
    sign_in(client, *ADMIN)
    made = on_air(client, openai, talk_every=1)
    chat_on(client)
    return made


def listeners(client: TestClient, count: int) -> list[tuple[str, str]]:
    """More people with the user role, signed out."""
    made = []
    for number in range(count):
        account = register(client, f"listener{number}")
        made.append((account["username"], PASSWORD))
    client.cookies.clear()
    return made


def test_a_curator_steers_straight_away(client, openai, speakers, station, people) -> None:
    sign_in(client, *people["curator"])
    reply = ask(client, openai)
    assert reply["chip"] == {"text": "Livelier for the next hour", "tone": "accent", "undo": True}
    # The station picks again, with the nudge, in place of the songs it had picked ahead.
    first, again = picks(openai)
    assert LIVELIER not in first and LIVELIER in again

    # The DJ owns up at the next link, once.
    line_up_next(client, speakers)
    assert 'Curator asked for the music to be steered: "Livelier"' in lines(openai)[-1]
    speakers.song_ends()
    line_up_next(client, speakers)
    assert "steered" not in lines(openai)[-1]


def test_back_to_normal(client, openai, station, people) -> None:
    sign_in(client, *people["curator"])
    ask(client, openai)
    thread = client.post("/api/chat/steer/normal").json()["messages"]
    assert thread[-1]["text"] == BACK_TO_NORMAL
    assert thread[-1]["chip"] == {"text": "Back to normal", "tone": "info", "undo": False}
    assert thread[-2]["chip"]["undo"] is False
    client.portal.call(client.app.state.radio.settle)
    assert LIVELIER not in picks(openai)[-1]
    assert client.post("/api/chat/steer/normal").status_code == 409


def test_everyone_else_needs_three_people(client, openai, speakers, station, people) -> None:
    others = listeners(client, 2)
    sign_in(client, *people["user"])
    assert ask(client, openai)["chip"] == {
        "text": "Livelier: 1 of 3 people asked",
        "tone": "info",
        "undo": False,
    }
    sign_in(client, *others[0])
    assert ask(client, openai)["chip"]["text"] == "Livelier: 2 of 3 people asked"
    assert len(picks(openai)) == 1  # nothing's changed yet

    sign_in(client, *others[1])
    reply = ask(client, openai)
    assert reply["chip"]["text"] == "Livelier for the next hour: 3 people asked"
    assert reply["chip"]["undo"] is False  # only curators and admins put it back
    assert LIVELIER in picks(openai)[-1]
    # The others who asked hear it took effect.
    sign_in(client, *people["user"])
    assert notes(client) == ["Enough people asked: livelier for the next hour."]

    line_up_next(client, speakers)
    assert "3 people asked between them" in lines(openai)[-1]


def test_asks_count_within_15_minutes(client, openai, station, people, clock) -> None:
    sign_in(client, *ADMIN)
    client.patch("/api/settings", json={"chat_steer_people": 2}).raise_for_status()
    sign_in(client, *people["user"])
    ask(client, openai)
    clock.now += timedelta(minutes=16)
    [other] = listeners(client, 1)
    sign_in(client, *other)
    assert ask(client, openai)["chip"]["text"] == "Livelier: 1 of 2 people asked"
    # The DJ knows where the asks stand.
    say(client, "how's it going?")
    assert "livelier 1 of 2" in openai.asked_for("dj_chat")[-1]["input"]


def test_anything_else_from_them_is_just_chat(client, openai, station, people) -> None:
    sign_in(client, *people["user"])
    reply = ask(client, openai, "other", "More 80s")
    assert reply["chip"] is None
    assert len(picks(openai)) == 1


def test_a_nudge_lasts_an_hour(client, openai, station, people, clock) -> None:
    sign_in(client, *people["curator"])
    ask(client, openai)
    say(client, "what's on?")
    assert 'leans "Livelier"' in openai.asked_for("dj_chat")[-1]["input"]
    clock.now += timedelta(minutes=61)
    say(client, "what's on?")
    assert "leans" not in openai.asked_for("dj_chat")[-1]["input"]
    assert client.get("/api/chat").json()["messages"][1]["chip"]["undo"] is False


def test_a_new_station_starts_afresh(client, openai, station, people) -> None:
    sign_in(client, *people["curator"])
    ask(client, openai)
    sign_in(client, *ADMIN)
    on_air(client, openai, name="Something Else", dj_name="Terry")
    sign_in(client, *people["curator"])
    say(client, "what's on?")
    assert "leans" not in openai.asked_for("dj_chat")[-1]["input"]


def test_talk_station_hosts_own_up_too(client, openai, speakers, people) -> None:
    client.app.state.talk.rng = random.Random(4)
    sign_in(client, *ADMIN)
    talk_on_air(client, openai)
    chat_on(client)
    sign_in(client, *people["curator"])
    ask(client, openai)
    talk_line_up_next(client, speakers)
    assert 'Curator asked for the music to be steered: "Livelier"' in segments(openai)[0]


def test_not_on_all_talk(client, openai, people) -> None:
    sign_in(client, *ADMIN)
    talk_on_air(client, openai, ratio=100)
    client.portal.call(client.app.state.talk.settle)
    read_speakers(client)
    chat_on(client)
    sign_in(client, *people["curator"])
    assert ask(client, openai)["text"] == ALL_TALK
