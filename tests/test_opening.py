from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from tests.fakes import FakeOpenAI, FakeSpeakers, mp3, spotify_id
from tests.helpers import ADMIN, read_speakers, sign_in

LONDON = ZoneInfo("Europe/London")
FLEETWOOD = [
    {"title": f"Song {n}", "artist": "Fleetwood Mac", "note": f"Note {n}"} for n in range(1, 13)
]


@pytest.fixture(autouse=True)
def no_waiting(client: TestClient) -> None:
    """Clips play instantly here."""

    async def nap(seconds: float) -> None:
        pass

    client.app.state.announcer.sleep = nap


def at(clock, day: int, hour: int, minute: int = 0) -> None:
    """Set the time in the office: day 13 of October 2026 is a Tuesday."""
    clock.now = datetime(2026, 10, day, hour, minute, tzinfo=LONDON)


def tick(client: TestClient) -> None:
    client.portal.call(client.app.state.schedule.tick)


def settle(client: TestClient) -> None:
    for part in ("radio", "dj", "opening"):
        client.portal.call(getattr(client.app.state, part).settle)


def jingle(client: TestClient, name: str, seconds: float, **params) -> None:
    client.post(
        "/api/jingles",
        params={"name": name, **params},
        content=mp3(seconds),
        headers={"content-type": "audio/mpeg"},
    ).raise_for_status()


def on_air(client: TestClient, openai: FakeOpenAI, clock) -> dict:
    """A show with a DJ on all day from a line-up, playing on Tuesday afternoon."""
    openai.picks = FLEETWOOD
    body = {
        "name": "Lunchtime Grooves",
        "description": "Upbeat soul.",
        "dj": True,
        "dj_name": "Della",
        "personality": "Warm.",
        "voice": "ash",
    }
    station = client.post("/api/stations", json=body).json()
    jingle(client, "GuildFM sting", 4.0)  # a system ident
    jingle(client, "Grooves sting", 12.0, station_id=station["id"])
    slot = {"station_id": station["id"], "start": 8 * 60, "end": 18 * 60}
    lineup = client.post(
        "/api/lineups", json={"name": "Office Day", "description": "A day.", "slots": [slot]}
    ).json()
    at(clock, 13, 17, 50)
    client.post(f"/api/lineups/{lineup['id']}/play").raise_for_status()
    settle(client)
    tick(client)
    client.post("/api/playback/play").raise_for_status()
    return station


def towards_closing(client: TestClient, openai: FakeOpenAI, speakers: FakeSpeakers, clock):
    """Just before six, the DJ's next line and the song after it go on the speakers. Returns
    what's on them."""
    openai.line = {"script": "Nearly six. Dance your way out."}
    at(clock, 13, 17, 58)
    speakers.track_position = 190
    read_speakers(client)
    settle(client)
    client.portal.call(client.app.state.announcer.tick)
    return {item.uri for item in speakers.queue}


def test_the_day_opens_afresh_with_an_ident_and_the_djs_welcome(
    client: TestClient, openai: FakeOpenAI, speakers: FakeSpeakers, clock
) -> None:
    sign_in(client, *ADMIN)
    on_air(client, openai, clock)
    evening = towards_closing(client, openai, speakers, clock)
    assert any(uri.startswith("http") for uri in evening)  # the DJ's line is waiting
    at(clock, 13, 18)
    tick(client)
    assert speakers.transport == "PAUSED_PLAYBACK"

    # A couple of minutes before opening, the welcome is written for the start of the day.
    openai.line = {"script": "Morning, all. Lunchtime Grooves until six."}
    at(clock, 14, 7, 58)
    tick(client)
    settle(client)
    prompt = openai.asked_for("dj_line")[-1]["input"]
    assert "GuildFM is just coming on for the day" in prompt
    show = "Your show, Lunchtime Grooves, part of the Office Day line-up, runs until 18:00."
    assert show in prompt
    assert "Just played" not in prompt
    assert speakers.transport == "PAUSED_PLAYBACK"  # nothing plays before opening time
    first = client.get("/api/queue").json()["next"]

    # At opening time the speakers start on GuildFM's own ident and the welcome, as one clip,
    # with none of the evening's leftovers. The first song waits until the clip nearly ends.
    at(clock, 14, 8)
    tick(client)
    (clip,) = speakers.took_over[-1]
    assert "/media/speech/" in clip.uri
    assert clip.seconds == pytest.approx(openai.seconds + 4.0, abs=0.5)  # the system ident
    assert speakers.transport == "PLAYING"
    assert not evening & {item.uri for item in speakers.queue}
    speakers.track_position = 192
    read_speakers(client)
    assert speakers.queue[0].uri == clip.uri
    assert [first["track"]["id"] in item.uri for item in speakers.queue[1:]] == [True]


def test_a_request_lined_up_at_closing_plays_first_the_cut_off_one_doesnt(
    client: TestClient, speakers: FakeSpeakers, clock
) -> None:
    # No DJ and no jingles: the day starts with its first song, straight away.
    sign_in(client, *ADMIN)
    at(clock, 13, 17, 50)
    tick(client)
    for song in ("dreams", "gyow"):
        client.post("/api/queue", json={"track_id": spotify_id(song)}).raise_for_status()
    client.post("/api/playback/play").raise_for_status()
    speakers.track_position = 190
    read_speakers(client)  # Go Your Own Way is lined up after Dreams
    at(clock, 13, 18)
    tick(client)

    at(clock, 14, 8)
    tick(client)
    assert [spotify_id("gyow") in item.uri for item in speakers.took_over[-1]] == [True]
    assert spotify_id("dreams") not in client.get("/api/queue").text


def test_play_after_hours_isnt_started_over_at_opening(
    client: TestClient, openai: FakeOpenAI, speakers: FakeSpeakers, clock
) -> None:
    sign_in(client, *ADMIN)
    on_air(client, openai, clock)
    at(clock, 13, 18)
    tick(client)
    at(clock, 14, 7, 30)
    tick(client)
    client.post("/api/playback/play").raise_for_status()  # someone's in early
    took_over = len(speakers.took_over)
    asked = len(openai.asked_for("dj_line"))

    at(clock, 14, 7, 58)
    tick(client)
    settle(client)
    at(clock, 14, 8)
    tick(client)
    assert len(speakers.took_over) == took_over
    assert len(openai.asked_for("dj_line")) == asked
