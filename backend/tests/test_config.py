from __future__ import annotations

from app.agents import flow


def test_empty_model_falls_back_to_default(monkeypatch):
    monkeypatch.setenv("MODEL", "")
    assert flow.get_agent_model() == flow.DEFAULT_AGENT_MODEL


def test_model_from_env_is_used(monkeypatch):
    monkeypatch.setenv("MODEL", " gpt-test ")
    assert flow.get_agent_model() == "gpt-test"


def _capture_openai(monkeypatch, module):
    created = []
    monkeypatch.setattr(module, "OpenAI", lambda **kwargs: created.append(kwargs) or object())
    monkeypatch.setattr(module, "_client", None)
    return created


def test_tts_and_stt_use_their_own_endpoint(monkeypatch):
    from app.services import stt, tts

    monkeypatch.setenv("TTS_BASE_URL", "http://localhost:8020/v1")
    monkeypatch.setenv("TTS_API_KEY", "local")
    monkeypatch.setenv("STT_BASE_URL", "http://localhost:8020/v1")
    monkeypatch.delenv("STT_API_KEY", raising=False)
    tts_created = _capture_openai(monkeypatch, tts)
    stt_created = _capture_openai(monkeypatch, stt)

    tts._get_client()
    stt.get_stt_client()

    assert tts_created == [{"base_url": "http://localhost:8020/v1", "api_key": "local"}]
    # Unset key falls back to the SDK default (OPENAI_API_KEY)
    assert stt_created == [{"base_url": "http://localhost:8020/v1", "api_key": None}]


def test_audio_endpoints_default_to_openai_settings(monkeypatch):
    from app.services import stt, tts

    for name in ("TTS_BASE_URL", "TTS_API_KEY", "STT_BASE_URL", "STT_API_KEY"):
        monkeypatch.setenv(name, "")
    tts_created = _capture_openai(monkeypatch, tts)
    stt_created = _capture_openai(monkeypatch, stt)

    tts._get_client()
    stt.get_stt_client()

    assert tts_created == stt_created == [{"base_url": None, "api_key": None}]


def _fake_speech(monkeypatch):
    from types import SimpleNamespace

    from app.services import tts

    calls = []

    def create(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(iter_bytes=lambda: [b"audio"])

    client = SimpleNamespace(audio=SimpleNamespace(speech=SimpleNamespace(create=create)))
    monkeypatch.setattr(tts, "_get_client", lambda: client)
    tts._cache.clear()
    return tts, calls


def test_tts_instructions_default_and_off(monkeypatch):
    tts, calls = _fake_speech(monkeypatch)

    monkeypatch.setenv("TTS_INSTRUCTIONS", "")
    tts.synthesize_speech("Hallo", "mp3")
    assert calls[-1]["instructions"] == tts.DEFAULT_TTS_INSTRUCTIONS

    monkeypatch.setenv("TTS_INSTRUCTIONS", "off")
    tts.synthesize_speech("Hallo", "mp3")
    assert "instructions" not in calls[-1]
