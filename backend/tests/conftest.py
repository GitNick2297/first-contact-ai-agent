from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Callable

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import routes
from app.services import email as email_service
from app.services import ratelimit, studio_notify
from app.services.session import SessionManager

# Every variable that could make a test talk to a real service.
_EXTERNAL_ENV = (
    "OPENAI_API_KEY",
    "CAL_API_KEY",
    "HEYGEN_API_KEY",
    "SUPABASE_URL",
    "SUPABASE_SERVICE_KEY",
    "EMAIL_PROVIDER",
    "RESEND_API_KEY",
    "EMAIL_FROM",
    "STUDIO_NOTIFY_EMAIL",
    "STUDIO_NOTIFY_ENABLED",
)


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch, tmp_path):
    # Any local-disk fallback writes into tmp, never into real customer data.
    monkeypatch.setenv("STORAGE_PATH", str(tmp_path / "requests"))
    for name in _EXTERNAL_ENV:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("RESEND_API_KEY", "re_test_key")
    monkeypatch.setenv("EMAIL_FROM", "Clara <onboarding@resend.dev>")
    monkeypatch.setenv("STUDIO_NOTIFY_EMAIL", "studio@example.com")
    # No real waiting between mail retries, and a clean retry queue per test
    monkeypatch.setattr(studio_notify, "RETRY_DELAYS", (0.0,))
    # Rate limiting has its own tests; keep it out of the others
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "false")
    monkeypatch.delenv("RATE_LIMIT_TRUST_PROXY", raising=False)
    ratelimit.limiter.reset()
    studio_notify._pending.clear()


@pytest.fixture
def sessions(monkeypatch) -> SessionManager:
    manager = SessionManager()
    monkeypatch.setattr(routes, "session_manager", manager)
    return manager


@dataclass
class FakeStorage:
    saved: dict[str, str] = field(default_factory=dict)

    def save(self, filename: str, content: str) -> str:
        self.saved[filename] = content
        return f"/fake/{filename}"


@pytest.fixture
def storage(monkeypatch) -> FakeStorage:
    fake = FakeStorage()
    monkeypatch.setattr(routes, "get_storage", lambda: fake)
    return fake


class _FakeSummaryState:
    summary_text = "Kunde wünscht eine moderne Küche."
    open_questions = ["Gasanschluss vorhanden?"]
    recommended_topics = ["Kochinsel"]


@pytest.fixture
def summary_runs(monkeypatch) -> list[dict]:
    runs: list[dict] = []

    class FakeSummaryFlow:
        def __init__(self) -> None:
            self.state = _FakeSummaryState()

        def kickoff(self, inputs: dict) -> None:
            runs.append(inputs)

    monkeypatch.setattr(routes, "SummaryFlow", FakeSummaryFlow)
    return runs


@dataclass
class ProviderMock:
    """Records requests to the e-mail provider and answers via `handler`."""

    requests: list[httpx.Request] = field(default_factory=list)
    handler: Callable[[httpx.Request], httpx.Response] | None = None

    def json_bodies(self) -> list[dict]:
        return [json.loads(r.content) for r in self.requests]


@pytest.fixture
def provider(monkeypatch) -> ProviderMock:
    mock = ProviderMock(
        handler=lambda request: httpx.Response(200, json={"id": "msg_123"})
    )

    def transport_handler(request: httpx.Request) -> httpx.Response:
        mock.requests.append(request)
        assert mock.handler is not None
        return mock.handler(request)

    real_client = httpx.Client

    def client_factory(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(transport_handler)
        return real_client(*args, **kwargs)

    monkeypatch.setattr(email_service.httpx, "Client", client_factory)
    return mock


@pytest.fixture
def client(sessions, storage, summary_runs, provider) -> TestClient:
    # Router only: app.main would load the real .env and pre-warm OpenAI TTS.
    app = FastAPI()
    app.include_router(routes.router)
    return TestClient(app)
