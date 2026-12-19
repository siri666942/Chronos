from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from .agent_runtime import Agent, AgentResult, _extract_json

DEFAULT_BASE_URL = "https://tokendance.space/gateway/v1"
DEFAULT_PORTAL_URL = "https://tokendance.space/portal/api/v1"
DEFAULT_AUTHORIZE_URL = "https://tokendance.space/auth"
DEFAULT_APP_URL = "app://chronos-historical-agent"
ENV_API_KEY = "HACKFLOWS_TOKENDANCE_API_KEY"
ENV_MODEL = "HACKFLOWS_TOKENDANCE_MODEL"
ENV_BASE_URL = "HACKFLOWS_TOKENDANCE_BASE_URL"
ENV_APP_URL = "HACKFLOWS_TOKENDANCE_APP_URL"
ENV_TIMEOUT = "HACKFLOWS_TOKENDANCE_TIMEOUT"
ENV_PORTAL_URL = "HACKFLOWS_TOKENDANCE_PORTAL_URL"
ENV_ENV_FILE = "HACKFLOWS_TOKENDANCE_ENV_FILE"
ENV_LOAD_FILE = "HACKFLOWS_LOAD_TOKENPAY_ENV"
TOKENPAY_ENV_KEYS = {
    ENV_API_KEY,
    ENV_MODEL,
    ENV_BASE_URL,
    ENV_APP_URL,
    ENV_TIMEOUT,
    ENV_PORTAL_URL,
}
RECOVERY_HEADER = "TokenDance-Recovery-Action"
RECOVERY_ACTIONS = {"top_up_balance", "reauthorize_api_key", "api_key_quota"}
_ENV_LINE = re.compile(r"^(?:export\s+)?([A-Z][A-Z0-9_]*)=(.*)$")


class TokenDanceError(RuntimeError):
    """A provider error that is safe to record without credentials."""

    def __init__(
        self,
        message: str,
        *,
        status: int | None = None,
        recovery_action: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.recovery_action = (
            recovery_action if recovery_action in RECOVERY_ACTIONS else None
        )


def tokenpay_env_path(project_root: str | Path | None = None) -> Path:
    explicit = os.environ.get(ENV_ENV_FILE, "").strip()
    if explicit:
        return Path(explicit).expanduser().resolve()
    root = Path(project_root) if project_root else Path(__file__).resolve().parents[1]
    return (root / "config" / "tokenpay.env").resolve()


def load_tokenpay_env(
    project_root: str | Path | None = None,
    *,
    environ: Mapping[str, str] | None = None,
    override: bool = False,
) -> dict[str, str]:
    """Read a local KEY=VALUE env file without mutating os.environ.

    Only TokenDance settings are accepted; explicit process environment wins.
    This keeps credentials out of config files that are loaded or printed by Pi.
    """
    target = os.environ if environ is None else environ
    load_file = target.get(ENV_LOAD_FILE, "1").strip().lower() not in {"0", "false", "no"}
    if not load_file:
        return {}
    path = tokenpay_env_path(project_root)
    if not path.is_file():
        return {}
    values: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = _ENV_LINE.match(line)
        if not match or match.group(1) not in TOKENPAY_ENV_KEYS:
            continue
        key, value = match.groups()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]
        if value:
            values[key] = value
    return {
        key: value for key, value in values.items() if override or target.get(key) in (None, "")
    }


def tokenpay_settings(
    project_root: str | Path | None = None,
    *,
    environ: Mapping[str, str] | None = None,
) -> dict[str, str]:
    process = dict(os.environ if environ is None else environ)
    from_file = load_tokenpay_env(project_root, environ=process)
    return {**from_file, **{key: process[key] for key in TOKENPAY_ENV_KEYS if process.get(key)}}


def _base64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def make_pkce_pair() -> tuple[str, str]:
    verifier = _base64url(secrets.token_bytes(32))
    challenge = _base64url(hashlib.sha256(verifier.encode("ascii")).digest())
    return verifier, challenge


