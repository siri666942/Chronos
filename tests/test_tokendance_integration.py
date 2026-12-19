from __future__ import annotations

import base64
import hashlib
import io
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from src.agent_runtime import AgentResult
from src.experiment import Experiment
from src.tokenpay import (
    DEFAULT_APP_URL,
    OAuthFlow,
    TokenDanceClient,
    TokenDanceError,
    TokenDanceProvider,
    execute_with_recharge_retry,
    load_tokenpay_env,
    tokenpay_settings,
    wait_for_payment,
)
from src.tokenpay_web import TokenPayWorkbench, make_handler

ROOT = Path(__file__).resolve().parents[1]


class Response:
    def __init__(self, body: dict, headers: dict | None = None) -> None:
        self.body = json.dumps(body).encode("utf-8")
        self.headers = headers or {}

    def __enter__(self) -> Response:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self) -> bytes:
        return self.body


def http_error(status: int, recovery: str | None = None) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(
        "https://example.invalid", status, "error", {"TokenDance-Recovery-Action": recovery}, io.BytesIO(b"{}")
    )


class LocalConfigTests(unittest.TestCase):
    def test_env_file_is_optional_and_process_values_take_precedence(self) -> None:
        folder = Path(__file__).resolve().parent
        with mock.patch("src.tokenpay.tokenpay_env_path", return_value=folder / "missing.env"):
            self.assertEqual(load_tokenpay_env(environ={"HACKFLOWS_TOKENDANCE_MODEL": "x"}), {})
        with mock.patch("src.tokenpay.tokenpay_env_path", return_value=ROOT / "config" / "tokenpay.example.env"):
            loaded = load_tokenpay_env(environ={})
            self.assertEqual(loaded["HACKFLOWS_TOKENDANCE_BASE_URL"], "https://tokendance.space/gateway/v1")
            self.assertNotIn("HACKFLOWS_TOKENDANCE_API_KEY", loaded)
            selected = tokenpay_settings(environ={"HACKFLOWS_TOKENDANCE_TIMEOUT": "7"})
            self.assertEqual(selected["HACKFLOWS_TOKENDANCE_TIMEOUT"], "7")
            self.assertNotIn("HACKFLOWS_TOKENDANCE_API_KEY", selected)

    def test_local_provider_loading_does_not_change_unconfigured_default(self) -> None:
        with mock.patch("src.tokenpay.tokenpay_env_path", return_value=ROOT / "config" / "missing.env"):
            self.assertIsNone(TokenDanceProvider.from_local_config(environ={}))


