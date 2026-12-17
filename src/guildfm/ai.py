"""OpenAI's text models, through the Responses API: song picks and DJ lines as JSON that fits a
schema, plain text, optionally with a web search, for the music news, and a conversation with
tools, for Mags. Also its image model, for stations' covers, and its moderation model, for what
people say to the DJ."""

import base64
import json
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

import httpx2

from guildfm.health import Health

API = "https://api.openai.com/v1/responses"
IMAGES = "https://api.openai.com/v1/images/generations"
MODERATIONS = "https://api.openai.com/v1/moderations"
MODERATION_MODEL = "omni-moderation-latest"  # free
IMAGE_SECONDS = 180  # painting can take a couple of minutes


class AIError(Exception):
    """The AI didn't answer usefully. The message is fit to show people."""


@dataclass
class Usage:
    """Tokens used, added up over one or more answers."""

    input: int = 0
    cached: int = 0  # of the input, the part OpenAI had cached, at a lower price
    output: int = 0  # reasoning included

    def add(self, usage: dict[str, Any]) -> None:
        self.input += usage.get("input_tokens") or 0
        self.cached += (usage.get("input_tokens_details") or {}).get("cached_tokens") or 0
        self.output += usage.get("output_tokens") or 0


@dataclass(frozen=True)
class ToolCall:
    """A tool the AI asked to call, part way through a conversation."""

    id: str  # the call's id, which its answer goes back with
    name: str
    arguments: dict[str, Any] | None  # None when what it sent wasn't a JSON object


@dataclass
class Exchange:
    """What came of one message in a conversation with tools."""

    text: str  # the AI's answer; empty if it ran out of time before giving one
    items: list[dict[str, Any]] = field(default_factory=list)  # everything added, in order
    steps: int = 0  # asks of the AI, tool calls and all
    stopped: str | None = None  # "steps" or "time", when it was cut off