class OAuthFlow:
    """One in-memory OAuth flow with S256 PKCE and a single-use callback/state."""

    def __init__(
        self,
        *,
        authorize_url: str = DEFAULT_AUTHORIZE_URL,
        exchange_url: str = DEFAULT_PORTAL_URL + "/auth/keys",
        app_url: str = DEFAULT_APP_URL,
        key_name: str = "Chronos",
        opener: Callable[..., Any] | None = None,
    ) -> None:
        self.authorize_url = authorize_url
        self.exchange_url = exchange_url
        self.app_url = app_url
        self.key_name = key_name
        self._opener = opener or urllib.request.urlopen
        self.verifier, self.challenge = make_pkce_pair()
        self.state = secrets.token_urlsafe(24)
        self.redirect_uri: str | None = None
        self.used = False

    def authorization_url(self, callback_url: str | None = None) -> str:
        self.redirect_uri = callback_url
        params = {
            "code_challenge": self.challenge,
            "code_challenge_method": "S256",
            "key_name": self.key_name,
            "app_url": self.app_url,
        }
        if callback_url:
            params["callback_url"] = callback_url
        return self.authorize_url + "?" + urllib.parse.urlencode(params)

    def validate_callback(self, query: Mapping[str, str]) -> str:
        returned_state = query.get("state")
        if returned_state and not hmac.compare_digest(returned_state, self.state):
            raise TokenDanceError("TokenDance OAuth state mismatch")
        if query.get("error"):
            raise TokenDanceError("TokenDance OAuth was not authorized")
        code = query.get("code", "").strip()
        if not code:
            raise TokenDanceError("TokenDance OAuth callback has no code")
        return code

    def exchange_code(self, code: str) -> str:
        if self.used or not self.verifier:
            raise TokenDanceError("TokenDance OAuth code was already exchanged")
        verifier = self.verifier
        self.verifier = ""
        request = urllib.request.Request(
            self.exchange_url,
            data=json.dumps(
                {"code": code, "code_verifier": verifier, "code_challenge_method": "S256"}
            ).encode("utf-8"),
            headers={"Content-Type": "application/json", "Accept": "application/json"},
            method="POST",
        )
        try:
            with self._opener(request, timeout=30) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            self.used = True
            raise TokenDanceError(f"TokenDance OAuth exchange HTTP {exc.code}", status=exc.code) from None
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError, json.JSONDecodeError):
            self.used = True
            raise TokenDanceError("TokenDance OAuth exchange failed") from None
        key = payload.get("key") if isinstance(payload, dict) else None
        if not isinstance(key, str) or not key.strip():
            raise TokenDanceError("TokenDance OAuth exchange returned no API key")
        self.used = True
        return key.strip()


