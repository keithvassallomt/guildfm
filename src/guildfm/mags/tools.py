"""Mags' tools: GuildFM's own routes, as marked (marks.py), called inside GuildFM as the person
asking.

Each marked route is a tool, made from the app's OpenAPI: its description, its path and query
parameters, and its body as `body`. A call goes through the whole app, middleware and all, with
the session cookie the person's own message came with, so the route's own permission check
decides, just as for a tap. Routes nobody marked aren't tools.

A change marked `whole` (a station, a line-up, an announcement) is sent the way the app's own
forms send it, whole. Mags only gives what changes: the tool reads the thing as it is, from the
lookup at the same path, keeps the fields the change takes, and lays Mags' over them. A list
Mags gives replaces the whole list, but an item in it given by its id, such as a station's DJ,
keeps what Mags leaves out of it."""

import json
import logging
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote

import httpx2
from fastapi import FastAPI

from guildfm.mags.marks import Kind, marked

log = logging.getLogger(__name__)

SESSION_COOKIE = "guildfm_session"
# What a tool's answer is cut to, for the AI: lists to this many, and the whole to about this
# many characters.
MOST_ITEMS = 50
MOST_CHARS = 20_000
# Links to pictures, of no use to the AI.
PICTURES = frozenset({"art_url", "avatar_url", "covers"})
SECRET = "(shown to the person, not to you)"
ONLY_CHANGES = (
    "Give only what changes; the rest stays as it is. A list you give replaces the whole list, "
    "but an item in it given by its id keeps what you leave out of it."
)


class ToolError(Exception):
    """A call that can't be made as asked, in words for the AI."""


@dataclass(frozen=True)
class Tool:
    name: str
    area: str
    kind: Kind
    method: str
    path: str  # as the app has it, such as /api/users/{user_id}
    description: str
    parameters: dict[str, Any]  # JSON schema for the call's arguments
    path_params: tuple[str, ...]
    query_params: tuple[str, ...]
    body: dict[str, Any] | None  # the body's schema, for a route that takes one
    merges: bool  # takes only what changes, laid over what's there
    card: str | None = None  # for a big change
    receipt: str | None = None  # for a small one
    secret: tuple[str, ...] = ()

    def definition(self) -> dict[str, Any]:
        """The tool as the OpenAI Responses API takes it."""
        return {
            "type": "function",
            "name": self.name,
            "description": self.description,
            "parameters": self.parameters,
            "strict": False,
        }


@dataclass(frozen=True)
class Call:
    """A call ready to send: for a big change, what its card shows and Do it sends."""

    tool: Tool
    arguments: dict[str, Any]  # as Mags gave them
    path: str  # with the parameters filled in
    query: dict[str, Any] = field(default_factory=dict)
    body: Any = None
    before: Any = None  # for a change laid over what's there, how it was

    def stored(self) -> dict[str, Any]:
        """The call as JSON, to keep with its card until Do it."""
        return {
            "tool": self.tool.name,
            "arguments": self.arguments,
            "path": self.path,
            "query": self.query,
            "body": self.body,
            "before": self.before,
        }


@dataclass(frozen=True)
class Outcome:
    status: int
    data: Any = None  # the answer, when there was one
    problem: str | None = None  # why not, in the route's own words

    @property
    def ok(self) -> bool:
        return self.status < 400


