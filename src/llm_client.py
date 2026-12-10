"""Small OpenAI-compatible JSON client shared by verdict and self-check calls.

Configuration comes from ``LLM_MODEL``, ``LLM_BASE_URL``, ``LLM_API_KEY`` and
``LLM_TIMEOUT_SECONDS``. ``transport`` can be replaced in tests; it receives a
prepared request and timeout and returns response bytes. API, timeout, and model
JSON errors are surfaced as distinct exceptions and are never logged here.
"""

import json
import os
import socket
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class LLMAPIError(RuntimeError):
    """The provider rejected the request or returned an invalid API response."""


class LLMTimeoutError(TimeoutError):
    """The provider did not respond before the configured timeout."""


class LLMClient:
    def __init__(self, *, model=None, base_url=None, api_key=None, timeout=None, transport=None):
        self.model = model or os.getenv("LLM_MODEL", "gpt-4o-mini")
        self.base_url = (base_url or os.getenv("LLM_BASE_URL", "https://api.openai.com/v1")).rstrip("/")
        self.api_key = api_key if api_key is not None else os.getenv("LLM_API_KEY")
        try:
            self.timeout = float(timeout if timeout is not None else os.getenv("LLM_TIMEOUT_SECONDS", "60"))
        except ValueError as exc:
            raise ValueError("LLM_TIMEOUT_SECONDS must be a positive number") from exc
        if self.timeout <= 0:
            raise ValueError("LLM_TIMEOUT_SECONDS must be a positive number")
        if not self.model or not self.base_url:
            raise ValueError("LLM_MODEL and LLM_BASE_URL must not be empty")
        self._transport = transport or self._send

    @staticmethod
    def _send(request, timeout):
        with urlopen(request, timeout=timeout) as response:
            return response.read()

    def complete_json(self, *, system_prompt, user_prompt):
        """Send one chat request and decode its assistant content as JSON."""
        if not self.api_key:
            raise LLMAPIError("LLM_API_KEY is not configured")
        payload = json.dumps({
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "response_format": {"type": "json_object"},
        }, ensure_ascii=False, allow_nan=False).encode("utf-8")
        request = Request(
            f"{self.base_url}/chat/completions", data=payload, method="POST",
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
        )
        try:
            raw = self._transport(request, self.timeout)
        except HTTPError as exc:
            # Never include the request, headers, or response body in errors.
            raise LLMAPIError(f"LLM API returned HTTP {exc.code}") from None
        except (socket.timeout, TimeoutError) as exc:
            raise LLMTimeoutError("LLM API request timed out") from exc
        except URLError as exc:
            if isinstance(exc.reason, (socket.timeout, TimeoutError)):
                raise LLMTimeoutError("LLM API request timed out") from exc
            raise LLMAPIError(f"LLM API connection failed ({type(exc.reason).__name__})") from None
        except OSError as exc:
            if isinstance(exc, socket.timeout):
                raise LLMTimeoutError("LLM API request timed out") from exc
            raise LLMAPIError(f"LLM API connection failed ({type(exc).__name__})") from None
        try:
            envelope = json.loads(raw.decode("utf-8"))
            content = envelope["choices"][0]["message"]["content"]
        except (UnicodeDecodeError, json.JSONDecodeError, KeyError, IndexError, TypeError) as exc:
            raise LLMAPIError("LLM API returned an invalid chat response") from exc
        if not isinstance(content, str):
            raise LLMAPIError("LLM API returned non-text message content")
        return json.loads(content)


def create_client():
    """Factory used by the CLI and shared with self-check integrations."""
    return LLMClient()
