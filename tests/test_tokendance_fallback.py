from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src.agent_runtime import AgentResult, MockAgent, PiAgent
from src.experiment import Experiment
from src.tokenpay import (
    FallbackAgent,
    TokenDanceError,
    TokenDanceProvider,
    should_failover,
)


class FakeResponse:
    def __init__(self, payload: dict) -> None:
        self.body = json.dumps(payload, ensure_ascii=False).encode("utf-8")

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self) -> bytes:
        return self.body


def reply(content: str) -> FakeResponse:
    return FakeResponse({"choices": [{"message": {"role": "assistant", "content": content}}]})


def provider(opener, key: str = "unit-test-placeholder") -> TokenDanceProvider:
    return TokenDanceProvider(
        api_key=key,
        model="placeholder-model",
        app_url="app://chronos-test",
        opener=opener,
    )


class TokenDanceFallbackTests(unittest.TestCase):
    def test_absent_credentials_returns_no_provider(self) -> None:
        self.assertIsNone(TokenDanceProvider.from_env({}))
        self.assertIsNone(
            TokenDanceProvider.from_env({"HACKFLOWS_TOKENDANCE_API_KEY": "placeholder"})
        )

    def test_environment_and_defaults_build_provider(self) -> None:
        selected = TokenDanceProvider.from_env(
            {
                "HACKFLOWS_TOKENDANCE_API_KEY": "placeholder",
                "HACKFLOWS_TOKENDANCE_MODEL": "model-id",
            }
        )
        self.assertIsNotNone(selected)
        assert selected is not None
        self.assertEqual(selected.model, "model-id")
        self.assertEqual(selected.base_url, "https://tokendance.space/gateway/v1")

    def test_request_uses_official_path_headers_and_selected_model(self) -> None:
        calls = []

        def opener(request, timeout):
            calls.append((request, timeout))
            return reply('```json\n{"target_position": 0.5, "reason": "历史数据不足"}\n```')

        result = provider(opener).decide('{"task":"decide"}')
        self.assertEqual(result.exit_code, 0)
        self.assertEqual(result.backend, "tokendance")
        self.assertEqual(result.model, "placeholder-model")
        self.assertEqual(result.parsed["target_position"], 0.5)
        request = calls[0][0]
        payload = json.loads(request.data.decode("utf-8"))
        self.assertEqual(request.full_url, "https://tokendance.space/gateway/v1/chat/completions")
        self.assertEqual(request.get_header("Authorization"), "Bearer unit-test-placeholder")
        self.assertEqual(request.get_header("X-app-url"), "app://chronos-test")
        self.assertEqual(payload["model"], "placeholder-model")
        self.assertEqual(payload["messages"][0]["role"], "system")

    def test_primary_success_does_not_call_fallback(self) -> None:
        def opener(request, timeout):
            self.fail("fallback must not run after primary success")

        primary = MockAgent()
        result = FallbackAgent(primary, provider(opener)).decide('{"visible_history":[]}')
        self.assertEqual(result.backend, "mock")

    def test_transient_primary_failure_uses_fallback_and_labels_result(self) -> None:
        primary = MockAgent()
        primary.decide = lambda prompt: AgentResult(
            "pi", "Error: 503 Service Unavailable", {}, ["pi"], 1
        )
        result = FallbackAgent(primary, provider(lambda request, timeout: reply('{"target_position":0,"reason":"保守"}'))).decide("{}")
        self.assertEqual(result.backend, "tokendance")
        self.assertEqual(result.model, "placeholder-model")
        self.assertEqual(result.parsed["target_position"], 0)

    def test_invalid_model_output_does_not_trigger_fallback(self) -> None:
        self.assertFalse(should_failover(AgentResult("pi", "not json", {}, [], 0)))
        self.assertFalse(should_failover(AgentResult("pi", "401 unauthorized", {}, [], 1)))
        self.assertTrue(should_failover(AgentResult("pi", "HTTP 429 rate limit", {}, [], 1)))

    def test_timeouts_switch_but_programming_errors_propagate(self) -> None:
        class Raising:
            name = "pi"

            def __init__(self, error: Exception) -> None:
                self.error = error

            def decide(self, prompt):
                raise self.error

            def dream(self, prompt):
                raise AssertionError

        good = provider(lambda request, timeout: reply('{"target_position":0,"reason":"备用"}'))
        result = FallbackAgent(Raising(TimeoutError("slow")), good).decide("{}")
        self.assertEqual(result.backend, "tokendance")
        with self.assertRaises(ValueError):
            FallbackAgent(Raising(ValueError("bad")), good).decide("{}")

    def test_both_failures_are_safe_and_never_expose_key(self) -> None:
        secret = "unit-test-secret-never-log"

        def opener(request, timeout):
            raise OSError("network unreachable")

        primary = MockAgent()
        primary.decide = lambda prompt: AgentResult("pi", "connection reset", {}, ["pi"], 1)
        result = FallbackAgent(primary, provider(opener, key=secret)).decide("{}")
        self.assertEqual(result.backend, "pi")
        self.assertEqual(result.exit_code, 1)
        self.assertIn("fallback unavailable", result.raw_output)
        self.assertNotIn(secret, result.raw_output)

    def test_dream_never_uses_stateless_provider(self) -> None:
        def opener(request, timeout):
            self.fail("fallback must not execute Dream")

        fallback = provider(opener)
        with self.assertRaises(TokenDanceError):
            fallback.dream("{}")

    def test_unconfigured_provider_keeps_existing_agent_selection(self) -> None:
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder)
            (project / "config").mkdir()
            experiment = Experiment(
                run_dir=project / "run",
                csv_path=root / "data" / "fixtures" / "AAPL.csv",
                symbol="AAPL",
                agent=PiAgent(project_root=project, cwd=project),
                project_root=project,
                use_builtin_mock=True,
                dream_mode="off",
            )
            with mock.patch.dict(os.environ, {}, clear=True):
                self.assertIsInstance(
                    experiment._prepare_trading_agent(project / "session", project / "session"),
                    PiAgent,
                )

    def test_failed_primary_fallback_publishes_actual_backend_model_and_reason(self) -> None:
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder)
            (project / "config").mkdir()
            primary = PiAgent(project_root=project, cwd=project, model="default-model")
            fake = provider(
                lambda request, timeout: reply('{"target_position": 0.5, "reason": "备用判断"}')
            )
            experiment = Experiment(
                run_dir=project / "run",
                csv_path=root / "data" / "fixtures" / "AAPL.csv",
                symbol="AAPL",
                agent=primary,
                project_root=project,
                dream_every=0,
                decision_count=1,
                dream_mode="off",
            )
            experiment.tokenpay_provider = fake
            with mock.patch.object(
                PiAgent,
                "decide",
                return_value=AgentResult(
                    "pi", "HTTP 503 Service Unavailable", {}, ["pi"], 1, model="default-model"
                ),
            ):
                summary = experiment.run()
            self.assertEqual(summary["backends"], ["tokendance"])
            self.assertEqual(summary["decisions"], 1)
            episode = json.loads((project / "run" / "episodes.jsonl").read_text(encoding="utf-8"))
            self.assertEqual(episode["backend"], "tokendance")
            self.assertEqual(episode["requested_backend"], "pi")
            self.assertEqual(episode["decision"]["target_position"], 0.5)
            self.assertIn("primary provider call failed", episode["fallback_reason"])
            session = project / episode["session_dir"]
            self.assertFalse((session / "pi-events.jsonl").exists())
            meta = json.loads((session / "meta.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["backend"], "tokendance")
            self.assertEqual(meta["actual_model"], "placeholder-model")
            self.assertEqual(meta["requested_backend"], "pi")
            self.assertIn("primary provider call failed", meta["fallback_reason"])
            raw = [json.loads(line) for line in (session / "raw.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(raw), 3)
            self.assertEqual(raw[0]["type"], "message")
            self.assertEqual(raw[0]["message"]["role"], "user")
            self.assertEqual(raw[1]["type"], "message")
            self.assertEqual(raw[1]["message"]["role"], "assistant")
            self.assertIn("备用判断", raw[1]["message"]["content"][0]["text"])
            self.assertEqual(raw[2]["type"], "custom")
            self.assertEqual(raw[2]["customType"], "program.execution_result")
            self.assertEqual(raw[2]["data"]["actual_decision_backend"], "tokendance")
            self.assertEqual(raw[2]["data"]["fallback_reason"], "primary provider call failed")
            transcript = (session / "transcript.txt").read_text(encoding="utf-8")
            self.assertIn("NOTE ABOUT THIS FILE: Optional stateless TokenDance fallback", transcript)
            self.assertIn("model placeholder-model", transcript)
            self.assertIn("agent historical-market-tokendance", transcript.splitlines()[0])
            self.assertIn("备用判断", transcript)


if __name__ == "__main__":
    unittest.main()
