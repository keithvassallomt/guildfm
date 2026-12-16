import time

import pytest
from fastapi.testclient import TestClient

from guildfm.models import Play, Track
from tests.fakes import FakeElevenLabs, FakeOpenAI, FakeSpeakers, spotify_id
from tests.helpers import ADMIN, read_speakers, sign_in

FLEETWOOD = [
    {"title": f"Song {n}", "artist": "Fleetwood Mac", "note": f"Note {n}"} for n in range(1, 13)
]


@pytest.fixture(autouse=True)
def no_waiting(client: TestClient) -> None:
    """Clips play instantly here."""

    async def nap(seconds: float) -> None:
        pass

    client.app.state.announcer.sleep = nap


def on_air(client: TestClient, openai: FakeOpenAI, **fields) -> dict:
    """A station with a DJ, on and playing its first song."""
    openai.picks = FLEETWOOD
    body = {
        "name": "Lunchtime Grooves",
        "description": "Upbeat soul.",
        "dj": True,
        "dj_name": "Della",
        "personality": "Warm northern host.",
        "voice": "ash",
        **fields,
    }
    station = client.post("/api/stations", json=body).json()
    client.post(f"/api/stations/{station['id']}/play").raise_for_status()
    client.portal.call(client.app.state.radio.settle)
    client.post("/api/playback/play").raise_for_status()
    return station


def line_up_next(client: TestClient, speakers: FakeSpeakers) -> None:
    """Nearly the end: the next song goes to the speakers and the DJ has its say."""
    speakers.track_position = 190
    read_speakers(client)
    client.portal.call(client.app.state.dj.settle)


def next_song(client: TestClient, speakers: FakeSpeakers) -> None:
    line_up_next(client, speakers)
    speakers.song_ends()
    read_speakers(client)


def tick(client: TestClient) -> None:
    client.portal.call(client.app.state.announcer.tick)


def lines(openai: FakeOpenAI) -> list[str]:
    return [body["input"] for body in openai.asked_for("dj_line")]


def test_the_dj_talks_when_the_station_comes_on_then_every_few_songs(client, openai, speakers):
    sign_in(client, *ADMIN)
    on_air(client, openai, talk_every=2)
    line_up_next(client, speakers)
    assert len(lines(openai)) == 1
    prompt = lines(openai)[0]
    assert 'Just played: "Song 1" by Fleetwood Mac.' in prompt
    assert 'Up next: "Song 2" by Fleetwood Mac. Why it was picked: Note 2' in prompt
    instructions = openai.asked_for("dj_line")[0]["instructions"]
    assert "Della" in instructions and "Warm northern host." in instructions
    # The Guild is a co-working space: nobody there shares an employer.
    assert "the Guild, a co-working space" in instructions and "office" not in instructions

    speakers.song_ends()
    read_speakers(client)
    next_song(client, speakers)  # Song 3: one song since it talked
    assert len(lines(openai)) == 1
    line_up_next(client, speakers)  # Song 4: two
    assert len(lines(openai)) == 2


def test_the_dj_talks_again_when_the_station_comes_back_on(client, openai, speakers) -> None:
    sign_in(client, *ADMIN)
    station = on_air(client, openai, talk_every=3)
    line_up_next(client, speakers)
    assert len(lines(openai)) == 1
    speakers.song_ends()
    read_speakers(client)
    client.delete("/api/source").raise_for_status()
    client.post(f"/api/stations/{station['id']}/play").raise_for_status()
    client.portal.call(client.app.state.radio.settle)
    line_up_next(client, speakers)
    assert len(lines(openai)) == 2


def test_the_weather_is_only_now_and_then_even_on_the_first_line(client, openai, speakers):
    sign_in(client, *ADMIN)
    on_air(client, openai, global_awareness=True)
    line_up_next(client, speakers)
    assert "Bring up the weather, the time or the news only now and then" in lines(openai)[0]


