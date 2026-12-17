"""A conversation with tools (ai.py): call a tool, read the answer, carry on, within limits."""

import json
from collections.abc import Iterator

import pytest

from guildfm.ai import AIClient, ToolCall, Usage
from tests.conftest import fake
from tests.fakes import FakeOpenAI

TOOLS = [{"type": "function", "name": "list_users", "description": "Everyone.", "parameters": {}}]
ASK = [{"role": "user", "content": "Who's on GuildFM?"}]


@pytest.fixture
def openai() -> FakeOpenAI:
    return FakeOpenAI()


@pytest.fixture
async def ai(openai: FakeOpenAI) -> Iterator[AIClient]:
    client = AIClient("test", "gpt-6-astra", "low", http=fake(openai))
    yield client
    await client.close()


def tool_items(body: dict, kind: str) -> list[dict]:
    return [item for item in body["input"] if item.get("type") == kind]


async def test_calls_tools_until_it_answers(ai: AIClient, openai: FakeOpenAI) -> None:
    openai.steps = [[("list_users", {})], [("list_users", {"page": 2})], "Sam and Priya."]
    calls: list[ToolCall] = []

    async def run(call: ToolCall) -> str:
        calls.append(call)
        return json.dumps({"ok": True, "answer": ["Sam"] if len(calls) == 1 else ["Priya"]})

    usage = Usage()
    exchange = await ai.converse("You're Mags.", ASK, lambda: TOOLS, run, usage=usage)

    assert exchange.text == "Sam and Priya."
    assert (exchange.steps, exchange.stopped) == (3, None)
    assert [(call.name, call.arguments) for call in calls] == [
        ("list_users", {}),
        ("list_users", {"page": 2}),
    ]
    # Each ask carries the conversation so far, with every call and its answer.
    last = openai.asked[-1]
    assert last["instructions"] == "You're Mags." and last["input"][0] == ASK[0]
    assert [i["call_id"] for i in tool_items(last, "function_call")] == ["call_1", "call_2"]
    answers = tool_items(last, "function_call_output")
    assert [json.loads(a["output"])["answer"] for a in answers] == [["Sam"], ["Priya"]]
    assert usage.input == 2700
    # What it added: reasoning, calls, their answers and the message, for the chat to keep.
    kinds = [item["type"] for item in exchange.items]
    assert kinds.count("function_call_output") == 2 and kinds[-1] == "message"


async def test_tools_can_grow_part_way(ai: AIClient, openai: FakeOpenAI) -> None:
    openai.steps = [[("load_area", {"area": "users"})], "Done."]
    load = {"type": "function", "name": "load_area", "description": "More.", "parameters": {}}
    offered = [[load]]

    async def run(call: ToolCall) -> str:
        offered.append([load, *TOOLS])
        return "Loaded."

    await ai.converse("You're Mags.", ASK, lambda: offered[-1], run)
    assert [len(body["tools"]) for body in openai.asked] == [1, 2]


async def test_arguments_that_arent_an_object(ai: AIClient, openai: FakeOpenAI) -> None:
    openai.steps = [[("list_users", "{not json")], [("list_users", "[1, 2]")], "Sorry."]
    seen: list[dict | None] = []

    async def run(call: ToolCall) -> str:
        seen.append(call.arguments)
        return "Those arguments weren't an object."

    await ai.converse("You're Mags.", ASK, lambda: TOOLS, run)
    assert seen == [None, None]


async def test_stops_after_its_steps_and_says_how_far_it_got(
    ai: AIClient, openai: FakeOpenAI
) -> None:
    openai.steps = [[("list_users", {})]]  # it would carry on for ever

    async def run(call: ToolCall) -> str:
        return "More."

    exchange = await ai.converse("You're Mags.", ASK, lambda: TOOLS, run, steps=3)
    assert exchange.stopped == "steps"
    assert exchange.text == "That's as far as I got."
    assert len(openai.asked) == 4
    assert openai.asked[-1]["tool_choice"] == "none"


async def test_starts_nothing_new_after_its_time(
    ai: AIClient, openai: FakeOpenAI, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = [100.0]
    monkeypatch.setattr("guildfm.ai.time.monotonic", lambda: now[0])
    openai.steps = [[("list_users", {})]]

    async def run(call: ToolCall) -> str:
        now[0] += 50  # a slow call
        return "Slowly."

    exchange = await ai.converse("You're Mags.", ASK, lambda: TOOLS, run, seconds=90)
    assert (exchange.stopped, exchange.text, exchange.steps) == ("time", "", 2)
    assert len(openai.asked) == 2