class TokenDanceClient:
    """Small official HTTP client; callers keep API keys in memory."""

    def __init__(
        self,
        *,
        api_key: str,
        portal_url: str = DEFAULT_PORTAL_URL,
        timeout: float = 30,
        opener: Callable[..., Any] | None = None,
    ) -> None:
        if not api_key:
            raise ValueError("TokenDance API key is required")
        self.api_key = api_key
        self.portal_url = portal_url.rstrip("/")
        self.timeout = timeout
        self._opener = opener or urllib.request.urlopen

    def _request(
        self,
        method: str,
        url: str,
        *,
        body: dict[str, Any] | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> tuple[Any, Mapping[str, str]]:
        merged = {
            "Authorization": "Bearer " + self.api_key,
            "Accept": "application/json",
            **(headers or {}),
        }
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            merged["Content-Type"] = "application/json"
        request = urllib.request.Request(url, data=data, headers=merged, method=method)
        try:
            with self._opener(request, timeout=self.timeout) as response:
                raw_headers = getattr(response, "headers", {})
                return json.loads(response.read().decode("utf-8")), raw_headers
        except urllib.error.HTTPError as exc:
            action = exc.headers.get(RECOVERY_HEADER) if exc.headers is not None else None
            raise TokenDanceError(
                f"TokenDance HTTP {exc.code}",
                status=exc.code,
                recovery_action=action,
            ) from None
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError, json.JSONDecodeError):
            raise TokenDanceError("TokenDance transport or response failure") from None

    def _portal(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        payload, _ = self._request(method, self.portal_url + path, **kwargs)
        if not isinstance(payload, dict):
            raise TokenDanceError("TokenDance returned an unexpected response shape")
        return payload

    def key_info(self) -> dict[str, Any]:
        return self._portal("GET", "/key")

    def balance(self) -> dict[str, Any]:
        payload = self._portal("GET", "/user/balance")
        balance = payload.get("balance")
        if not isinstance(balance, dict):
            raise TokenDanceError("TokenDance balance response has no balance object")
        for field in ("credits", "credits_used", "balance"):
            if not isinstance(balance.get(field), int):
                raise TokenDanceError("TokenDance balance fields must be integers")
        return balance

    def usage(self, *, limit: int = 20, window: str | None = None) -> dict[str, Any]:
        if not 1 <= limit <= 500:
            raise ValueError("usage limit must be between 1 and 500")
        query = {"limit": str(limit)}
        if window:
            query["window"] = window
        return self._portal("GET", "/usage?" + urllib.parse.urlencode(query))

    def redeem(self, code: str) -> dict[str, Any]:
        if not isinstance(code, str) or not code.strip():
            raise ValueError("redemption code is required")
        return self._portal("POST", "/redemption/redeem", body={"code": code.strip()})

    def create_payment(self, amount: int) -> dict[str, Any]:
        if isinstance(amount, bool) or not isinstance(amount, int) or not 1 <= amount <= 100000:
            raise ValueError("recharge amount must be an integer number of yuan from 1 to 100000")
        payload = self._portal("POST", "/payment/sessions", body={"amount": amount})
        session = payload.get("session")
        if not isinstance(session, dict):
            raise TokenDanceError("TokenDance payment response has no session")
        for field in ("id", "status", "payment_url", "status_url"):
            if not isinstance(session.get(field), str) or not session[field]:
                raise TokenDanceError(f"TokenDance payment session has no {field}")
        self._validate_status_url(session["status_url"])
        return session

    def _validate_status_url(self, status_url: str) -> None:
        expected = urllib.parse.urlsplit(self.portal_url)
        actual = urllib.parse.urlsplit(status_url)
        if (
            actual.scheme != expected.scheme
            or actual.netloc != expected.netloc
            or not actual.path.startswith(expected.path.rstrip("/") + "/payment/sessions/")
        ):
            raise TokenDanceError("TokenDance returned an unexpected payment status URL")

    def payment_status(self, session: Mapping[str, Any]) -> dict[str, Any]:
        status_url = str(session.get("status_url") or "")
        self._validate_status_url(status_url)
        payload, _ = self._request("GET", status_url)
        result = payload.get("session", payload) if isinstance(payload, dict) else None
        if not isinstance(result, dict):
            raise TokenDanceError("TokenDance payment status response has no session")
        return result

    def payment_qr_png(self, session: Mapping[str, Any]) -> bytes:
        """Render the aggregate-code payload; payment_url is not a web link."""
        from io import BytesIO

        import qrcode

        image = qrcode.make(str(session["payment_url"]))
        buffer = BytesIO()
        image.save(buffer, format="PNG")
        return buffer.getvalue()


class TokenDanceProvider:
    """OpenAI-compatible TokenDance chat provider for one historical decision."""

    backend = "tokendance"
    name = "tokendance"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str = DEFAULT_BASE_URL,
        app_url: str = DEFAULT_APP_URL,
        timeout: float = 30,
        portal_url: str = DEFAULT_PORTAL_URL,
        opener: Callable[..., Any] | None = None,
    ) -> None:
        if not api_key or not model:
            raise ValueError("TokenDance API key and model are required")
        base = base_url.rstrip("/")
        if base.endswith("/chat/completions"):
            base = base[: -len("/chat/completions")].rstrip("/")
        if not base.startswith(("https://", "http://")):
            raise ValueError("TokenDance base URL must use http(s)")
        if not app_url or not app_url.startswith(("https://", "http://", "app://")):
            raise ValueError("TokenDance X-App-URL must be a complete stable URL")
        self.api_key = api_key
        self.model = model
        self.base_url = base
        self.app_url = app_url
        self.timeout = timeout
        self.portal_url = portal_url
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
                portal_url=env.get(ENV_PORTAL_URL, DEFAULT_PORTAL_URL).strip() or DEFAULT_PORTAL_URL,
                opener=opener,
            )
        except ValueError:
            return None

    @classmethod
    def from_local_config(
        cls,
        project_root: str | Path | None = None,
        *,
        environ: Mapping[str, str] | None = None,
        opener: Callable[..., Any] | None = None,
    ) -> TokenDanceProvider | None:
        return cls.from_env(tokenpay_settings(project_root, environ=environ), opener=opener)

    def _payload(self, prompt: str) -> dict[str, Any]:
        instruction = (
            "You are the stateless HTTP provider for one Chronos historical trading "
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
        try:
            parsed_prompt = json.loads(
                prompt,
                parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)),
            )
        except json.JSONDecodeError:
            raise TokenDanceError("TokenDance decision prompt must be valid JSON") from None
        except ValueError:
            raise TokenDanceError("TokenDance decision prompt contains invalid JSON constants") from None
        if not isinstance(parsed_prompt, dict):
            raise TokenDanceError("TokenDance decision prompt must be a JSON object")
        task = parsed_prompt.get("task", "decide")
        if task != "decide":
            raise TokenDanceError("TokenDance provider only handles a single historical decision")
        as_of_date = parsed_prompt.get("as_of_date")
        if isinstance(as_of_date, str):
            for row in parsed_prompt.get("visible_history", []):
                if isinstance(row, dict) and str(row.get("date", "")) > as_of_date:
                    raise TokenDanceError("visible_history contains a date after as_of_date")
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
                headers = getattr(response, "headers", {})
        except urllib.error.HTTPError as exc:
            action = exc.headers.get(RECOVERY_HEADER) if exc.headers is not None else None
            # Do not copy a response body or request headers into logs.
            raise TokenDanceError(
                f"TokenDance HTTP {exc.code}",
                status=exc.code,
                recovery_action=action,
            ) from None
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as exc:
            raise TokenDanceError(f"TokenDance transport failure: {type(exc).__name__}") from None
        try:
            payload = json.loads(body)
            message = payload["choices"][0]["message"]["content"]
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
        return AgentResult(
            self.backend,
            raw,
            parsed,
            [],
            exit_code,
            model=str(payload.get("model") or self.model),
            usage=payload.get("usage") if isinstance(payload.get("usage"), dict) else {},
            trace_id=headers.get("X-Trace-Id"),
            request_id=payload.get("id") if isinstance(payload.get("id"), str) else None,
        )

    def dream(self, prompt: str) -> AgentResult:
        raise TokenDanceError("TokenDance stateless provider is not enabled for Dream or file editing")


