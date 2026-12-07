"""The single Gemini client. The API key travels in a header, never in the URL."""
import json
import logging
from typing import Any, Optional

import requests

from app.core.config import get_settings

log = logging.getLogger("stockpulse.ai")
API_ROOT = "https://generativelanguage.googleapis.com/v1beta/models"


class GeminiUnavailable(Exception):
    """Raised when no key is configured or the call fails; callers fall back to deterministic text."""


def is_configured() -> bool:
    return bool(get_settings().gemini_api_key)


def generate_text(prompt: str, temperature: float = 0.2, timeout: Optional[float] = None) -> str:
    settings = get_settings()
    if not settings.gemini_api_key:
        raise GeminiUnavailable("GEMINI_API_KEY is not configured")
    url = f"{API_ROOT}/{settings.gemini_model}:generateContent"
    headers = {"Content-Type": "application/json", "x-goog-api-key": settings.gemini_api_key}
    body = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": temperature}}
    try:
        response = requests.post(url, headers=headers, json=body, timeout=timeout or 20)
        response.raise_for_status()
        return response.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
    except requests.RequestException as exc:
        # Never log the request (it carries the key header); status and type are enough.
        status = getattr(getattr(exc, "response", None), "status_code", None)
        log.warning("Gemini request failed (%s, status=%s)", type(exc).__name__, status)
        raise GeminiUnavailable("AI service request failed") from exc
    except (KeyError, IndexError, ValueError) as exc:
        log.warning("Gemini returned an unexpected payload: %s", type(exc).__name__)
        raise GeminiUnavailable("AI service returned an unexpected response") from exc


def generate_json(prompt: str, temperature: float = 0.2, timeout: Optional[float] = None) -> Any:
    """Ask for JSON and parse it, tolerating ```json fences."""
    text = generate_text(prompt, temperature, timeout)
    text = text.replace("```json", "").replace("```", "").strip()
    try:
        return json.loads(text)
    except ValueError as exc:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            try:
                return json.loads(text[start:end + 1])
            except ValueError:
                pass
        raise GeminiUnavailable("AI response was not valid JSON") from exc