class Toolbox:
    """Every marked route of `app` as a tool."""

    def __init__(self, app: FastAPI) -> None:
        self.app = app
        openapi = app.openapi()
        self.tools = {tool.name: tool for tool in _tools(openapi)}

    def in_area(self, area: str) -> list[Tool]:
        return [tool for tool in self.tools.values() if tool.area == area]

    def restore(self, stored: dict[str, Any]) -> Call:
        """A call kept with a card. Raises ToolError if its tool has gone since."""
        tool = self.tools.get(stored["tool"])
        if tool is None:
            raise ToolError("GuildFM can't do that any more.")
        return Call(
            tool,
            stored["arguments"],
            stored["path"],
            stored["query"],
            stored["body"],
            stored["before"],
        )

    async def prepare(self, name: str, arguments: dict[str, Any], session: str) -> Call:
        """The call Mags asked for, ready to send. Raises ToolError for one that can't be."""
        tool = self.tools.get(name)
        if tool is None:
            raise ToolError(f"There's no tool called {name}.")
        if not isinstance(arguments, dict):
            raise ToolError("The arguments have to be an object.")
        missing = [param for param in tool.path_params if arguments.get(param) in (None, "")]
        if missing:
            raise ToolError(f"{name} needs {', '.join(missing)}.")
        path = tool.path
        for param in tool.path_params:
            path = path.replace(f"{{{param}}}", quote(str(arguments[param]), safe=""))
        query = {
            param: arguments[param]
            for param in tool.query_params
            if arguments.get(param) is not None
        }
        body = arguments.get("body") if tool.body is not None else None
        before = None
        if tool.merges:
            if body is not None and not isinstance(body, dict):
                raise ToolError("body has to be an object of what changes.")
            now = await self.send_raw("GET", path, session)
            if not now.ok:
                raise ToolError(now.problem or "It couldn't be read first.")
            before = _project(tool.body, now.data)
            body = _overlay(before, body or {})
        return Call(tool, arguments, path, query, body, before)

    async def send(self, call: Call, session: str) -> Outcome:
        return await self.send_raw(
            call.tool.method, call.path, session, query=call.query, body=call.body
        )

    async def run(self, name: str, arguments: dict[str, Any], session: str) -> Outcome:
        """Prepare and send a call in one go, for a lookup or a small change."""
        try:
            call = await self.prepare(name, arguments, session)
        except ToolError as error:
            return Outcome(400, problem=str(error))
        return await self.send(call, session)

    async def send_raw(
        self,
        method: str,
        path: str,
        session: str,
        query: dict[str, Any] | None = None,
        body: Any = None,
    ) -> Outcome:
        """A request through the whole app, as the person whose session it is."""
        transport = httpx2.ASGITransport(app=self.app)
        async with httpx2.AsyncClient(
            transport=transport,
            base_url="http://guildfm.internal",
            cookies={SESSION_COOKIE: session},
        ) as client:
            try:
                response = await client.request(
                    method, path, params=query or None, json=body if body is not None else None
                )
            except Exception:
                log.exception("Mags' call %s %s failed", method, path)
                return Outcome(500, problem="That went wrong inside GuildFM.")
        return _outcome(response)


def for_ai(tool: Tool, outcome: Outcome) -> str:
    """What Mags reads of an outcome: no picture links, secrets kept back, long lists cut."""
    if not outcome.ok:
        return json.dumps({"ok": False, "status": outcome.status, "problem": outcome.problem})
    if outcome.data is None:
        return json.dumps({"ok": True})
    for most in (MOST_ITEMS, 20, 10, 5):
        text = json.dumps(
            {"ok": True, "answer": _shaped(outcome.data, set(tool.secret), most)},
            ensure_ascii=False,
            separators=(",", ":"),
        )
        if len(text) <= MOST_CHARS:
            return text
    return text[:MOST_CHARS] + " ... (cut short: ask for less)"


def _shaped(value: Any, secret: set[str], most: int) -> Any:
    if isinstance(value, dict):
        return {
            key: SECRET if key in secret else _shaped(item, secret, most)
            for key, item in value.items()
            if key not in PICTURES
        }
    if isinstance(value, list):
        kept = [_shaped(item, secret, most) for item in value[:most]]
        if len(value) > most:
            kept.append(f"(and {len(value) - most} more)")
        return kept
    return value


def _outcome(response: httpx2.Response) -> Outcome:
    try:
        data = response.json() if response.content else None
    except ValueError:
        data = None
    if response.status_code < 400:
        return Outcome(response.status_code, data)
    detail = data.get("detail") if isinstance(data, dict) else None
    if isinstance(detail, list):  # the body or the parameters didn't pass the route's checks
        problem = "; ".join(_validation(error) for error in detail)
    elif isinstance(detail, str):
        problem = detail
    else:
        problem = f"GuildFM said no ({response.status_code})."
    return Outcome(response.status_code, problem=problem)


def _validation(error: dict[str, Any]) -> str:
    where = ".".join(str(part) for part in error.get("loc", [])[1:])
    message = error.get("msg", "isn't right")
    return f"{where}: {message}" if where else message


