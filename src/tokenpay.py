from __future__ import annotations

import json
import os
import re
import subprocess
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from typing import Any

from .agent_runtime import Agent, AgentResult, _extract_json

DEFAULT_BASE_URL = "https://tokendance.space/gateway/v1"
DEFAULT_APP_URL = "app://chronos-historical-agent"
ENV_API_KEY = "HACKFLOWS_TOKENDANCE_API_KEY"
ENV_MODEL = "HACKFLOWS_TOKENDANCE_MODEL"
ENV_BASE_URL = "HACKFLOWS_TOKENDANCE_BASE_URL"
ENV_APP_URL = "HACKFLOWS_TOKENDANCE_APP_URL"
ENV_TIMEOUT = "HACKFLOWS_TOKENDANCE_TIMEOUT"


class TokenDanceError(RuntimeError):
    """A provider error that is safe to record without credentials."""


class TokenDanceProvider:
    """Small OpenAI-compatible client for TokenDance's model gateway.

    This is a stateless chat fallback. It does not replace Pi's tool-using
    session, Dream workflow, OAuth, attribution registration, or payments.
    """

    backend = "tokendance"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str = DEFAULT_BASE_URL,
        app_url: str = DEFAULT_APP_URL,
        timeout: float = 30,
        opener: Callable[..., Any] | None = None,
    ) -> None:
        if not api_key or not model:
            raise ValueError("TokenDance API key and model are required")
        base = base_url.rstrip("/")
        if base.endswith("/chat/completions"):
            base = base[: -len("/chat/completions")].rstrip("/")
        if not base.startswith(("https://", "http://")):
            raise ValueError("TokenDance base URL must use http(s)")
        if not app_url:
            raise ValueError("TokenDance X-App-URL is required")
        self.api_key = api_key
        self.model = model
        self.base_url = base
        self.app_url = app_url
        self.timeout = timeout
        self._opener = opener or urllib.request.urlopen

    @classmethod
    def from_env(
        cls,
        environ: Mapping[str, str] | None = None,
        *,
        opener: Callable[..., Any] | None = None,
    ) -> TokenDanceProvider | None:
        """Return a provider only when both the API key and model are configured."""
        env = os.environ if environ is None else environ
        api_key = env.get(ENV_API_KEY, "").strip()
        model = env.get(ENV_MODEL, "").strip()
        if not api_key or not model:
            return None
        try:
            timeout = float(env.get(ENV_TIMEOUT, "30"))
            if timeout <= 0:
                return None
            return cls(
                api_key=api_key,
                model=model,
                base_url=env.get(ENV_BASE_URL, DEFAULT_BASE_URL).strip() or DEFAULT_BASE_URL,
                app_url=env.get(ENV_APP_URL, DEFAULT_APP_URL).strip() or DEFAULT_APP_URL,
                timeout=timeout,
                opener=opener,
            )
        except ValueError:
            return None

    def _payload(self, prompt: str) -> dict[str, Any]:
        instruction = (
            "You are the optional stateless HTTP fallback for one Chronos historical trading "
            "decision. You have no file, shell, MCP, or memory tools, so ignore instructions to "
            "read memory, capability, or workspace files. Use only the supplied historical JSON. "
            "Return exactly one JSON object with legal target_position (0.0, 0.5, or 1.0) and "
            "a brief reason. If the evidence is insufficient, choose conservatively."
        )
        return {
            "model": self.model,
            "messages": [
                {"role": "system", "content": instruction},
                {"role": "user", "content": prompt},
            ],
        }

    def decide(self, prompt: str) -> AgentResult:
        request = urllib.request.Request(
            self.base_url + "/chat/completions",
            data=json.dumps(self._payload(prompt), ensure_ascii=False).encode("utf-8"),
            headers={
                "Authorization": "Bearer " + self.api_key,
                "Content-Type": "application/json",
                "Accept": "application/json",
                "X-App-URL": self.app_url,
            },
            method="POST",
        )
        try:
            with self._opener(request, timeout=self.timeout) as response:
                body = response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            # Do not copy a response body or request headers into logs.
            raise TokenDanceError(f"TokenDance HTTP {exc.code}") from None
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as exc:
            raise TokenDanceError(f"TokenDance transport failure: {type(exc).__name__}") from None
        try:
            message = json.loads(body)["choices"][0]["message"]["content"]
        except (json.JSONDecodeError, KeyError, IndexError, TypeError):
            raise TokenDanceError("TokenDance response has no assistant message") from None
        if isinstance(message, list):
            message = "".join(
                str(part.get("text", "")) for part in message if isinstance(part, dict)
            )
        if not isinstance(message, str) or not message.strip():
            raise TokenDanceError("TokenDance response has no assistant text")
        raw = message.strip()
        try:
            parsed = _extract_json(raw)
            exit_code = 0
        except (ValueError, json.JSONDecodeError):
            parsed = {}
            exit_code = 1
        return AgentResult(self.backend, raw, parsed, [], exit_code, model=self.model)

    def dream(self, prompt: str) -> AgentResult:
        raise TokenDanceError("TokenDance fallback is not enabled for Dream or file-editing calls")


