"""The Claude client used by the trading agent and the IPO outlook.

One structured call per review: our code computes every number (levels, indicators, replays, history
statistics) and Claude reads them like a trader and returns a validated Pydantic object. Callers check
`is_configured()` and fall back to rule-based text when Claude is unavailable.
"""
import logging
from dataclasses import dataclass
from typing import Optional, Type, TypeVar

from pydantic import BaseModel

from app.core.config import get_settings

log = logging.getLogger("stockpulse.ai.claude")
T = TypeVar("T", bound=BaseModel)

# USD per million tokens: (input, output, cache read, cache write 5m).
PRICES = {
    "claude-opus-5-5": (4.0, 20.0, 0.20, 5.0),
    "claude-sonnet-5-5": (2.0, 10.0, 0.10, 2.5),
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125),
}
FALLBACK_BETA = "server-side-fallback-2026-07-01"


class ClaudeUnavailable(Exception):
    """No key, the SDK is missing, the call failed, or Claude declined."""


@dataclass
class ClaudeResult:
    output: BaseModel
    model: str
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int

    @property
    def cost_usd(self) -> float:
        price_in, price_out, price_read, price_write = PRICES.get(self.model, PRICES["claude-opus-5-5"])
        return round((self.input_tokens * price_in + self.output_tokens * price_out +
                      self.cache_read_tokens * price_read + self.cache_write_tokens * price_write) / 1e6, 5)


def is_configured() -> bool:
    settings = get_settings()
    if not (settings.anthropic_api_key and settings.agent_enabled):
        return False
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return False
    return True


_client = None


def _get_client():
    global _client
    if _client is None:
        import anthropic
        _client = anthropic.Anthropic(api_key=get_settings().anthropic_api_key, timeout=180.0, max_retries=2)
    return _client


def structured(system: str, prompt: str, schema: Type[T], *, effort: str = "high",
               max_tokens: int = 16000, model: Optional[str] = None) -> ClaudeResult:
    """Ask Claude for an answer matching `schema`. The system prompt is stable and cached."""
    if not is_configured():
        raise ClaudeUnavailable("ANTHROPIC_API_KEY is not set")
    import anthropic

    model = model or get_settings().agent_model
    kwargs = {}
    if model in ("claude-opus-5-5", "claude-sonnet-5-5"):
        # On a policy decline the API re-runs the request on a fallback model inside the same call.
        kwargs = {"betas": [FALLBACK_BETA], "fallbacks": "default"}
    try:
        response = _get_client().beta.messages.parse(
            model=model,
            max_tokens=max_tokens,
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": prompt}],
            thinking={"type": "adaptive"},
            output_config={"effort": effort},
            output_format=schema,
            **kwargs,
        )
    except anthropic.AuthenticationError as exc:
        raise ClaudeUnavailable("The Anthropic API key was rejected") from exc
    except anthropic.RateLimitError as exc:
        raise ClaudeUnavailable("Claude is rate limited; try again later") from exc
    except anthropic.APIStatusError as exc:
        raise ClaudeUnavailable(f"Claude API error {exc.status_code}") from exc
    except anthropic.APIConnectionError as exc:
        raise ClaudeUnavailable("Could not reach the Claude API") from exc
    if response.stop_reason == "refusal":
        raise ClaudeUnavailable("Claude declined this request")
    if response.stop_reason == "max_tokens" or response.parsed_output is None:
        raise ClaudeUnavailable("Claude's answer was incomplete")
    usage = response.usage
    return ClaudeResult(
        output=response.parsed_output,
        model=response.model or model,
        input_tokens=usage.input_tokens or 0,
        output_tokens=usage.output_tokens or 0,
        cache_read_tokens=getattr(usage, "cache_read_input_tokens", 0) or 0,
        cache_write_tokens=getattr(usage, "cache_creation_input_tokens", 0) or 0,
    )