def test_between_songs(client: TestClient, openai: FakeOpenAI, speakers) -> None:
    sign_in(client, *ADMIN)
    station = on_air(client, openai)
    client.portal.call(client.app.state.avatars.settle)
    avatar = client.get(f"/api/stations/{station['id']}").json()["djs"][0]["art_url"]
    openai.line = {"script": "That was Song 1. Here's Song 2."}
    line_up_next(client, speakers)
    voiced = openai.requests[-1]
    assert (voiced["voice"], voiced["input"]) == ("ash", "That was Song 1. Here's Song 2.")
    assert "Speak as Della" in voiced["instructions"]

    # Into the Sonos queue just before Song 2, so every room plays it in step, with no pause.
    # Song 2 comes off the speakers until the line is nearly over: the office speakers cut off
    # a song that waited in their queue behind a long clip.
    tick(client)
    song_1, line = speakers.queue
    assert "/media/speech/" in line.uri
    assert "<dc:title>Della</dc:title>" in line.metadata
    speakers.song_ends()
    read_speakers(client)
    state = client.get("/api/playback").json()
    # Who's talking, for the kiosk to show while the record shows GuildFM's logo, and their
    # face, for Now Playing to show in place of it.
    assert (state["dj_talking"], state["clip_title"]) == (True, "Della")
    assert state["clip_avatars"] == [avatar]
    assert speakers.queue == [song_1, line]
    speakers.track_position = 191  # nine seconds of the line left: Song 2 goes on
    read_speakers(client)
    _, _, song_2 = speakers.queue
    assert spotify_id("fm2") in song_2.uri
    speakers.song_ends()
    read_speakers(client)
    # Once it has played, it comes back out, so Previous goes back to Song 1.
    assert speakers.queue == [song_1, song_2]
    assert (speakers.position, speakers.transport) == (2, "PLAYING")
    state = client.get("/api/playback").json()
    assert (state["dj_talking"], state["clip_title"], state["clip_avatars"]) == (False, None, [])
    assert client.get("/api/queue").json()["playing"]["track"]["title"] == "Song 2"
    assert speakers.clips == []
    # The DJ isn't an announcement, so it stays out of the announcements log.
    assert client.get("/api/announcements").json()["recent"] == []


def test_the_song_after_a_line_goes_on_when_its_due_in_ten_seconds(client, openai, speakers):
    """The office speakers cut off a song 40 to 48 s in if it had waited in their queue behind
    a clip of about 25 s or more. So the song after the DJ's line goes on to the speakers only
    once it's due within ten seconds, counting the line still to come."""
    sign_in(client, *ADMIN)
    on_air(client, openai)
    openai.line = {"script": "That was Song 1. Here's Song 2."}
    line_up_next(client, speakers)
    tick(client)  # the line goes in, three seconds long, and Song 2 comes off
    assert len(speakers.queue) == 2
    speakers.track_position = 192  # 8 s of Song 1 and the line's 3: due in 11
    read_speakers(client)
    assert len(speakers.queue) == 2
    speakers.track_position = 194  # due in 9
    read_speakers(client)
    _, line, song_2 = speakers.queue
    assert "/media/speech/" in line.uri and spotify_id("fm2") in song_2.uri


def test_skipping_the_line_goes_on_to_the_song_held_back(client, openai, speakers) -> None:
    sign_in(client, *ADMIN)
    on_air(client, openai)
    openai.line = {"script": "Here's Song 2."}
    line_up_next(client, speakers)
    tick(client)
    speakers.song_ends()  # the line starts
    read_speakers(client)
    client.post("/api/playback/skip").raise_for_status()
    assert spotify_id("fm2") in speakers.queue[speakers.position - 1].uri
    assert speakers.transport == "PLAYING"


def test_speakers_that_stop_at_the_end_of_a_line_go_straight_on(client, openai, speakers) -> None:
    sign_in(client, *ADMIN)
    on_air(client, openai)
    openai.line = {"script": "That was Song 1. Here's Song 2."}
    line_up_next(client, speakers)
    tick(client)
    speakers.song_ends()  # the DJ talks
    read_speakers(client)
    # As the office speakers often do, they stop at the end of the line and go back to the start
    # of their queue instead of going on to Song 2. GuildFM starts it on the next reading.
    speakers.next_song_fails()
    read_speakers(client)
    assert speakers.transport == "PLAYING"
    assert client.get("/api/queue").json()["playing"]["track"]["title"] == "Song 2"


