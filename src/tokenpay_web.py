from __future__ import annotations

import argparse
import json
import secrets
import threading
import urllib.parse
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from .tokenpay import (
    DEFAULT_APP_URL,
    DEFAULT_PORTAL_URL,
    OAuthFlow,
    TokenDanceClient,
    TokenDanceError,
    TokenDanceProvider,
    _recharge_after_failure as recharge_after_failure,
    tokenpay_settings,
)


class TokenPayWorkbench:
    """In-memory OAuth key, original prompt, and payment orchestration for the local UI."""

    def __init__(
        self,
        *,
        api_key: str | None,
        project_root: Path,
        app_url: str,
        portal_url: str,
        model: str,
        opener: Any = None,
    ) -> None:
        self.api_key = api_key
        self.project_root = project_root
        self.app_url = app_url
        self.portal_url = portal_url.rstrip("/")
        self.model = model
        self._opener = opener
        self.oauth: OAuthFlow | None = None
        self._lock = threading.Lock()
        self._payment_worker: threading.Thread | None = None
        self._payment_created = threading.Event()
        self._payment_session: dict[str, Any] | None = None
        self._pending_prompt: str | None = None
        self.last_result: dict[str, Any] | None = None
        self.last_error: str | None = None
        self.outcome_status: str | None = None
        self._active_oauth_state: str | None = None
        self.payment_events: list[dict[str, Any]] = []
        self.payment_action: dict[str, Any] | None = None

    @property
    def authorized(self) -> bool:
        return bool(self.api_key)

    def client(self, api_key: str | None = None) -> TokenDanceClient:
        return TokenDanceClient(
            api_key=api_key or self.api_key or "",
            portal_url=self.portal_url,
            opener=self._opener,
        )

    def provider(self, api_key: str | None = None) -> TokenDanceProvider:
        return TokenDanceProvider(
            api_key=api_key or self.api_key or "",
            model=self.model,
            app_url=self.app_url,
            portal_url=self.portal_url,
            opener=self._opener,
        )

    def start_oauth(self, callback_url: str) -> str:
        if self._payment_worker is not None and self._payment_worker.is_alive():
            raise TokenDanceError("Wait for the current payment flow before starting OAuth")
        oauth = OAuthFlow(
            app_url=self.app_url,
            exchange_url=self.portal_url + "/auth/keys",
            opener=self._opener,
        )
        self.oauth, self._active_oauth_state = oauth, oauth.state
        return oauth.authorization_url(callback_url)

    def finish_oauth(self, query: dict[str, str], cookie_state: str | None = None) -> dict[str, Any]:
        oauth = self.oauth
        if oauth is None:
            raise TokenDanceError("Start a new TokenDance authorization first")
        if not cookie_state or not self._active_oauth_state or not secrets.compare_digest(cookie_state, self._active_oauth_state):
            raise TokenDanceError("TokenDance OAuth browser state mismatch")
        code = oauth.validate_callback(query)
        key = oauth.exchange_code(code)
        with self._lock:
            if self.oauth is not oauth:
                raise TokenDanceError("OAuth flow is no longer active")
            self.api_key = key
            self.oauth = None
            self._active_oauth_state = None
        return {"authorized": True}

    def pending_oauth_state(self) -> str | None:
        return self._active_oauth_state

    def account(self) -> dict[str, Any]:
        client = self.client()
        balance = client.balance()
        return {
            "balance": balance,
            "balance_yuan": balance["balance"] / 1_000_000,
            "key": client.key_info(),
            "app_url": self.app_url,
        }

    def usage(self) -> dict[str, Any]:
        return self.client().usage(limit=10, window="24h")

    def redeem(self, code: str) -> dict[str, Any]:
        return self.client().redeem(code)

    def run_prompt(self, prompt: str) -> dict[str, Any]:
        """Run one explicit historical prompt through TokenDance, with no Pi fallback."""
        try:
            json.loads(prompt)
        except json.JSONDecodeError:
            raise ValueError("prompt must be valid JSON") from None
        if not self.authorized:
            raise TokenDanceError("Connect a TokenDance key with OAuth first")
        if self._payment_worker is not None and self._payment_worker.is_alive():
            raise TokenDanceError("A payment retry is still running")
        self.last_error = None
        self.outcome_status = None
        self.last_result = None
        self.payment_action = None
        self.payment_events = []
        try:
            result = self.provider().decide(prompt)
        except TokenDanceError as exc:
            if exc.recovery_action == "top_up_balance":
                return self._request_recharge(prompt)
            return self._recovery_error(exc)
        self.last_result = self._record(result)
        return {"status": "complete", "result": self.last_result}

    def _record(self, result: Any) -> dict[str, Any]:
        return {
            "backend": result.backend,
            "requested_backend": result.backend,
            "model": result.model,
            "app_url": self.app_url,
            "decision": result.parsed,
            "raw_output": result.raw_output,
            "usage": result.usage,
            "trace_id": result.trace_id,
            "request_id": result.request_id,
            "exit_code": result.exit_code,
        }

    def _recovery_error(self, exc: TokenDanceError) -> dict[str, Any]:
        self.last_error = str(exc)
        if exc.recovery_action == "reauthorize_api_key":
            self.api_key = None
            return {"status": "reauthorize", "message": str(exc)}
        if exc.recovery_action == "api_key_quota":
            return {"status": "quota", "message": str(exc)}
        return {"status": "error", "message": str(exc), "http_status": exc.status}

    def _request_recharge(self, prompt: str) -> dict[str, Any]:
        self.payment_action = {
            "status": "awaiting_confirmation",
            "message": "Confirm a whole-yuan recharge amount before creating a payment session.",
            "allowed_amounts": "integer 1–100000 CNY",
        }
        with self._lock:
            self._pending_prompt = prompt
        return {"status": "top_up", "payment": self.payment_action}

    def confirm_payment(self, amount: Any) -> dict[str, Any]:
        with self._lock:
            if self._payment_worker is not None and self._payment_worker.is_alive():
                raise TokenDanceError("A payment retry is already running")
            prompt = self._pending_prompt
            if not isinstance(prompt, str) or not self.authorized:
                raise TokenDanceError("No insufficient-balance request is awaiting recharge")
            if isinstance(amount, str) and amount.strip().isdigit():
                amount = int(amount.strip())
            if isinstance(amount, bool) or not isinstance(amount, int) or not 1 <= amount <= 100000:
                raise ValueError("amount must be a whole number of yuan from 1 to 100000")
            selected = amount
            self._pending_prompt = None
            self.payment_events = []
            self.payment_action = {"status": "starting", "amount": selected}
            self.last_error = None
            self.outcome_status = None
            self.last_result = None
            self._payment_session = None
            self._payment_created.clear()
            worker = threading.Thread(
                target=self._run_payment_worker,
                args=(prompt, selected),
                name="chronos-payment-retry",
                daemon=True,
            )
            self._payment_worker = worker
            worker.start()
        if not self._payment_created.wait(timeout=35) or (
            self.payment_action and self.payment_action.get("status") == "paid"
        ):
            worker.join(timeout=3)
            return self.payment_status_payload()
        if not self._payment_created.is_set():
            raise TokenDanceError("Payment session was not created in time")
        if self.payment_action and self.payment_action.get("status") in {"error", "starting"}:
            raise TokenDanceError(self.last_error or "Payment session creation failed")
        return self.payment_status_payload()

    def _run_payment_worker(self, prompt: str, amount: int) -> None:
        try:
            result = recharge_after_failure(
                self.provider(),
                prompt,
                self.client(),
                amount=amount,
                confirm_amount=lambda selected: selected == amount,
                on_payment=self._on_payment,
                poll_interval=3.0,
            )
            self.last_result = self._record(result)
            self.outcome_status = "complete"
        except TokenDanceError as exc:
            self.last_error = str(exc)
            if exc.recovery_action == "reauthorize_api_key":
                self.api_key = None
                self.outcome_status = "reauthorize"
            elif exc.recovery_action == "api_key_quota":
                self.outcome_status = "quota"
            elif self._payment_session is None and exc.recovery_action != "top_up_balance":
                self.outcome_status = "error"
                self.payment_action = {
                    "status": "error",
                    "message": str(exc),
                    "http_status": exc.status,
                }
            else:
                self.outcome_status = "payment_error"
                self._update_payment("error", message=str(exc))
        finally:
            self._payment_created.set()

    def _on_payment(self, event: dict[str, Any]) -> None:
        self.payment_events.append(event)
        if event["type"] == "created":
            session = event["session"]
            self._payment_session = session
            self.payment_action = {
                "status": session["status"],
                "amount": session["amount"],
                "payment_url": session["payment_url"],
                "alipay_url": session.get("alipay_url"),
                "status_url": session["status_url"],
                "expired_at": session.get("expired_at"),
                "notice": "Scan the QR code or explicitly tap the Alipay button; only server status paid counts.",
            }
            self._payment_created.set()
        elif event["type"] == "status":
            session = event["session"]
            self._update_payment(
                str(session.get("status", "pending")),
                paid_at=session.get("paid_at"),
                message="Payment confirmed; retrying the exact original request once."
                if session.get("status") == "paid"
                else "Waiting for payment confirmation…",
            )
        else:
            self._update_payment("paid", message="Payment is paid. Retrying the original request once.")

    def _update_payment(self, status: str, *, message: str, paid_at: Any = None) -> None:
        if self.payment_action is None:
            self.payment_action = {"status": status}
        self.payment_action.update({"status": status, "message": message})
        if paid_at:
            self.payment_action["paid_at"] = paid_at

    @property
    def payment_session(self) -> dict[str, Any] | None:
        return self._payment_session

    def payment_status_payload(self) -> dict[str, Any]:
        if self._payment_worker is not None and self._payment_worker.is_alive():
            return {"status": "waiting", "payment": self.payment_action}
        if self.outcome_status == "complete" and self.last_result is not None:
            return {"status": "complete", "result": self.last_result, "payment": self.payment_action}
        if self.outcome_status in {"payment_error", "reauthorize", "quota", "error"}:
            return {
                "status": self.outcome_status,
                "message": self.last_error,
                "payment": self.payment_action,
            }
        return {"status": "waiting", "payment": self.payment_action}

    def test_fixture_prompt(self) -> dict[str, Any]:
        """A one-decision historical fixture using only rows visible at as_of_date."""
        from .market_env import LocalMarket

        with self._lock:
            if self._payment_worker is not None and self._payment_worker.is_alive():
                raise TokenDanceError("A payment retry is still running")
        market = LocalMarket(self.project_root / "data" / "fixtures" / "AAPL.csv", symbol="AAPL")
        state = market.state()
        return {
            "task": "decide",
            "instruction": (
                "Choose target_position from [0.0, 0.5, 1.0]. This is a tool-free TokenDance "
                "call with no Memory or file access. Use only the supplied visible fixture "
                "history. Return one JSON object with target_position and a brief reason."
            ),
            "as_of_date": state["date"],
            "symbol": state["symbol"],
            "account": state,
            "visible_history": market.visible_history(),
            "memory_context": {},
        }