class AIClient:
    def __init__(
        self,
        api_key: str,
        model: str,
        effort: str = "",
        http: httpx2.AsyncClient | None = None,
        *,
        image_model: str = "gpt-image-2.5-flare",
        image_quality: str = "medium",
    ) -> None:
        self._key = api_key
        self._model = model
        self._effort = effort
        self._image_model = image_model
        self._image_quality = image_quality
        self._http = http or httpx2.AsyncClient(timeout=90)
        self.health = Health()

    async def close(self) -> None:
        await self._http.aclose()

    async def _ask(self, body: dict[str, Any], usage: Usage | None = None) -> str:
        output = await self._respond(body, usage)
        text = _text(output)
        if text is None:
            raise AIError("OpenAI didn't give an answer.")
        return text

    async def _respond(
        self, body: dict[str, Any], usage: Usage | None = None, **options: Any
    ) -> list[dict[str, Any]]:
        """The output items of one answer: reasoning, searches, tool calls and the message."""
        body = {"model": self._model, **body}
        if self._effort:
            body["reasoning"] = {"effort": self._effort}
        answer = (await self._post(API, body, **options)).json()
        if usage is not None:
            usage.add(answer.get("usage") or {})
        return answer.get("output", [])

    async def converse(
        self,
        instructions: str,
        conversation: list[dict[str, Any]],
        tools: Callable[[], list[dict[str, Any]]],
        run: Callable[[ToolCall], Awaitable[str]],
        *,
        steps: int = 8,
        seconds: float = 90,
        usage: Usage | None = None,
    ) -> Exchange:
        """The AI's answer to the last of `conversation` (input items, oldest first), calling
        tools on the way: `run` carries out each call and says how it went. `tools` gives the
        tools on offer, asked again at every step, so a call can offer more. It asks the AI at
        most `steps` times, and starts no new ask after `seconds`. Cut off by the steps, it asks
        once more with the tools out of reach, for an answer that says how far it got."""
        deadline = time.monotonic() + seconds
        items: list[dict[str, Any]] = []
        for step in range(1, steps + 1):
            left = deadline - time.monotonic()
            if left <= 0:
                return Exchange("", items, step - 1, stopped="time")
            output = await self._respond(
                {"instructions": instructions, "input": conversation + items, "tools": tools()},
                usage,
                timeout=min(left, 90),
            )
            items.extend(output)
            calls = [item for item in output if item.get("type") == "function_call"]
            if not calls:
                return Exchange(_text(output) or "", items, step)
            for call in calls:
                answer = await run(ToolCall(call["call_id"], call["name"], _arguments(call)))
                items.append(
                    {"type": "function_call_output", "call_id": call["call_id"], "output": answer}
                )
        left = deadline - time.monotonic()
        if left <= 0:
            return Exchange("", items, steps, stopped="time")
        output = await self._respond(
            {
                "instructions": instructions,
                "input": conversation + items,
                "tools": tools(),
                "tool_choice": "none",
            },
            usage,
            timeout=min(left, 90),
        )
        items.extend(output)
        return Exchange(_text(output) or "", items, steps + 1, stopped="steps")

    async def json(
        self,
        instructions: str,
        prompt: str,
        name: str,
        schema: dict[str, Any],
        usage: Usage | None = None,
    ) -> dict[str, Any]:
        """An answer that fits `schema`, a JSON schema for an object. The tokens it took are
        added to `usage`, if given."""
        answer_format = {"type": "json_schema", "name": name, "schema": schema, "strict": True}
        text = await self._ask(
            {"instructions": instructions, "input": prompt, "text": {"format": answer_format}},
            usage,
        )
        try:
            return json.loads(text)
        except ValueError as error:
            raise AIError("OpenAI's answer didn't make sense.") from error

    async def image(self, prompt: str) -> bytes:
        """A square image painted from `prompt`, as WebP."""
        body = {
            "model": self._image_model,
            "prompt": prompt,
            "size": "1024x1024",
            "quality": self._image_quality,
            "output_format": "webp",
            "output_compression": 80,
        }
        response = await self._post(IMAGES, body, timeout=IMAGE_SECONDS)
        try:
            return base64.b64decode(response.json()["data"][0]["b64_json"])
        except (KeyError, IndexError, TypeError, ValueError) as error:
            raise AIError("OpenAI didn't send an image.") from error

    async def _post(self, url: str, body: dict[str, Any], **options: Any) -> httpx2.Response:
        try:
            response = await self._send(url, body, **options)
        except AIError as error:
            self.health.failed(str(error))
            raise
        self.health.worked()
        return response

    async def _send(self, url: str, body: dict[str, Any], **options: Any) -> httpx2.Response:
        try:
            response = await self._http.post(
                url, json=body, headers={"Authorization": f"Bearer {self._key}"}, **options
            )
        except httpx2.HTTPError as error:
            raise AIError("Couldn't reach OpenAI. Check the internet connection.") from error
        if response.status_code == 401:
            raise AIError("OpenAI turned GuildFM's key down. Check OPENAI_API_KEY in .env.")
        if response.status_code == 429:
            raise AIError("OpenAI is busy, or the account is out of credit.")
        if response.status_code >= 400:
            raise AIError("OpenAI couldn't answer just now.")
        return response

    async def flagged(self, text: str) -> bool:
        """Whether OpenAI's moderation model flags `text`: hateful, harassing, sexual, violent,
        self-harm and the like. Raises AIError when it won't say."""
        response = await self._post(MODERATIONS, {"model": MODERATION_MODEL, "input": text})
        try:
            return any(result["flagged"] for result in response.json()["results"])
        except (KeyError, TypeError, ValueError) as error:
            raise AIError("OpenAI's moderation didn't answer.") from error

    async def text(self, instructions: str, prompt: str, web_search: bool = False) -> str:
        body: dict[str, Any] = {"instructions": instructions, "input": prompt}
        if web_search:
            body["tools"] = [{"type": "web_search", "search_context_size": "low"}]
        return await self._ask(body)


def _text(output: list[dict[str, Any]]) -> str | None:
    """The message among an answer's output items; the others are reasoning, searches and tool
    calls."""
    for item in output:
        if item.get("type") == "message":
            for part in item.get("content", []):
                if part.get("type") == "output_text":
                    return part["text"]
    return None


def _arguments(call: dict[str, Any]) -> dict[str, Any] | None:
    try:
        arguments = json.loads(call.get("arguments") or "{}")
    except ValueError:
        return None
    return arguments if isinstance(arguments, dict) else None


def object_schema(**properties: dict[str, Any]) -> dict[str, Any]:
    """A strict JSON schema for an object with every one of `properties` required."""
    return {
        "type": "object",
        "additionalProperties": False,
        "required": list(properties),
        "properties": properties,
    }
