"""The marks on GuildFM's routes that say which ones Mags may use, and how (mags/marks.py)."""

import re
from typing import Any

import pytest

from guildfm.config import Settings
from guildfm.mags.marks import AREAS, marked
from guildfm.main import create_app
from tests.fakes import FakeSpeakers

# Routes Mags must never reach: signing in and out, passwords people choose, uploads, Spotify's
# connection, and the previews that only make sense with a browser to play them.
NEVER = [
    ("POST", "/api/auth/register"),
    ("POST", "/api/auth/login"),
    ("POST", "/api/auth/logout"),
    ("POST", "/api/me/password"),
    ("PUT", "/api/me/avatar"),
    ("POST", "/api/spotify/connect"),
    ("DELETE", "/api/spotify/account"),
    ("PUT", "/api/settings/office-location"),
    ("POST", "/api/jingles"),
    ("POST", "/api/announcements/preview"),
    ("POST", "/api/stations/preview"),
    ("POST", "/api/stations/together"),
    ("POST", "/api/stations/preview-hour"),
    ("POST", "/api/chat"),
]


@pytest.fixture
def openapi(settings: Settings) -> dict[str, Any]:
    return create_app(settings, FakeSpeakers()).openapi()


@pytest.fixture
def routes(openapi: dict[str, Any]) -> list[tuple[str, str, dict[str, Any], dict[str, Any]]]:
    return marked(openapi)


def _fields(openapi: dict[str, Any], schema: dict[str, Any]) -> set[str]:
    """The property names of a schema, following references and either-ors."""
    if "$ref" in schema:
        name = schema["$ref"].rsplit("/", 1)[-1]
        return _fields(openapi, openapi["components"]["schemas"][name])
    names = set(schema.get("properties", {}))
    for part in schema.get("anyOf", []) + schema.get("allOf", []):
        names |= _fields(openapi, part)
    return names


def _names(openapi: dict[str, Any], operation: dict[str, Any]) -> set[str]:
    """What a card or receipt can name: the call's path parameters and its body's fields."""
    names = {p["name"] for p in operation.get("parameters", []) if p["in"] == "path"}
    body = operation.get("requestBody", {}).get("content", {}).get("application/json")
    if body:
        names |= _fields(openapi, body["schema"])
    return names


def test_there_are_marked_routes_in_every_area(routes) -> None:
    assert {mark["area"] for *_, mark in routes} == set(AREAS)


def test_each_tool_has_a_name_of_its_own(routes) -> None:
    names = [mark["tool"] for *_, mark in routes]
    assert len(names) == len(set(names))
    assert all(re.fullmatch(r"[a-z][a-z_]{1,40}", name) for name in names)


def test_each_marked_route_says_what_it_does(routes) -> None:
    missing = [
        f"{method} {path}"
        for method, path, operation, _ in routes
        if not operation.get("description")
    ]
    assert missing == []


def test_lookups_only_read(routes) -> None:
    for method, path, _, mark in routes:
        assert (mark["kind"] == "lookup") == (method == "GET"), f"{method} {path}"


def test_changes_say_what_they_did(openapi, routes) -> None:
    for method, path, operation, mark in routes:
        if mark["kind"] == "lookup":
            continue
        words = mark["card"] if mark["kind"] == "big" else mark["receipt"]
        assert words, f"{method} {path}"
        named = set(re.findall(r"{(\w+)}", words))
        assert named <= _names(openapi, operation), f"{method} {path}: {words}"


def test_secrets_are_in_the_answer(openapi, routes) -> None:
    for method, path, operation, mark in routes:
        for field in mark.get("secret", []):
            answer = next(r for code, r in operation["responses"].items() if code.startswith("2"))
            schema = answer["content"]["application/json"]["schema"]
            assert field in _fields(openapi, schema), f"{method} {path}: {field}"


def test_temporary_passwords_stay_secret(routes) -> None:
    gives_one = {
        path
        for _, path, *_ in routes
        if path in ("/api/users", "/api/users/{user_id}/reset-password")
    }
    assert gives_one
    for method, path, _, mark in routes:
        if path in gives_one and method == "POST":
            assert mark["secret"] == ["temporary_password"]


def test_some_routes_are_never_offered(openapi) -> None:
    for method, path in NEVER:
        operation = openapi["paths"][path][method.lower()]
        assert "x-mags" not in operation, f"{method} {path}"


def test_changes_taken_whole_have_a_lookup_to_start_from(openapi, routes) -> None:
    whole = [(method, path) for method, path, _, mark in routes if mark.get("whole")]
    assert whole
    for method, path in whole:
        assert method == "PUT", path
        assert openapi["paths"][path]["get"]["x-mags"]["kind"] == "lookup", path
