"""Mags' tools: GuildFM's own marked routes, called inside GuildFM as the person asking."""

import json
from typing import Any

from fastapi.testclient import TestClient

from guildfm.mags.tools import SECRET, Outcome, Toolbox, ToolError, for_ai
from tests.fakes import spotify_id
from tests.helpers import ADMIN, sign_in

DJ = {"name": "Guildbert", "personality": "Cheeky.", "voice": "cedar", "look": "Bow tie."}


def session(client: TestClient, username: str, password: str | None = None) -> str:
    """Sign the client in as someone, and keep their session for Mags' calls."""
    sign_in(client, username, *([password] if password else []))
    return client.cookies["guildfm_session"]


def run(client: TestClient, toolbox: Toolbox, name: str, who: str, **arguments) -> Outcome:
    return client.portal.call(toolbox.run, name, arguments, who)


def refs(schema: Any) -> list[str]:
    """Any references left in a schema."""
    if isinstance(schema, dict):
        found = [schema["$ref"]] if "$ref" in schema else []
        return found + [ref for value in schema.values() for ref in refs(value)]
    if isinstance(schema, list):
        return [ref for value in schema for ref in refs(value)]
    return []


def test_only_marked_routes_are_tools(client: TestClient) -> None:
    toolbox = Toolbox(client.app)
    assert "list_users" in toolbox.tools and "delete_user" in toolbox.tools
    paths = {(tool.method, tool.path) for tool in toolbox.tools.values()}
    assert ("POST", "/api/auth/login") not in paths
    assert ("POST", "/api/me/password") not in paths
    assert {tool.area for tool in toolbox.in_area("users")} == {"users"}


def test_definitions_stand_on_their_own(client: TestClient) -> None:
    for tool in Toolbox(client.app).tools.values():
        definition = tool.definition()
        assert definition["type"] == "function" and definition["description"]
        assert refs(definition["parameters"]) == [], tool.name
        for param in tool.path_params:
            assert param in definition["parameters"]["required"], tool.name


def test_the_older_one_dj_form_is_hidden(client: TestClient) -> None:
    tool = Toolbox(client.app).tools["create_station"]
    fields = tool.parameters["properties"]["body"]["properties"]
    assert "djs" in fields and "description" in fields
    assert not {"dj", "dj_id", "dj_name", "personality", "voice"} & set(fields)


def test_calls_go_as_the_person_asking(client: TestClient, people) -> None:
    toolbox = Toolbox(client.app)
    admin = session(client, *ADMIN)
    curator = session(client, *people["curator"])

    users = run(client, toolbox, "list_users", admin)
    assert users.ok and {"Admin", "Curator", "User"} <= {u["display_name"] for u in users.data}

    refused = run(client, toolbox, "list_users", curator)
    assert (refused.status, refused.problem) == (403, "You don't have permission to do that.")

    # A request is in their name, as from the app.
    user = session(client, *people["user"])
    queued = run(client, toolbox, "request", user, body={"track_id": spotify_id("dreams")})
    assert queued.ok
    assert queued.data["waiting"][0]["requested_by"]["display_name"] == "User"


def test_the_routes_own_checks_explain_a_no(client: TestClient) -> None:
    toolbox = Toolbox(client.app)
    admin = session(client, *ADMIN)
    missing = run(client, toolbox, "create_station", admin, body={"name": "Lunchtime"})
    assert missing.status == 422 and "description" in missing.problem
    assert run(client, toolbox, "delete_user", admin).problem == "delete_user needs user_id."
    assert run(client, toolbox, "nope", admin).problem == "There's no tool called nope."
    gone = run(client, toolbox, "station", admin, station_id=999)
    assert (gone.status, gone.problem) == (404, "That station doesn't exist any more.")


def test_a_change_only_gives_what_changes(client: TestClient) -> None:
    toolbox = Toolbox(client.app)
    admin = session(client, *ADMIN)
    made = run(
        client,
        toolbox,
        "create_station",
        admin,
        body={"name": "Lunchtime", "description": "Soul.", "djs": [DJ], "talk_every": 5},
    )
    assert made.ok, made.problem
    station = made.data

    call = client.portal.call(
        toolbox.prepare,
        "change_station",
        {"station_id": station["id"], "body": {"name": "Teatime"}},
        admin,
    )
    assert call.before["name"] == "Lunchtime"
    assert call.body["name"] == "Teatime" and call.body["talk_every"] == 5
    assert call.body["djs"][0]["personality"] == "Cheeky."
    assert "art_url" not in call.body and "next_hook" not in call.body["djs"][0]

    changed = client.portal.call(toolbox.send, call, admin)
    assert changed.ok, changed.problem
    after = client.get(f"/api/stations/{station['id']}").json()
    assert (after["name"], after["talk_every"]) == ("Teatime", 5)
    assert [(dj["name"], dj["personality"]) for dj in after["djs"]] == [("Guildbert", "Cheeky.")]


def test_a_change_to_something_gone_says_so(client: TestClient) -> None:
    toolbox = Toolbox(client.app)
    admin = session(client, *ADMIN)
    try:
        client.portal.call(
            toolbox.prepare, "change_lineup", {"lineup_id": 999, "body": {"name": "x"}}, admin
        )
    except ToolError as error:
        assert "doesn't exist" in str(error)
    else:
        raise AssertionError("expected a ToolError")


def test_what_mags_reads() -> None:
    from guildfm.mags.tools import Tool

    tool = Tool(
        name="add_user",
        area="users",
        kind="big",
        method="POST",
        path="/api/users",
        description="Add someone.",
        parameters={"type": "object", "properties": {}},
        path_params=(),
        query_params=(),
        body=None,
        merges=False,
        card="Add {display_name}",
        secret=("temporary_password",),
    )
    answer = {
        "user": {"display_name": "Sam", "avatar_url": "/media/sam.webp"},
        "temporary_password": "hunter2-hunter2",
        "zones": [f"Zone/{n}" for n in range(120)],
    }
    read = json.loads(for_ai(tool, Outcome(201, answer)))
    assert read["answer"]["temporary_password"] == SECRET
    assert "hunter2" not in json.dumps(read)
    assert read["answer"]["user"] == {"display_name": "Sam"}
    assert len(read["answer"]["zones"]) == 51 and read["answer"]["zones"][-1] == "(and 70 more)"

    assert json.loads(for_ai(tool, Outcome(409, problem="Taken."))) == {
        "ok": False,
        "status": 409,
        "problem": "Taken.",
    }


def test_an_item_given_by_id_keeps_what_it_leaves_out(client: TestClient) -> None:
    toolbox = Toolbox(client.app)
    admin = session(client, *ADMIN)
    hooks = {"pet_peeves": "Loud chewing.", "stand_in": "male"}
    body = {"name": "Lunchtime", "description": "Soul.", "djs": [{**DJ, **hooks}]}
    station = run(client, toolbox, "create_station", admin, body=body).data
    dj = station["djs"][0]["id"]

    changes = {"djs": [{"id": dj, "personality": "Grumpy."}, {"name": "Debbie"}]}
    call = client.portal.call(
        toolbox.prepare, "change_station", {"station_id": station["id"], "body": changes}, admin
    )
    guildbert, debbie = call.body["djs"]
    assert (guildbert["name"], guildbert["personality"]) == ("Guildbert", "Grumpy.")
    assert (guildbert["pet_peeves"], guildbert["stand_in"], guildbert["look"]) == (
        "Loud chewing.",
        "male",
        "Bow tie.",
    )
    assert debbie == {"name": "Debbie"}