def test_between_songs_with_a_pause_if_the_queue_wont_take_it(client, openai, speakers) -> None:
    sign_in(client, *ADMIN)
    on_air(client, openai)
    openai.line = {"script": "That was Song 1. Here's Song 2."}
    speakers.queue_refuses_clips = True
    line_up_next(client, speakers)
    tick(client)
    assert {clip.music for clip in speakers.clips} == {"PAUSED_PLAYBACK"}
    assert (speakers.position, speakers.transport) == (2, "PLAYING")


def test_a_line_between_songs_comes_off_with_its_song(client, openai, speakers) -> None:
    sign_in(client, *ADMIN)
    on_air(client, openai)
    openai.line = {"script": "That was Song 1. Here's Song 2."}
    line_up_next(client, speakers)
    tick(client)
    assert len(speakers.queue) == 2  # Song 1 and the line, with Song 2 held back
    client.delete("/api/source").raise_for_status()  # Song 2 goes, and its line comes off
    assert len(speakers.queue) == 1
    assert client.app.state.playback.upcoming_keys == set()


def test_a_line_too_late_for_the_queue_is_let_go(client: TestClient, openai, speakers) -> None:
    sign_in(client, *ADMIN)
    on_air(client, openai)
    line_up_next(client, speakers)
    speakers.track_position = 198  # two seconds left: too late to go in the queue
    read_speakers(client)
    tick(client)
    speakers.song_ends()
    read_speakers(client)
    tick(client)
    # Never over the music, which would echo from room to room.
    assert speakers.clips == []
    assert not any("/media/" in item.uri for item in speakers.queue)
    assert speakers.position == 2


def test_a_line_for_a_song_that_doesnt_come_is_dropped(client, openai, speakers) -> None:
    sign_in(client, *ADMIN)
    on_air(client, openai)
    openai.line = {"script": "Here's Song 2."}
    line_up_next(client, speakers)
    client.delete("/api/source").raise_for_status()  # Song 2 comes back off the speakers
    speakers.song_ends()
    read_speakers(client)
    tick(client)
    assert speakers.clips == []


def test_no_crossfade_into_or_out_of_the_dj(client: TestClient, openai, speakers) -> None:
    sign_in(client, *ADMIN)
    on_air(client, openai, crossfade=True)
    line_up_next(client, speakers)
    assert speakers.crossfade is True  # Song 2 is lined up, to fade into
    tick(client)  # the DJ's line goes in ahead of it
    assert speakers.crossfade is False
    speakers.song_ends()  # the DJ talks
    read_speakers(client)
    assert speakers.crossfade is False
    speakers.song_ends()  # Song 2, which fades into the next song again
    read_speakers(client)
    assert speakers.crossfade is True


def test_request_shout_outs(client: TestClient, people, openai: FakeOpenAI, speakers) -> None:
    sign_in(client, *ADMIN)
    on_air(client, openai, talk_every=10)
    next_song(client, speakers)  # the DJ says hello with Song 2

    sign_in(client, *people["user"])
    client.patch("/api/me", json={"announce_requests": False}).raise_for_status()
    client.post("/api/queue", json={"track_id": spotify_id("dreams")}).raise_for_status()
    next_song(client, speakers)
    # The user opted out: it isn't time to talk, but the DJ says it's a request, with no name.
    assert len(lines(openai)) == 2
    assert "It's a request, from someone who'd rather not be named." in lines(openai)[-1]
    assert "User" not in lines(openai)[-1]

    sign_in(client, *people["curator"])
    client.post("/api/queue", json={"track_id": spotify_id("gyow")}).raise_for_status()
    line_up_next(client, speakers)
    assert 'Up next: "Go Your Own Way" by Fleetwood Mac. Curator requested it' in lines(openai)[-1]