_INDEX = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Chronos · TokenDance workbench</title>
<style>
:root{color-scheme:light}*{box-sizing:border-box}body{margin:0;background:#f3f5f3;color:#17211b;font:16px/1.55 system-ui,sans-serif}
main{max-width:960px;margin:auto;padding:32px 20px 60px}h1{font-size:34px;line-height:1.1;margin:0 0 8px}h2{font-size:20px;margin:0 0 12px}
p{margin:8px 0 18px}.tag{font:700 12px/1.5 ui-monospace,monospace;letter-spacing:.1em;color:#39644d}
section{background:#fff;border:1px solid #d6e0d9;border-radius:14px;padding:22px;margin:18px 0}
button{border:0;border-radius:8px;background:#163e2b;color:#fff;padding:10px 18px;font-weight:650;cursor:pointer}
button:disabled{opacity:.45;cursor:not-allowed}button.alt{background:#e7efea;color:#163e2b}
input{max-width:100%;padding:10px;border:1px solid #b9cbbf;border-radius:8px}label{display:block;font-weight:650;margin-bottom:6px}
.row{display:flex;gap:10px;flex-wrap:wrap;align-items:center}.muted{color:#617267;font-size:14px}.hidden{display:none}
pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f5f8f5;padding:14px;border-radius:9px;max-height:360px;overflow:auto;font:13px/1.6 ui-monospace,monospace}
.pill{display:inline-block;border-radius:999px;padding:4px 10px;background:#e7efea;font-size:13px}#qr{max-width:260px;width:100%;background:white}
.grid{display:grid;grid-template-columns:1.1fr .9fr;gap:22px}@media(max-width:720px){.grid{grid-template-columns:1fr}}
.warn{border-left:4px solid #bf8740;padding-left:12px}img#qr{border:1px solid #d6e0d9;padding:8px}
</style></head><body><main>
<div class="tag">CHRONOS / TOKENDANCE INTEROP</div><h1>A model API, with a funded fallback.</h1>
<p>Authorize with PKCE, then run a real historical decision. The application keeps a newly authorized key
in process memory only. TokenDance is a model API balance account, separate from Chronos's simulated
trading portfolio.</p>
<p id="notice" class="warn hidden"></p>
<section><h2>1 · Connect with TokenDance</h2><p class="muted">The official authorization page asks you to confirm
creation of an API key. The app receives it through the localhost callback. No key is entered in this page.</p>
<div class="row"><button id="oauth">Connect TokenDance</button><span id="accountState" class="pill">checking…</span></div></section>
<section><h2>2 · Account &amp; attribution</h2><div id="account" class="muted">Connect to load balance.</div></section>
<section><h2>3 · A real historical decision</h2><p>Uses only the locally bundled AAPL fixture: 30 visible
close-price bars, one decision, no extra market lookup, and no model tools. A failed model invocation does not
silently switch here. Insufficient balance offers a recharge instead.</p>
<div class="row"><button id="run" disabled>Run historical fixture</button><button id="refresh" class="alt" disabled>Refresh balance &amp; usage</button></div>
<div id="result"></div></section>
<section id="paymentBox" class="hidden"><h2>4 · Recharge &amp; continue</h2><p class="muted">Enter a whole-yuan amount.
Nothing is charged until you scan the next screen with WeChat or Alipay. Only server-confirmed payment triggers
one automatic retry of the original request.</p>
<div class="row"><label for="amount">Recharge amount (yuan)</label><input id="amount" type="number" min="1" max="100000" step="1" value="10"><button id="createPayment">Create payment session</button></div>
<div id="payment" class="grid"><div><div id="payState" class="pill">—</div><p id="payMessage"></p><a id="alipay" class="hidden" href="#" target="_blank" rel="noopener"><button class="alt">Open Alipay in the app</button></a></div>
<div><img id="qr" class="hidden" alt="Payment QR code"> <p class="muted">QR content comes from TokenDance's payment session; it is not opened as a web link.</p></div></div></section>
<section id="usageBox" class="hidden"><h2>Recent usage</h2><pre id="usage"></pre></section>
<p class="muted">Offline tests cover OAuth state/PKCE, recovery headers, payment validation, pending polling and paid retry. Live account state and real model charges are separate evidence.</p>
</main><script>
const $=id=>document.getElementById(id);let pendingPrompt=null,lastPrompt=null;
function notice(text){$('notice').textContent=text;$('notice').classList.toggle('hidden',!text)}
async function api(path,opt){const r=await fetch(path,opt||{});const d=await r.json();if(!r.ok)throw new Error(d.error||('HTTP '+r.status));return d}
function reveal(id,on){$(id).classList.toggle('hidden',!on)}
async function refresh(accountOnly){try{const d=await api('/api/account');$('accountState').textContent='Connected · key in memory';
$('account').textContent='Balance '+d.balance_yuan.toFixed(6)+' CNY · Key: '+d.key.name+' · RPM '+d.key.effective_rpm+' · X-App-URL '+d.app_url;
$('run').disabled=false;$('refresh').disabled=false;if(accountOnly)return;const u=await api('/api/usage');
reveal('usage',true);$('usage').textContent=JSON.stringify(u,null,2)}catch(e){$('account').textContent=e.message;}}
refresh(true);
$('oauth').onclick=async()=>{try{const d=await api('/api/oauth/start',{method:'POST'});location.href=d.authorization_url}catch(e){notice(e.message)}};
$('refresh').onclick=()=>refresh(false);
$('run').onclick=async()=>{try{const p=await api('/api/fixture');pendingPrompt=p;lastPrompt=p;$('result').textContent='Calling TokenDance…';reveal('paymentBox',false);
const d=await api('/api/run',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({prompt:p})});
if(d.status==='top_up'){reveal('paymentBox',true);$('payState').textContent='Awaiting amount confirmation';return}
if(d.status==='reauthorize'){$('accountState').textContent='Reauthorization needed';notice('API key recovery action: reauthorize_api_key. Connect again.');return}
if(d.status==='quota'){notice('API key period quota exhausted. Wait for reset or authorize again.');return}
if(d.status==='error'){notice(d.message);return}$('result').textContent=JSON.stringify(d.result,null,2)}catch(e){notice(e.message)}};
$('createPayment').onclick=async()=>{const text=$('amount').value;if(!/^\d+$/.test(text)){notice('Use a whole-yuan amount.');return}
const amount=Number(text);$('createPayment').disabled=true;$('payState').textContent='Creating session…';try{const d=await api('/api/payment/confirm',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({amount})});
if($('qr').src)URL.revokeObjectURL($('qr').src);$('qr').src=URL.createObjectURL(new Blob([new Uint8Array(d.qr_png.data)],{type:'image/png'}));reveal('qr',true);
$('payState').textContent='Pending · '+d.payment.amount+' CNY';$('payMessage').textContent=d.payment.notice;
if(d.payment.alipay_url){$('alipay').href=d.payment.alipay_url;reveal('alipay',true)}
const poll=async()=>{const s=await api('/api/payment/status');$('payState').textContent=s.payment.status;
$('payMessage').textContent=s.payment.message||s.payment.notice||'';if(s.status==='payment_error'||s.status==='reauthorize'||s.status==='quota'){notice(s.message);$('createPayment').disabled=false;return}
if(s.payment.status==='pending'){setTimeout(poll,3000);return}$('createPayment').disabled=false;if(s.status==='complete'){$('result').textContent=JSON.stringify(s.result,null,2);$('payMessage').textContent='Paid; original request retried automatically.';pendingPrompt=null}}
poll();}catch(e){$('createPayment').disabled=false;$('payMessage').textContent=e.message}};
</script>
</body></html>"""


def make_handler(app: TokenPayWorkbench) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send(self, status: int, payload: Any, content_type: str = "application/json") -> None:
            body = (
                json.dumps(payload).encode("utf-8")
                if content_type == "application/json"
                else payload
            )
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(body)

        def _json_body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0"))
            if length > 200_000:
                raise ValueError("request body too large")
            value = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
            if not isinstance(value, dict):
                raise ValueError("JSON request body must be an object")
            return value

        def do_GET(self) -> None:
            parsed = urllib.parse.urlsplit(self.path)
            if parsed.path == "/":
                self._send(HTTPStatus.OK, _INDEX.encode("utf-8"), "text/html; charset=utf-8")
            elif parsed.path == "/api/account":
                self._send(HTTPStatus.OK, app.account())
            elif parsed.path == "/api/usage":
                self._send(HTTPStatus.OK, app.usage())
            elif parsed.path == "/api/fixture":
                self._send(HTTPStatus.OK, app.test_fixture_prompt())
            elif parsed.path == "/api/payment/status":
                self._send(HTTPStatus.OK, app.payment_status_payload())
            elif parsed.path == "/callback":
                cookie_state = None
                for part in self.headers.get("Cookie", "").split(";"):
                    name, _, value = part.strip().partition("=")
                    if name == "chronos_oauth_state":
                        cookie_state = value
                try:
                    app.finish_oauth(
                        dict(urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)),
                        cookie_state,
                    )
                except TokenDanceError as exc:
                    self._send(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                self.send_response(HTTPStatus.FOUND)
                self.send_header("Location", "/")
                self.send_header("Cache-Control", "no-store")
                self.send_header(
                    "Set-Cookie",
                    "chronos_oauth_state=; HttpOnly; SameSite=Lax; Path=/; Max-Age=0",
                )
                self.end_headers()
            else:
                self._send(HTTPStatus.NOT_FOUND, {"error": "not found"})

        def do_POST(self) -> None:
            parsed = urllib.parse.urlsplit(self.path)
            try:
                if parsed.path == "/api/oauth/start":
                    callback = f"http://127.0.0.1:{self.server.server_port}/callback"
                    authorization_url = app.start_oauth(callback)
                    state = app.pending_oauth_state() or ""
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Set-Cookie", f"chronos_oauth_state={state}; HttpOnly; SameSite=Lax; Path=/")
                    body = json.dumps({"authorization_url": authorization_url}).encode("utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                elif parsed.path == "/api/run":
                    body = self._json_body()
                    self._send(HTTPStatus.OK, app.run_prompt(str(body.get("prompt", ""))))
                elif parsed.path == "/api/payment/confirm":
                    body = self._json_body()
                    result = app.confirm_payment(body.get("amount"))
                    result["qr_png"] = (
                        {"data": list(app.client().payment_qr_png(app.payment_session))}
                        if app.payment_session
                        else None
                    )
                    result.pop("payment_url", None)
                    if isinstance(result.get("payment"), dict):
                        result["payment"].pop("payment_url", None)
                    self._send(HTTPStatus.OK, result)
                elif parsed.path == "/api/redeem":
                    body = self._json_body()
                    self._send(HTTPStatus.OK, app.redeem(str(body.get("code", ""))))
                else:
                    self._send(HTTPStatus.NOT_FOUND, {"error": "not found"})
            except (TokenDanceError, ValueError, json.JSONDecodeError) as exc:
                self._send(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except Exception:
                self._send(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "internal error"})

    return Handler


def run_server(project_root: Path, host: str = "127.0.0.1", port: int = 8765) -> int:
    if host not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError("TokenPay workbench only binds to a local loopback address")
    settings = tokenpay_settings(project_root)
    app = TokenPayWorkbench(
        api_key=settings.get("HACKFLOWS_TOKENDANCE_API_KEY") or None,
        project_root=project_root,
        app_url=settings.get("HACKFLOWS_TOKENDANCE_APP_URL") or DEFAULT_APP_URL,
        portal_url=settings.get("HACKFLOWS_TOKENDANCE_PORTAL_URL") or DEFAULT_PORTAL_URL,
        model=settings.get("HACKFLOWS_TOKENDANCE_MODEL") or "deepseek-v4.1-flash-1214",
    )
    server = ThreadingHTTPServer((host, port), make_handler(app))
    url = f"http://{host}:{server.server_port}/"
    print(f"Chronos TokenDance workbench: {url}")
    print("Local loopback only. OAuth keys stay in process memory; close this window to discard them.")
    try:
        webbrowser.open(url)
        server.serve_forever()
    except (KeyboardInterrupt, OSError):
        pass
    finally:
        server.server_close()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Chronos TokenDance local integration workbench")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    return run_server(Path(__file__).resolve().parents[1], args.host, args.port)


if __name__ == "__main__":
    raise SystemExit(main())
