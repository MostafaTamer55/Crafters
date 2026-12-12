"""Strict ElevenLabs Scribe v2 Speech-to-Text client (zero fallbacks)."""

from __future__ import annotations

import io
from typing import Any

import httpx

from src.config import Settings


class STTError(RuntimeError):
    """Raised on any STT configuration, audio validation, HTTP, or empty-transcript error."""


class STTClient:
    """Single-provider ElevenLabs Scribe v2 client — fails loudly with zero fallbacks."""

    def __init__(
        self,
        settings: Settings,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.settings = settings
        self._transport = transport

    async def transcribe(self, audio_bytes: bytes, filename: str = "voice.ogg") -> str:
        api_key = self.settings.elevenlabs_api_key.strip()
        if not api_key:
            raise STTError("ELEVENLABS_API_KEY is not configured in .env")
        if not audio_bytes:
            raise STTError("Audio payload is empty")

        client_kwargs: dict[str, Any] = {"timeout": httpx.Timeout(25.0)}
        if self._transport is not None:
            client_kwargs["transport"] = self._transport

        try:
            async with httpx.AsyncClient(**client_kwargs) as client:
                resp = await client.post(
                    "https://api.elevenlabs.io/v1/speech-to-text",
                    headers={"xi-api-key": api_key},
                    data={
                        "model_id": self.settings.elevenlabs_scribe_model,
                        "language_code": "ara",
                        "tag_audio_events": "false",
                    },
                    files={"file": (filename, io.BytesIO(audio_bytes), "application/octet-stream")},
                )
        except httpx.HTTPError as exc:
            raise STTError(f"ElevenLabs STT transport error: {exc}") from exc

        if resp.status_code >= 400:
            detail = resp.text.replace(api_key, "[REDACTED]")[:250]
            raise STTError(f"ElevenLabs STT API error (HTTP {resp.status_code}): {detail}")

        try:
            payload = resp.json()
        except ValueError as exc:
            raise STTError("ElevenLabs STT returned non-JSON response") from exc

        text = str(payload.get("text") or "").strip()
        if not text:
            raise STTError("ElevenLabs STT returned an empty transcript")
        return text