def test_requests_arent_mentioned_when_the_station_says_not_to(client, people, openai, speakers):
    sign_in(client, *ADMIN)
    on_air(client, openai, announce_requests=False)
    sign_in(client, *people["user"])
    client.post("/api/queue", json={"track_id": spotify_id("dreams")}).raise_for_status()
    line_up_next(client, speakers)
    assert "User" not in lines(openai)[0]
    assert "request" not in lines(openai)[0]


def test_the_dj_knows_the_time_and_with_global_awareness_the_weather(client, openai, speakers):
    sign_in(client, *ADMIN)
    on_air(client, openai, global_awareness=True)
    line_up_next(client, speakers)
    assert "It's Tuesday 13 October, 10:00, morning." in lines(openai)[0]
    assert "The weather in Carlisle, Cumbria, UK right now: light rain" in lines(openai)[0]


def test_without_global_awareness_just_the_time(client, openai, speakers) -> None:
    sign_in(client, *ADMIN)
    on_air(client, openai)
    line_up_next(client, speakers)
    assert "It's Tuesday 13 October, 10:00, morning." in lines(openai)[0]
    assert "weather" not in lines(openai)[0]


def test_no_dj_no_talking(client: TestClient, openai: FakeOpenAI, speakers) -> None:
    sign_in(client, *ADMIN)
    on_air(client, openai, dj=False)
    line_up_next(client, speakers)
    assert lines(openai) == []


def test_when_the_ai_fails_the_dj_stays_quiet(client, openai: FakeOpenAI, speakers) -> None:
    sign_in(client, *ADMIN)
    on_air(client, openai)
    openai.down = True
    next_song(client, speakers)
    tick(client)
    assert speakers.clips == []
    assert client.get("/api/queue").json()["playing"]["track"]["title"] == "Song 2"


def test_the_dj_knows_about_repeat_requests(client: TestClient, people, openai, speakers) -> None:
    sign_in(client, *ADMIN)
    on_air(client, openai, talk_every=10)
    sign_in(client, *people["user"])
    client.post("/api/queue", json={"track_id": spotify_id("dreams")}).raise_for_status()
    next_song(client, speakers)  # Dreams, for User
    next_song(client, speakers)  # Song 2, from the station
    client.post("/api/queue", json={"track_id": spotify_id("dreams")}).raise_for_status()  # again
    sign_in(client, *people["curator"])
    entry = client.get("/api/queue").json()["waiting"][0]
    client.post(f"/api/queue/{entry['id']}/vote", json={"value": 1}).raise_for_status()
    line_up_next(client, speakers)

    prompt = lines(openai)[-1]
    assert (
        "This song has played once in the last week, most recently a moment ago, "
        "requested by User." in prompt
    )
    assert "Fleetwood Mac has played 3 times in the last week." in prompt
    assert "Votes on this request: 1 up, 0 down." in prompt
    assert "User has asked for Fleetwood Mac once before in the last week." in prompt
    assert "request to play in the last week" not in prompt  # their 2nd: not a round number
    assert "teasing" in openai.asked_for("dj_line")[-1]["instructions"]


async def _requested_before(sessionmaker, user: int, times: int) -> None:
    """`times` songs by another artist that `user` asked for and that played an hour ago."""
    async with sessionmaker() as db:
        track = Track(
            id=spotify_id("africa"),
            title="Africa",
            artists="Toto",
            album="Toto IV",
            duration_ms=295000,
            explicit=False,
            art_url=None,
        )
        played = time.time() - 60 * 60
        db.add(track)
        db.add_all(
            Play(track_id=track.id, requested_by=user, played_at=played) for _ in range(times)
        )
        await db.commit()


