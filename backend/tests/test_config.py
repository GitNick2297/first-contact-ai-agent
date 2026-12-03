from __future__ import annotations

from app.agents import flow


def test_empty_model_falls_back_to_default(monkeypatch):
    monkeypatch.setenv("MODEL", "")
    assert flow.get_agent_model() == flow.DEFAULT_AGENT_MODEL


def test_model_from_env_is_used(monkeypatch):
    monkeypatch.setenv("MODEL", " gpt-test ")
    assert flow.get_agent_model() == "gpt-test"
