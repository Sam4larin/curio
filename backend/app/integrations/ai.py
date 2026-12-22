"""Optional AI assistant client (Anthropic Messages API)."""

import os

import httpx
from dotenv import load_dotenv


load_dotenv()

ANTHROPIC_API_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_VERSION = "2023-06-01"
DEFAULT_MODEL = "claude-haiku-5-5"


class AIUnavailable(Exception):
    """Raised when no AI API key has been configured."""


class AIAPIError(Exception):
    """Raised when the AI service cannot return a usable answer."""


def ai_is_configured() -> bool:
    """True when an API key is present in the environment."""

    return bool(os.getenv("ANTHROPIC_API_KEY", "").strip())


class AIClient:
    """Small client used for short, grounded explanations."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        transport: httpx.BaseTransport | None = None,
    ):
        # An explicitly supplied empty key is respected, not replaced
        # by the environment value.
        self.api_key = (
            api_key
            if api_key is not None
            else os.getenv("ANTHROPIC_API_KEY", "")
        ).strip()

        self.model = (
            model
            or os.getenv("CURIO_AI_MODEL", "").strip()
            or DEFAULT_MODEL
        )

        self.client = httpx.Client(
            timeout=httpx.Timeout(connect=10.0, read=40.0, write=10.0, pool=10.0),
            headers={"Accept": "application/json"},
            transport=transport,
        )

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()

    def close(self):
        self.client.close()

    def complete(
        self,
        system: str,
        prompt: str,
        max_tokens: int = 350,
    ) -> str:
        """Return the model's text reply to a single prompt."""

        if not self.api_key:
            raise AIUnavailable("The AI assistant is not configured.")

        try:
            response = self.client.post(
                ANTHROPIC_API_URL,
                headers={
                    "x-api-key": self.api_key,
                    "anthropic-version": ANTHROPIC_VERSION,
                    "content-type": "application/json",
                },
                json={
                    "model": self.model,
                    "max_tokens": max_tokens,
                    "system": system,
                    "messages": [{"role": "user", "content": prompt}],
                },
            )

            response.raise_for_status()
            payload = response.json()

        except (httpx.HTTPError, ValueError) as exc:
            raise AIAPIError(
                "The AI assistant could not be reached."
            ) from exc

        blocks = payload.get("content") if isinstance(payload, dict) else None

        if not isinstance(blocks, list):
            raise AIAPIError("The AI assistant returned an unexpected reply.")

        text = "".join(
            block.get("text", "")
            for block in blocks
            if isinstance(block, dict) and block.get("type") == "text"
        ).strip()

        if not text:
            raise AIAPIError("The AI assistant returned an empty reply.")

        return text