def test_the_dj_hears_how_many_songs_someone_requested_only_on_a_round_number(
    client: TestClient, people, openai, speakers
) -> None:
    sign_in(client, *ADMIN)
    on_air(client, openai, talk_every=10)
    user = sign_in(client, *people["user"])
    client.portal.call(_requested_before, client.app.state.sessionmaker, user["id"], 9)
    client.post("/api/queue", json={"track_id": spotify_id("dreams")}).raise_for_status()
    next_song(client, speakers)  # Dreams: their 10th
    assert "This is User's 10th request to play in the last week." in lines(openai)[-1]

    client.post("/api/queue", json={"track_id": spotify_id("gyow")}).raise_for_status()
    line_up_next(client, speakers)  # Go Your Own Way: their 11th
    assert "request to play in the last week" not in lines(openai)[-1]
    assert "User has asked for Fleetwood Mac once before in the last week." in lines(openai)[-1]


def vote_on_playing(client: TestClient, value: int) -> None:
    playing = client.get("/api/queue").json()["playing"]
    client.post(f"/api/queue/{playing['id']}/vote", json={"value": value}).raise_for_status()


def test_the_dj_knows_the_votes_on_the_song_that_just_played(client, people, openai, speakers):
    sign_in(client, *ADMIN)
    on_air(client, openai)
    vote_on_playing(client, 1)
    sign_in(client, *people["user"])
    vote_on_playing(client, 1)
    sign_in(client, *people["curator"])
    vote_on_playing(client, -1)
    line_up_next(client, speakers)
    prompt = lines(openai)[0]
    assert "Votes on the song that just played, so far: 2 up, 1 down." in prompt
    assert "Bring up the votes only now and then, not every time" in prompt


def test_no_votes_nothing_about_them(client: TestClient, openai, speakers) -> None:
    sign_in(client, *ADMIN)
    on_air(client, openai)
    line_up_next(client, speakers)
    assert "vote" not in lines(openai)[0].lower()


def test_the_dj_knows_about_thumbs_down_on_a_station_song(client, openai, speakers) -> None:
    sign_in(client, *ADMIN)
    on_air(client, openai)
    coming = client.get("/api/queue").json()["source"]["upcoming"][0]["track"]["id"]
    client.post("/api/source/vote", json={"track_id": coming, "down": True}).raise_for_status()
    line_up_next(client, speakers)
    assert (
        "1 person gave the song up next a thumbs down while it was coming up, not enough to "
        "skip it." in lines(openai)[0]
    )


def test_votes_on_a_request_dont_give_it_away_as_one(client, people, openai, speakers) -> None:
    sign_in(client, *ADMIN)
    on_air(client, openai, announce_requests=False)
    sign_in(client, *people["user"])
    client.post("/api/queue", json={"track_id": spotify_id("dreams")}).raise_for_status()
    entry = client.get("/api/queue").json()["waiting"][0]
    client.post(f"/api/queue/{entry['id']}/vote", json={"value": 1}).raise_for_status()
    line_up_next(client, speakers)
    prompt = lines(openai)[0]
    assert "Votes on the song up next: 1 up, 0 down." in prompt
    assert "request" not in prompt


def test_the_dj_knows_the_votes_from_the_last_time_it_played(client, people, openai, speakers):
    sign_in(client, *ADMIN)
    on_air(client, openai, talk_every=10)
    sign_in(client, *people["user"])
    client.post("/api/queue", json={"track_id": spotify_id("dreams")}).raise_for_status()
    next_song(client, speakers)  # Dreams, for User
    vote_on_playing(client, 1)
    next_song(client, speakers)  # Song 2, from the station
    client.post("/api/queue", json={"track_id": spotify_id("dreams")}).raise_for_status()
    line_up_next(client, speakers)
    assert "Votes on the song up next the last time it played: 1 up, 0 down." in lines(openai)[-1]


