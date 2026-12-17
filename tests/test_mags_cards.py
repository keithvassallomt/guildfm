"""The OK card and receipts for Mags' changes, written by GuildFM from the calls (mags/cards.py)."""

import json
from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient

from guildfm.mags.cards import (
    STALE_SECONDS,
    Names,
    card_item,
    carry_out,
    new_card,
    stale,
    words,
)
from guildfm.mags.tools import Toolbox
from tests.fakes import spotify_id
from tests.helpers import ADMIN, sign_in

DJ = {"name": "Guildbert", "personality": "Cheeky.", "voice": "cedar"}


def session(client: TestClient, username: str, password: str | None = None) -> str:
    sign_in(client, username, *([password] if password else []))
    return client.cookies["guildfm_session"]


async def _card(app: FastAPI, calls: list[tuple[str, dict]], session: str) -> dict[str, Any]:
    toolbox = Toolbox(app)
    items = []
    async with app.state.sessionmaker() as db:
        for name, arguments in calls:
            call = await toolbox.prepare(name, arguments, session)
            items.append(await card_item(call, Names(db, app.state)))
    return new_card(items)


def card(client: TestClient, who: str, *calls: tuple[str, dict]) -> dict[str, Any]:
    return client.portal.call(_card, client.app, list(calls), who)


def do_it(client: TestClient, card: dict, who: str) -> tuple[dict, list[dict]]:
    return client.portal.call(carry_out, Toolbox(client.app), card, who, 1000.0)


async def _receipt(app: FastAPI, name: str, arguments: dict, session: str) -> str:
    toolbox = Toolbox(app)
    call = await toolbox.prepare(name, arguments, session)
    async with app.state.sessionmaker() as db:
        return await words(call.tool.receipt, call, Names(db, app.state))


def user_id(client: TestClient, name: str) -> int:
    return next(u["id"] for u in client.get("/api/users").json() if u["display_name"] == name)


def test_a_card_names_what_it_touches(client: TestClient, people) -> None:
    admin = session(client, *ADMIN)
    curator = user_id(client, "Curator")
    made = card(
        client,
        admin,
        ("change_role", {"user_id": curator, "body": {"role": "admin"}}),
        ("delete_user", {"user_id": user_id(client, "User")}),
    )
    first, second = made["items"]
    assert first["title"] == "Make Curator an admin"
    assert second["title"] == "Delete User's account"
    assert second["about"] == "Delete someone's account for good."
    assert second["details"] == [] and second["outcome"] is None
    # Deleting one thing makes Do it red; changing a role doesn't.
    assert second["danger"] and not first["danger"]
    assert made["state"] == "waiting"


def test_a_card_shows_what_a_change_would_change(client: TestClient) -> None:
    admin = session(client, *ADMIN)
    station = client.post(
        "/api/stations", json={"name": "Lunchtime", "description": "Soul.", "djs": [DJ]}
    ).json()
    made = card(
        client,
        admin,
        (
            "change_station",
            {
                "station_id": station["id"],
                "body": {
                    "name": "Teatime",
                    "djs": [{**DJ, "id": station["djs"][0]["id"], "personality": "Grumpy."}],
                },
            },
        ),
    )
    (item,) = made["items"]
    assert item["title"] == "Change the Lunchtime station"
    assert item["changes"] == [
        {"label": "Name", "before": "Lunchtime", "after": "Teatime"},
        {"label": "Guildbert: Personality", "before": "Cheeky.", "after": "Grumpy."},
    ]


def test_a_new_things_card_lists_what_its_given(client: TestClient) -> None:
    admin = session(client, *ADMIN)
    station = client.post("/api/stations", json={"name": "Lunchtime", "description": "Soul."})
    station_id = station.json()["id"]
    made = card(
        client,
        admin,
        (
            "create_lineup",
            {
                "body": {
                    "name": "Office Day",
                    "slots": [{"start": 540, "end": 660, "station_id": station_id}],
                }
            },
        ),
    )
    (item,) = made["items"]
    assert item["title"] == "Make a line-up called Office Day"
    assert item["details"] == [{"label": "Slots", "value": "09:00 to 11:00: the Lunchtime station"}]


def test_a_new_stations_card_says_who_its_new_dj_would_be(client: TestClient) -> None:
    admin = session(client, *ADMIN)
    dj = {"name": "Dez", "personality": "Laid-back, loves a bad pun.", "voice": "cedar"}
    made = card(
        client,
        admin,
        ("create_station", {"body": {"name": "Friday Funk", "description": "Funk.", "djs": [dj]}}),
    )
    djs = next(d for d in made["items"][0]["details"] if d["label"] == "DJs")
    assert djs["value"] == "Dez (cedar voice): Laid-back, loves a bad pun."


def test_do_it_runs_the_calls_as_the_person_pressing(client: TestClient, people) -> None:
    admin = session(client, *ADMIN)
    gone = user_id(client, "User")
    made = card(client, admin, ("delete_user", {"user_id": gone}))
    done, once = do_it(client, made, admin)
    assert done["state"] == "done" and done["handled_at"] == 1000.0
    assert done["items"][0]["outcome"] == {"ok": True, "problem": None}
    assert once == [{}]
    assert gone not in [u["id"] for u in client.get("/api/users").json()]


def test_a_refused_change_stops_the_rest(client: TestClient, people) -> None:
    admin = session(client, *ADMIN)
    me = user_id(client, "Admin")
    other = user_id(client, "User")
    made = card(
        client,
        admin,
        ("delete_user", {"user_id": me}),  # nobody can delete themselves
        ("delete_user", {"user_id": other}),
    )
    done, _ = do_it(client, made, admin)
    assert done["state"] == "refused"
    assert [item["outcome"]["problem"] for item in done["items"]] == [
        "Another admin has to change your account.",
        "Not done, as the change before it wasn't.",
    ]
    assert other in [u["id"] for u in client.get("/api/users").json()]


def test_do_it_checks_who_presses_it(client: TestClient, people) -> None:
    admin = session(client, *ADMIN)
    made = card(client, admin, ("delete_user", {"user_id": user_id(client, "User")}))
    curator = session(client, *people["curator"])
    done, _ = do_it(client, made, curator)
    assert done["items"][0]["outcome"]["problem"] == "You don't have permission to do that."


def test_a_temporary_password_is_shown_once_and_not_kept(client: TestClient) -> None:
    admin = session(client, *ADMIN)
    made = card(
        client, admin, ("add_user", {"body": {"username": "sam", "display_name": "Sam Okafor"}})
    )
    assert made["items"][0]["title"] == "Add Sam Okafor (sam)"
    done, once = do_it(client, made, admin)
    assert done["state"] == "done"
    password = once[0]["temporary_password"]
    assert password and password not in json.dumps(done)


def test_cards_go_stale() -> None:
    waiting = new_card([])
    assert not stale(waiting, made_at=0, now=STALE_SECONDS, moved_on=False)
    assert stale(waiting, made_at=0, now=STALE_SECONDS + 1, moved_on=False)
    assert stale(waiting, made_at=0, now=5, moved_on=True)
    assert not stale({**waiting, "state": "done"}, made_at=0, now=10**6, moved_on=True)


def test_receipts_use_names(client: TestClient, people) -> None:
    user = session(client, *people["user"])
    queued = client.post("/api/queue", json={"track_id": spotify_id("dreams")}).json()
    entry = queued["waiting"][0]["id"]
    receipt = client.portal.call(
        _receipt, client.app, "vote", {"entry_id": entry, "body": {"value": 1}}, user
    )
    assert receipt.startswith("Thumbs up on Dreams · ")