def _tools(openapi: dict[str, Any]) -> list[Tool]:
    tools = []
    for method, path, operation, mark in marked(openapi):
        params = [p for p in operation.get("parameters", []) if p["in"] in ("path", "query")]
        properties: dict[str, Any] = {}
        required: list[str] = []
        for param in params:
            schema = _resolved(openapi, param.get("schema", {}))
            if param.get("description"):
                schema["description"] = param["description"]
            properties[param["name"]] = schema
            if param.get("required"):
                required.append(param["name"])
        description = operation.get("description", "")
        merges = bool(mark.get("whole"))
        body = None
        content = operation.get("requestBody", {}).get("content", {}).get("application/json")
        if content:
            body = _resolved(openapi, content["schema"])
            shown = dict(body)
            if merges:
                shown.pop("required", None)
                shown["description"] = ONLY_CHANGES
                description = f"{description} {ONLY_CHANGES}"
            properties["body"] = shown
            if operation["requestBody"].get("required") and not merges:
                required.append("body")
        parameters: dict[str, Any] = {"type": "object", "properties": properties}
        if required:
            parameters["required"] = required
        tools.append(
            Tool(
                name=mark["tool"],
                area=mark["area"],
                kind=mark["kind"],
                method=method,
                path=path,
                description=description,
                parameters=parameters,
                path_params=tuple(p["name"] for p in params if p["in"] == "path"),
                query_params=tuple(p["name"] for p in params if p["in"] == "query"),
                body=body,
                merges=merges,
                card=mark.get("card"),
                receipt=mark.get("receipt"),
                secret=tuple(mark.get("secret", ())),
            )
        )
    return tools


def _resolved(openapi: dict[str, Any], schema: Any) -> Any:
    """A schema with its references filled in, without titles or fields kept for older forms."""
    if isinstance(schema, list):
        return [_resolved(openapi, item) for item in schema]
    if not isinstance(schema, dict):
        return schema
    if "$ref" in schema:
        name = schema["$ref"].rsplit("/", 1)[-1]
        found = _resolved(openapi, openapi["components"]["schemas"][name])
        extra = {k: v for k, v in schema.items() if k != "$ref"}
        return {**found, **_resolved(openapi, extra)}
    resolved = {}
    for key, value in schema.items():
        if key == "title":
            continue
        if key == "properties":
            value = {
                name: _resolved(openapi, prop)
                for name, prop in value.items()
                if not (isinstance(prop, dict) and prop.get("deprecated"))
            }
        else:
            value = _resolved(openapi, value)
        resolved[key] = value
    if "required" in resolved and "properties" in resolved:
        resolved["required"] = [
            name for name in resolved["required"] if name in resolved["properties"]
        ]
    return resolved


def _overlay(before: dict[str, Any], changes: dict[str, Any]) -> dict[str, Any]:
    """`changes` laid over `before`: a list replaces the list, but its items with the id of one
    there keep what they leave out."""
    laid = dict(before)
    for name, value in changes.items():
        was = before.get(name)
        if isinstance(value, list) and isinstance(was, list):
            by_id = {item["id"]: item for item in was if isinstance(item, dict) and "id" in item}
            value = [
                {**by_id[item["id"]], **item}
                if isinstance(item, dict) and item.get("id") in by_id
                else item
                for item in value
            ]
        laid[name] = value
    return laid


def _project(schema: dict[str, Any] | None, value: Any) -> Any:
    """`value`, read from a lookup, cut down to what `schema` takes."""
    if schema is None:
        return value
    if isinstance(value, dict):
        properties = schema.get("properties")
        if properties is None:
            for option in schema.get("anyOf", []):
                if option.get("type") == "object" or "properties" in option:
                    return _project(option, value)
            return value
        return {
            name: _project(properties[name], item)
            for name, item in value.items()
            if name in properties
        }
    if isinstance(value, list):
        items = schema.get("items")
        if items is None:
            for option in schema.get("anyOf", []):
                if option.get("type") == "array":
                    items = option.get("items")
        return [_project(items, item) for item in value] if items else value
    return value