def test_people_who_opted_out_arent_named_in_the_history(client, people, openai, speakers):
    sign_in(client, *ADMIN)
    on_air(client, openai, talk_every=10)
    sign_in(client, *people["user"])
    client.patch("/api/me", json={"announce_requests": False}).raise_for_status()
    client.post("/api/queue", json={"track_id": spotify_id("dreams")}).raise_for_status()
    next_song(client, speakers)  # Dreams, for User
    next_song(client, speakers)  # Song 2, from the station
    sign_in(client, *people["curator"])
    client.post("/api/queue", json={"track_id": spotify_id("dreams")}).raise_for_status()
    line_up_next(client, speakers)
    prompt = lines(openai)[-1]
    assert "requested by someone." in prompt
    assert "User" not in prompt


# Stand-ins

ELEVEN = "elevenlabs:guildbert01"


def instructions(openai: FakeOpenAI) -> list[str]:
    return [body["instructions"] for body in openai.asked_for("dj_line")]


def test_with_elevenlabs_credits_the_usual_dj_talks(client, openai, elevenlabs, speakers) -> None:
    sign_in(client, *ADMIN)
    on_air(client, openai, voice=ELEVEN)
    line_up_next(client, speakers)
    assert [r["voice"] for r in elevenlabs.requests] == ["guildbert01"]
    assert openai.requests == []
    assert "filling in" not in instructions(openai)[0]


def test_out_of_elevenlabs_credits_a_stand_in_covers(
    client, openai, elevenlabs: FakeElevenLabs, speakers
) -> None:
    sign_in(client, *ADMIN)
    elevenlabs.subscription["character_count"] = 130_800  # 200 left: not enough for a line
    on_air(client, openai, voice=ELEVEN)
    line_up_next(client, speakers)
    assert elevenlabs.requests == []  # not even tried
    assert [r["voice"] for r in openai.requests] == ["cedar"]
    told = instructions(openai)
    assert len(told) == 1
    assert told[0].startswith("You are Clive, the DJ on Lunchtime Grooves")
    assert "filling in for Della, the usual DJ on Lunchtime Grooves" in told[0]
    assert "Warm northern host." not in told[0]  # Clive is his own person
    assert "[laughs]" not in told[0]  # an OpenAI voice would read audio tags out
    # With his own face on Now Playing.
    tick(client)
    speakers.song_ends()
    read_speakers(client)
    state = client.get("/api/playback").json()
    assert (state["clip_title"], state["clip_avatars"]) == ("Clive", ["/djs/clive.webp"])


def test_when_elevenlabs_fails_the_line_is_written_again_for_the_stand_in(
    client, openai, elevenlabs: FakeElevenLabs, speakers
) -> None:
    sign_in(client, *ADMIN)
    dj = {"name": "Della", "personality": "Warm.", "voice": ELEVEN, "stand_in": "female"}
    on_air(client, openai, djs=[dj])
    elevenlabs.status, elevenlabs.detail = 401, {"status": "quota_exceeded"}
    line_up_next(client, speakers)
    assert [r["voice"] for r in elevenlabs.requests] == ["guildbert01"]
    assert [r["voice"] for r in openai.requests] == ["marin"]
    first, again = instructions(openai)
    assert "You are Della" in first and "filling in" not in first
    assert "You are Bev" in again and "filling in for Della" in again


def test_a_dj_with_an_openai_voice_needs_no_stand_in(client, openai, elevenlabs, speakers) -> None:
    sign_in(client, *ADMIN)
    elevenlabs.subscription["character_count"] = 131_000
    on_air(client, openai)
    line_up_next(client, speakers)
    assert [r["voice"] for r in openai.requests] == ["ash"]
    assert "filling in" not in instructions(openai)[0]


def test_a_new_excuse_every_time() -> None:
    import random

    from guildfm.standins import EXCUSES, Excuses

    excuses = Excuses(random.Random(1))
    given = [excuses.next("Guildbert") for _ in range(len(EXCUSES) * 5)]
    # Every one before any comes back, and never the same one twice running.
    for start in range(0, len(given), len(EXCUSES)):
        assert sorted(given[start : start + len(EXCUSES)]) == sorted(EXCUSES)
    assert all(one != another for one, another in zip(given, given[1:], strict=False))
    # The name's case doesn't matter.
    assert excuses.next("guildbert") != given[-1]
