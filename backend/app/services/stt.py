"""Speech-to-text client.

Uses the OpenAI SDK, so any OpenAI-compatible transcription server works
(e.g. a local faster-whisper server). STT_BASE_URL / STT_API_KEY point it at
such a server; when unset, the regular OpenAI settings (OPENAI_BASE_URL /
OPENAI_API_KEY) apply.
"""

from __future__ import annotations

import os
import threading

from openai import OpenAI

DEFAULT_STT_MODEL = "gpt-4o-transcribe"
DEFAULT_STT_LANGUAGE = "de"

_client: OpenAI | None = None
_client_lock = threading.Lock()


def get_stt_client() -> OpenAI:
    global _client
    if _client is None:
        with _client_lock:
            if _client is None:
                _client = OpenAI(
                    base_url=(os.getenv("STT_BASE_URL") or "").strip() or None,
                    api_key=(os.getenv("STT_API_KEY") or "").strip() or None,
                )
    return _client


def stt_settings() -> tuple[str, str]:
    """(model, language). Empty values fall back to the defaults."""
    model = (os.getenv("STT_MODEL") or "").strip() or DEFAULT_STT_MODEL
    language = (os.getenv("STT_LANGUAGE") or "").strip().lower() or DEFAULT_STT_LANGUAGE
    return model, language
