"""Official ElevenLabs TTS client with quota preflight and safe retries.

The API key must be supplied through ELEVENLABS_API_KEY. Never put it in source
code, command-line arguments, generated artifacts, or logs.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


API_BASE = "https://api.elevenlabs.io/v1"


class ElevenLabsError(RuntimeError):
    pass


class QuotaExceeded(ElevenLabsError):
    pass


def _request(
    path: str,
    api_key: str,
    *,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
    timeout: int = 120,
    retries: int = 3,
) -> bytes:
    if not api_key:
        raise ElevenLabsError("ELEVENLABS_API_KEY is not configured.")
    body = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"xi-api-key": api_key, "Accept": "audio/mpeg" if path.startswith("/text-to-speech/") else "application/json"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(API_BASE + path, data=body, headers=headers, method=method)

    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")[:1000]
            if error.code == 429 or 500 <= error.code < 600:
                if attempt < retries:
                    time.sleep(min(2 ** attempt, 8))
                    continue
            if error.code in (400, 402):
                try:
                    parsed = json.loads(detail)
                    status = parsed.get("detail", {}).get("status", "")
                except (ValueError, AttributeError):
                    status = ""
                if status in {"quota_exceeded", "max_character_limit_exceeded"}:
                    raise QuotaExceeded("ElevenLabs account quota is exhausted for this request.") from error
            if error.code == 401:
                raise ElevenLabsError("ElevenLabs rejected the API key (HTTP 401). Check the GitHub secret.") from error
            raise ElevenLabsError(f"ElevenLabs API request failed (HTTP {error.code}): {detail}") from error
        except (urllib.error.URLError, TimeoutError) as error:
            if attempt < retries:
                time.sleep(min(2 ** attempt, 8))
                continue
            raise ElevenLabsError(f"ElevenLabs network request failed: {type(error).__name__}") from error
    raise ElevenLabsError("ElevenLabs request failed after retries.")


def get_subscription(api_key: str | None = None) -> dict[str, Any]:
    """Return live account usage from GET /v1/user/subscription."""
    key = (api_key or os.getenv("ELEVENLABS_API_KEY", "")).strip()
    try:
        return json.loads(_request("/user/subscription", key).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ElevenLabsError("ElevenLabs returned invalid subscription JSON.") from error


def remaining_characters(subscription: dict[str, Any]) -> int | None:
    """Return known remaining characters, or None if the API omitted usage fields."""
    used = subscription.get("character_count")
    limit = subscription.get("character_limit")
    if not isinstance(used, int) or not isinstance(limit, int):
        return None
    return max(limit - used, 0)


def generate_speech(
    text: str,
    voice_id: str,
    destination: str | Path,
    *,
    model_id: str = "eleven_multilingual_v2",
    output_format: str = "mp3_44100_128",
    api_key: str | None = None,
) -> dict[str, Any]:
    """Check live quota, generate speech, save MP3, then return refreshed usage."""
    content = text.strip()
    if not content:
        raise ElevenLabsError("Narration text is empty.")
    if not voice_id.strip():
        raise ElevenLabsError("ELEVENLABS_VOICE_ID is not configured.")
    key = (api_key or os.getenv("ELEVENLABS_API_KEY", "")).strip()
    before = get_subscription(key)
    remaining = remaining_characters(before)
    can_extend = before.get("max_credit_limit_extension") == "unlimited" or (
        isinstance(before.get("max_credit_limit_extension"), int)
        and before.get("max_credit_limit_extension", 0) > 0
    )
    if remaining is not None and len(content) > remaining and not can_extend:
        raise QuotaExceeded(
            f"Not enough ElevenLabs characters: need {len(content)}, have {remaining}."
        )

    audio = _request(
        f"/text-to-speech/{voice_id}?output_format={output_format}",
        key,
        method="POST",
        payload={"text": content, "model_id": model_id},
        timeout=300,
    )
    if len(audio) < 1024:
        raise ElevenLabsError("ElevenLabs returned an empty or unexpectedly small audio file.")

    target = Path(destination)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + ".part")
    try:
        temporary.write_bytes(audio)
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)

    after = get_subscription(key)
    return {
        "audio_path": str(target),
        "characters_sent": len(content),
        "characters_used_before": before.get("character_count"),
        "characters_used_after": after.get("character_count"),
        "character_limit": after.get("character_limit"),
        "remaining_before": remaining,
        "remaining_after": remaining_characters(after),
        "tier": after.get("tier"),
        "status": after.get("status"),
    }