class OAuthAndRecoveryTests(unittest.TestCase):
    def test_s256_pkce_and_authorization_parameters(self) -> None:
        flow = OAuthFlow(app_url="app://chronos-test")
        url = urllib.parse.urlsplit(flow.authorization_url("http://127.0.0.1:8765/callback"))
        query = urllib.parse.parse_qs(url.query)
        self.assertEqual(len(flow.verifier), 43)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(flow.verifier.encode()).digest()).rstrip(b"=").decode()
        self.assertEqual(query["code_challenge"], [challenge])
        self.assertEqual(query["code_challenge_method"], ["S256"])
        self.assertEqual(query["app_url"], ["app://chronos-test"])
        self.assertEqual(query["callback_url"], ["http://127.0.0.1:8765/callback"])
        self.assertNotIn(flow.verifier, url.query)
        self.assertNotIn("state", query)

    def test_state_rejects_mismatch_but_tolerates_missing_state(self) -> None:
        flow = OAuthFlow()
        self.assertEqual(flow.validate_callback({"code": "good"}), "good")
        with self.assertRaises(TokenDanceError):
            flow.validate_callback({"code": "good", "state": "wrong"})
        self.assertEqual(flow.validate_callback({"code": "good", "state": flow.state}), "good")
        with self.assertRaises(TokenDanceError):
            flow.validate_callback({"error": "access_denied"})

    def test_exchange_sends_pkce_once_and_retains_secret_only_in_result(self) -> None:
        seen = []

        def opener(request, timeout):
            seen.append(json.loads(request.data))
            return Response({"key": "unit-secret-oauth-key"})

        flow = OAuthFlow(opener=opener)
        verifier = flow.verifier
        self.assertEqual(flow.exchange_code("one-time-code"), "unit-secret-oauth-key")
        self.assertEqual(seen, [{"code": "one-time-code", "code_verifier": verifier, "code_challenge_method": "S256"}])
        self.assertEqual(flow.verifier, "")
        with self.assertRaises(TokenDanceError):
            flow.exchange_code("one-time-code")
        self.assertEqual(len(seen), 1)

    def test_recovery_header_is_preserved_on_chat_and_portal_errors(self) -> None:
        for action in ("top_up_balance", "reauthorize_api_key", "api_key_quota"):
            def opener(request, timeout):
                raise http_error(403, action)
            provider = TokenDanceProvider(api_key="placeholder", model="m", opener=opener)
            with self.assertRaises(TokenDanceError) as caught:
                provider.decide("{}")
            self.assertEqual(caught.exception.recovery_action, action)
            client = TokenDanceClient(api_key="placeholder", opener=opener)
            with self.assertRaises(TokenDanceError) as portal:
                client.balance()
            self.assertEqual(portal.exception.recovery_action, action)

    def test_provider_records_trace_usage_and_always_sends_app_url(self) -> None:
        requests = []
        def opener(request, timeout):
            requests.append(request)
            return Response(
                {"id": "resp-1", "model": "m", "usage": {"prompt_tokens": 10, "completion_tokens": 5, "cost": 0.1},
                 "choices": [{"message": {"content": '{"target_position": 0.5, "reason": "historical fixture"}'}}]},
                {"X-Trace-Id": "trace-1"},
            )
        provider = TokenDanceProvider(api_key="placeholder", model="m", opener=opener)
        result = provider.decide("{}")
        self.assertEqual(result.trace_id, "trace-1")
        self.assertEqual(result.request_id, "resp-1")
        self.assertEqual(result.usage["prompt_tokens"], 10)
        self.assertEqual(requests[0].get_header("X-app-url"), DEFAULT_APP_URL)

    def test_direct_provider_disables_dream_and_records_actual_model(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder)
            provider = TokenDanceProvider(
                api_key="placeholder", model="model-test",
                opener=lambda request, timeout: Response({"id": "r1", "model": "model-test",
                    "choices": [{"message": {"content": '{"target_position": 0, "reason": "historical"}'}}]}),
            )
            experiment = Experiment(
                run_dir=project / "run", csv_path=ROOT / "data" / "fixtures" / "AAPL.csv",
                symbol="AAPL", agent=provider, project_root=project, decision_count=1,
                dream_every=0, dream_mode="local",
            )
            self.assertFalse(experiment.dream_enabled)
            self.assertIsNone(experiment.dream_runner)
            summary = experiment.run()
            self.assertEqual(summary["backends"], ["tokendance"])
            self.assertEqual(summary["dreams"], 0)
            episode = json.loads((project / "run" / "episodes.jsonl").read_text(encoding="utf-8"))
            self.assertEqual(episode["input"]["memory_context"]["mode"], "disabled")
            self.assertNotIn("memory", episode["input"]["instruction"])
            session = project / episode["session_dir"]
            meta = json.loads((session / "meta.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["actual_model"], "model-test")


class ClientAndPaymentTests(unittest.TestCase):
    def client(self, opener) -> TokenDanceClient:
        return TokenDanceClient(api_key="placeholder", opener=opener)

    def test_account_methods_use_official_paths_and_redeem_body(self) -> None:
        calls = []
        def opener(request, timeout):
            calls.append((request.get_method(), request.full_url, json.loads(request.data) if request.data else None))
            if request.full_url.endswith("/balance"):
                return Response({"balance": {"credits": 2000000, "credits_used": 1500000, "balance": 500000}})
            if request.full_url.endswith("/redeem"):
                return Response({"credits": 1000000})
            return Response({"items": [], "total": 0})
        client = self.client(opener)
        self.assertEqual(client.balance()["balance"], 500000)
        self.assertEqual(client.usage()["items"], [])
        self.assertEqual(client.redeem("demo-code"), {"credits": 1000000})
        self.assertTrue(calls[0][1].endswith("/portal/api/v1/user/balance"))
        self.assertEqual(calls[-1][2], {"code": "demo-code"})

    def test_payment_amount_validation_happens_before_http(self) -> None:
        def opener(request, timeout):
            self.fail("invalid amounts must not send a payment request")
        client = self.client(opener)
        for bad in (0, 100001, 2.5, True, "10"):
            with self.assertRaises(ValueError):
                client.create_payment(bad)

    def test_payment_polls_with_server_url_and_renders_qr_payload(self) -> None:
        calls = []
        statuses = iter(["pending", "paid"])
        def opener(request, timeout):
            calls.append(request.full_url)
            if request.full_url.endswith("/payment/sessions"):
                self.assertEqual(request.data, b'{"amount": 10}')
                return Response({"session": {
                    "id": "p1", "amount": 10, "status": "pending", "payment_url": "weixin://wxpay/bizpayurl?pr=demo",
                    "status_url": "https://tokendance.space/portal/api/v1/payment/sessions/p1", "expired_at": 1000,
                }})
            return Response({"session": {"id": "p1", "status": next(statuses), "paid_at": "now", "amount": 10}})
        client = self.client(opener)
        session = client.create_payment(10)
        self.assertEqual(session["status_url"], "https://tokendance.space/portal/api/v1/payment/sessions/p1")
        states = []
        wait_for_payment(client, session, on_status=lambda status: states.append(status["status"]), now=lambda: 500, sleep=lambda _: None)
        self.assertEqual(states, ["pending", "paid"])
        self.assertIn("weixin://wxpay", client.create_payment(10)["payment_url"])
        png = client.payment_qr_png({"payment_url": "weixin://wxpay/bizpayurl?pr=demo"})
        self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertEqual(sum(url.endswith("/payment/sessions/p1") for url in calls), 2)

    def test_terminal_states_and_expiry_stop_polling(self) -> None:
        for terminal in ("failed", "closed", "refunded"):
            client = self.client(lambda request, timeout, state=terminal: Response({"session": {"status": state}}))
            with self.assertRaises(TokenDanceError):
                wait_for_payment(client, {"status_url": "https://example.invalid/p", "expired_at": 100}, now=lambda: 90, sleep=lambda _: None)
        client = self.client(lambda request, timeout: Response({"session": {"status": "pending"}}))
        sleeps = []
        with self.assertRaises(TokenDanceError):
            wait_for_payment(client, {"status_url": "https://example.invalid/p", "expired_at": 100}, now=lambda: 101, sleep=lambda s: sleeps.append(s))

    def test_unconfirmed_recharge_never_creates_session_or_retries(self) -> None:
        class Provider:
            def decide(self, prompt):
                raise TokenDanceError("no balance", recovery_action="top_up_balance")
        class Client:
            def create_payment(self, amount):
                self.fail("unconfirmed amount must not create a payment")
        with self.assertRaises(TokenDanceError):
            execute_with_recharge_retry(Provider(), "original prompt", Client(), amount=10, confirm_amount=lambda _: False)

    def test_paid_payment_retries_the_identical_original_prompt_exactly_once(self) -> None:
        calls = []
        class Provider:
            def decide(self, prompt):
                calls.append(prompt)
                if len(calls) == 1:
                    raise TokenDanceError("insufficient", recovery_action="top_up_balance")
                return AgentResult("tokendance", "{}", {"target_position": 0.5, "reason": "historical"}, [], 0)
        def opener(request, timeout):
            if request.full_url.endswith("/payment/sessions"):
                return Response({"session": {"id": "p1", "status": "pending", "amount": 10, "payment_url": "weixin://demo", "status_url": "https://tokendance.space/portal/api/v1/payment/sessions/p1", "expired_at": 1000}})
            return Response({"session": {"id": "p1", "status": "paid", "paid_at": "now"}})
        client = TokenDanceClient(api_key="placeholder", opener=opener)
        events = []
        result = execute_with_recharge_retry(Provider(), "the original prompt", client, amount=10, confirm_amount=lambda amount: amount == 10, on_payment=events.append, now=lambda: 500, sleep=lambda _: None)
        self.assertEqual(calls, ["the original prompt", "the original prompt"])
        self.assertEqual(result.parsed["target_position"], 0.5)
        self.assertTrue(any(event["type"] == "retried" for event in events))


class WorkbenchTests(unittest.TestCase):
    def make_app(self, opener=None) -> TokenPayWorkbench:
        return TokenPayWorkbench(api_key="placeholder", project_root=ROOT, app_url=DEFAULT_APP_URL,
                                 portal_url="https://tokendance.space/portal/api/v1", model="model-test", opener=opener)

    def test_fixture_is_visible_history_only_and_decision_path_is_direct(self) -> None:
        app = self.make_app(lambda request, timeout: Response({"choices": [{"message": {"content": '{"target_position": 0, "reason": "conservative"}'}}]}))
        prompt = app.test_fixture_prompt()
        self.assertEqual(prompt["as_of_date"], prompt["visible_history"][-1]["date"])
        self.assertEqual(len(prompt["visible_history"]), 30)
        self.assertTrue(all(row["date"] <= prompt["as_of_date"] for row in prompt["visible_history"]))
        result = app.run_prompt(json.dumps(prompt))
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["result"]["backend"], "tokendance")
        self.assertEqual(result["result"]["requested_backend"], "tokendance")
        with self.assertRaises(ValueError):
            app.run_prompt("not json")

    def test_recovery_paths_cover_top_up_reauthorize_quota(self) -> None:
        app = self.make_app(lambda request, timeout: (_ for _ in ()).throw(http_error(403, "top_up_balance")))
        self.assertEqual(app.run_prompt("{}")["status"], "top_up")
        for action, expected in [("reauthorize_api_key", "reauthorize"), ("api_key_quota", "quota"), ("other", "error")]:
            app = self.make_app(lambda request, timeout, act=action: (_ for _ in ()).throw(http_error(403, act)))
            self.assertEqual(app.run_prompt("{}")["status"], expected)

    def test_background_payment_returns_qr_and_completes_without_ui_storage(self) -> None:
        calls = []
        def opener(request, timeout):
            calls.append(request)
            if request.full_url.endswith("/chat/completions"):
                if sum(url.endswith("/chat/completions") for url in (r.full_url for r in calls)) == 1:
                    raise http_error(403, "top_up_balance")
                return Response({"choices": [{"message": {"content": '{"target_position": 0.5, "reason": "historical"}'}}]})
            if request.full_url.endswith("/payment/sessions"):
                self.assertEqual(json.loads(request.data), {"amount": 2})
                return Response({"session": {"id": "p1", "amount": 2, "status": "pending", "payment_url": "weixin://qr-payload", "status_url": "https://tokendance.space/portal/api/v1/payment/sessions/p1", "expired_at": 10000}})
            return Response({"session": {"id": "p1", "status": "paid", "paid_at": "now"}})
        app = self.make_app(opener)
        self.assertEqual(app.payment_action, None)
        prompt = '{"task":"decide"}'
        self.assertEqual(app.run_prompt(prompt)["status"], "top_up")
        with mock.patch("src.tokenpay_web.TokenDanceClient.payment_status", side_effect=lambda session: {"status": "paid", "paid_at": "now"}):
            response = app.confirm_payment(2)
            if response["status"] == "complete":
                # Fast status doubles may finish before the controller returns; the QR
                # endpoint is only needed while a session is still pending.
                self.assertEqual(app.payment_action["status"], "paid")
            else:
                self.assertTrue(response["qr_png"]["data"])
            app._payment_worker.join(timeout=5)
            final = app.payment_status_payload()
        self.assertEqual(final["status"], "complete")
        self.assertEqual(final["result"]["decision"]["target_position"], 0.5)
        self.assertEqual(sum(r.full_url.endswith("/chat/completions") for r in calls), 2)
        self.assertEqual(calls[-1].get_header("X-app-url"), DEFAULT_APP_URL)
        self.assertFalse(any("placeholder" in json.dumps(value) for value in (final.get("usage", {}),)))

    def test_http_ui_and_oauth_callback_state_cookie_and_no_key_in_responses(self) -> None:
        app = self.make_app(lambda request, timeout: Response({"key": "unit-oauth-key"}))
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}"
        try:
            with urllib.request.urlopen(base + "/", timeout=5) as page:
                source = page.read().decode("utf-8")
                self.assertIn("Chronos", source)
                self.assertNotIn("localStorage", source)
                self.assertNotIn("sessionStorage", source)
            start = urllib.request.Request(base + "/api/oauth/start", data=b"{}", method="POST", headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(start, timeout=5) as response:
                cookie = response.headers["Set-Cookie"].split(";", 1)[0]
                url = json.loads(response.read())["authorization_url"]
            state = app.pending_oauth_state()
            self.assertTrue(cookie.startswith("chronos_oauth_state="))
            callback = urllib.request.Request(base + "/callback?code=test-one-time", headers={"Cookie": cookie})
            opener = urllib.request.build_opener(_NoRedirect)
            with self.assertRaises(urllib.error.HTTPError) as redirected:
                opener.open(callback, timeout=5)
            self.assertEqual(redirected.exception.code, 302)
            self.assertEqual(app.api_key, "unit-oauth-key")
            self.assertNotIn("unit-oauth-key", url)
            # Replaying the callback cannot reuse the flow.
            with self.assertRaises(urllib.error.HTTPError):
                opener.open(callback, timeout=5)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    def test_payment_requires_prior_top_up_and_whole_yuan(self) -> None:
        app = self.make_app()
        with self.assertRaises(TokenDanceError):
            app.confirm_payment(1)
        app.run_prompt = lambda prompt: {"status": "top_up"}
        app._pending_prompt = "{}"
        for value in ("1.5", 0, True, -1):
            with self.assertRaises(ValueError):
                app.confirm_payment(value)


if __name__ == "__main__":
    unittest.main()


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None