def wait_for_payment(
    client: TokenDanceClient,
    session: Mapping[str, Any],
    *,
    on_status: Callable[[dict[str, Any]], None] | None = None,
    poll_interval: float = 3.0,
    now: Callable[[], float] | None = None,
    sleep: Callable[[float], Any] | None = None,
) -> dict[str, Any]:
    """Poll the server-provided status URL until paid or the session ends."""
    import time

    clock = now or time.time
    wait = sleep or time.sleep
    while True:
        status = client.payment_status(session)
        state = status.get("status")
        if on_status:
            on_status(status)
        if state == "paid":
            return status
        if state in {"failed", "closed", "refunded"}:
            raise TokenDanceError(f"TokenDance payment ended with status {state}")
        if state != "pending":
            raise TokenDanceError("TokenDance payment returned an unknown status")
        expires = session.get("expired_at")
        if isinstance(expires, (int, float)) and clock() >= expires:
            raise TokenDanceError("TokenDance payment session expired")
        wait(poll_interval)


def execute_with_recharge_retry(
    provider: TokenDanceProvider,
    prompt: str,
    client: TokenDanceClient,
    *,
    amount: int,
    confirm_amount: Callable[[int], bool],
    on_payment: Callable[[dict[str, Any]], None] | None = None,
    poll_interval: float = 3.0,
    now: Callable[[], float] | None = None,
    sleep: Callable[[float], Any] | None = None,
) -> AgentResult:
    """Retry the exact original call once after an explicitly confirmed top-up is paid."""
    try:
        return provider.decide(prompt)
    except TokenDanceError as exc:
        if exc.recovery_action != "top_up_balance":
            raise
    return _recharge_after_failure(
        provider,
        prompt,
        client,
        amount=amount,
        confirm_amount=confirm_amount,
        on_payment=on_payment,
        poll_interval=poll_interval,
        now=now,
        sleep=sleep,
    )


def _recharge_after_failure(
    provider: TokenDanceProvider,
    prompt: str,
    client: TokenDanceClient,
    *,
    amount: int,
    confirm_amount: Callable[[int], bool],
    on_payment: Callable[[dict[str, Any]], None] | None = None,
    poll_interval: float = 3.0,
    now: Callable[[], float] | None = None,
    sleep: Callable[[float], Any] | None = None,
) -> AgentResult:
    """Handle an already observed insufficient-balance failure without another paid attempt."""
    if isinstance(amount, bool) or not isinstance(amount, int) or not 1 <= amount <= 100000:
        raise ValueError("recharge amount must be an integer number of yuan from 1 to 100000")
    if not confirm_amount(amount):
        raise TokenDanceError("Recharge was not confirmed; original request was not retried")
    session = client.create_payment(amount)
    if on_payment:
        on_payment({"type": "created", "session": session})

    def on_status(status: dict[str, Any]) -> None:
        if on_payment:
            on_payment({"type": "status", "session": status})

    paid = wait_for_payment(
        client,
        session,
        on_status=on_status,
        poll_interval=poll_interval,
        now=now,
        sleep=sleep,
    )
    try:
        return provider.decide(prompt)
    finally:
        if on_payment:
            on_payment({"type": "retried", "paid_at": paid.get("paid_at")})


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
            usage=result.usage,
            trace_id=result.trace_id,
            request_id=result.request_id,
        )

    def dream(self, prompt: str) -> AgentResult:
        return self.primary.dream(prompt)