_TRANSIENT_FAILURE = re.compile(
    r"\b(?:408|429|500|502|503|504)\b|rate[- ]?limit|overloaded|timed?[ -]?out|"
    r"connection (?:refused|reset|closed)|temporarily unavailable|service unavailable|"
    r"gateway timeout|upstream (?:error|unavailable|timeout)|network (?:error|unavailable)|"
    r"econnreset|econnrefused",
    re.IGNORECASE,
)


def should_failover(result: AgentResult) -> bool:
    """Only switch on an invocation failure that looks transient, never invalid model output."""
    if result.exit_code == 0:
        return False
    return bool(_TRANSIENT_FAILURE.search(result.raw_output or ""))


def _switchable_exception(exc: BaseException) -> bool:
    return isinstance(exc, (TimeoutError, ConnectionError, subprocess.TimeoutExpired)) or type(
        exc
    ).__name__ in {"ConnectTimeout", "ReadTimeout", "RemoteDisconnected"}


def _failed_fallback(primary: AgentResult, error: str) -> AgentResult:
    return AgentResult(
        primary.backend,
        primary.raw_output + "\nTokenDance fallback unavailable: " + error,
        primary.parsed,
        primary.command,
        primary.exit_code,
        model=primary.model,
        fallback_reason=primary.fallback_reason,
    )


class FallbackAgent:
    """Delegate a trading decision to the primary, with one optional backup call.

    Dream, format correction, MCP, and file editing intentionally remain on the
    primary runtime. A fallback result is labelled with its actual backend/model.
    """

    def __init__(self, primary: Agent, fallback: TokenDanceProvider) -> None:
        self.primary = primary
        self.fallback = fallback
        self.name = primary.name
        for attribute in ("provider", "model", "timeout", "config", "workspace"):
            if hasattr(primary, attribute):
                setattr(self, attribute, getattr(primary, attribute))

    def decide(self, prompt: str) -> AgentResult:
        try:
            result = self.primary.decide(prompt)
        except Exception as exc:
            if not _switchable_exception(exc):
                raise
            return self._use_fallback(prompt, None, type(exc).__name__)
        if not should_failover(result):
            return result
        return self._use_fallback(prompt, result, "primary provider call failed")

    def _use_fallback(
        self, prompt: str, primary: AgentResult | None, error: str
    ) -> AgentResult:
        try:
            result = self.fallback.decide(prompt)
        except TokenDanceError as exc:
            if primary is not None:
                return _failed_fallback(primary, str(exc))
            raise
        return AgentResult(
            result.backend,
            result.raw_output,
            result.parsed,
            result.command,
            result.exit_code,
            model=result.model,
            fallback_reason=error,
        )

    def dream(self, prompt: str) -> AgentResult:
        return self.primary.dream(prompt)
