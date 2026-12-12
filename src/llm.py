"""Strict OpenAI-compatible Chat Completions client with native tool calling (zero fallbacks)."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

import httpx

from src.config import Settings

_THINK_RE = re.compile(r"<think>.*?</think>\s*", re.DOTALL | re.IGNORECASE)


class LLMError(RuntimeError):
    """Raised on any LLM configuration, network, HTTP, or malformed response failure."""


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class ChatResponse:
    content: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    model: str = ""


def _strip_think(text: str) -> str:
    return _THINK_RE.sub("", text or "").strip()


class LLMClient:
    """Single-provider OpenAI-compatible chat client — fails loudly with zero fallbacks."""

    def __init__(
        self,
        settings: Settings,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.settings = settings
        self._transport = transport

    def _endpoint_and_creds(self) -> tuple[str, str, str]:
        base_url, api_key, model = self.settings.resolved_llm
        if not base_url or not api_key or not model:
            raise LLMError(
                "LLM is not configured. Set LLM_BASE_URL, LLM_API_KEY, and LLM_MODEL "
                f"(or credentials for LLM_PRIMARY_PROVIDER={self.settings.llm_primary_provider!r}) in .env."
            )
        return f"{base_url}/chat/completions", api_key, model

    async def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        *,
        tool_choice: str | dict[str, Any] = "auto",
        temperature: float = 0.2,
    ) -> ChatResponse:
        endpoint, api_key, model = self._endpoint_and_creds()
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = tool_choice

        client_kwargs: dict[str, Any] = {"timeout": httpx.Timeout(self.settings.llm_timeout_sec)}
        if self._transport is not None:
            client_kwargs["transport"] = self._transport

        try:
            async with httpx.AsyncClient(**client_kwargs) as client:
                resp = await client.post(
                    endpoint,
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
        except httpx.HTTPError as exc:
            raise LLMError(f"LLM transport error: {exc}") from exc

        if resp.status_code >= 400:
            detail = resp.text.replace(api_key, "[REDACTED]")[:300]
            raise LLMError(f"LLM API error (HTTP {resp.status_code}): {detail}")

        try:
            data = resp.json()
        except ValueError as exc:
            raise LLMError(f"LLM returned non-JSON response: {resp.text[:200]}") from exc

        choices = data.get("choices")
        if not isinstance(choices, list) or not choices:
            raise LLMError(f"LLM response missing choices: {str(data)[:200]}")

        msg = choices[0].get("message")
        if not isinstance(msg, dict):
            raise LLMError("LLM response missing message object")

        raw_content = msg.get("content")
        if isinstance(raw_content, list):
            content = _strip_think(
                "".join(str(p.get("text", "")) if isinstance(p, dict) else str(p) for p in raw_content)
            )
        else:
            content = _strip_think(str(raw_content or ""))

        parsed_calls: list[ToolCall] = []
        for idx, tc in enumerate(msg.get("tool_calls") or []):
            if not isinstance(tc, dict):
                continue
            fn = tc.get("function") or {}
            name = str(fn.get("name") or "").strip()
            if not name:
                raise LLMError("LLM returned a tool call without a function name")
            raw_args = fn.get("arguments", "{}")
            if isinstance(raw_args, dict):
                args = raw_args
            else:
                try:
                    loaded = json.loads(str(raw_args or "{}"))
                except json.JSONDecodeError as exc:
                    raise LLMError(f"LLM returned invalid JSON args for tool {name}: {exc}") from exc
                if not isinstance(loaded, dict):
                    raise LLMError(f"LLM tool args for {name} must be a JSON object")
                args = loaded
            parsed_calls.append(
                ToolCall(
                    id=str(tc.get("id") or f"call_{idx}"),
                    name=name,
                    arguments=args,
                )
            )

        if not content and not parsed_calls:
            raise LLMError("LLM returned an empty message with no tool calls")

        return ChatResponse(
            content=content,
            tool_calls=parsed_calls,
            model=str(data.get("model") or model),
        )
