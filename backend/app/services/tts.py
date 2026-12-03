"""Text-to-Speech synthesis with in-memory LRU caching.

Latency optimizations:
- Module-level OpenAI client (reuses HTTP connection pool)
- LRU cache keyed by (text, voice, format) — repeated phrases such as the
  welcome message are served instantly without an API round trip
"""

from __future__ import annotations

import logging
import os
import threading
from collections import OrderedDict

from openai import OpenAI

logger = logging.getLogger(__name__)

_CACHE_MAX_ENTRIES = 64

_client: OpenAI | None = None
_client_lock = threading.Lock()

_cache: OrderedDict[tuple[str, str, str, str, str], bytes] = OrderedDict()
_cache_lock = threading.Lock()


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        with _client_lock:
            if _client is None:
                # TTS_BASE_URL / TTS_API_KEY: any OpenAI-compatible speech server
                # (e.g. a local Piper server); unset = regular OpenAI settings.
                _client = OpenAI(
                    base_url=(os.getenv("TTS_BASE_URL") or "").strip() or None,
                    api_key=(os.getenv("TTS_API_KEY") or "").strip() or None,
                )
    return _client


DEFAULT_TTS_MODEL = "gpt-4o-mini-tts"
DEFAULT_TTS_VOICE = "marin"
DEFAULT_TTS_INSTRUCTIONS = (
    "Sprich natürliches, warmes Hochdeutsch in ruhigem, freundlichem Tempo, "
    "wie eine freundliche, professionelle Terminassistentin eines Küchenstudios. "
    "Mach kurze natürliche Pausen und sprich Zahlen, Preise und Uhrzeiten deutlich aus."
)


def tts_settings() -> tuple[str, str, str]:
    """(model, voice, instructions). Empty values fall back to the defaults, so an
    empty TTS_INSTRUCTIONS line never silently drops the German speaking style.
    TTS_INSTRUCTIONS=off sends none (many local speech servers reject the field)."""
    model = (os.getenv("TTS_MODEL") or "").strip() or DEFAULT_TTS_MODEL
    # OpenAI voice IDs are lowercase; normalize values such as "Marin" so
    # configuration capitalization cannot make speech synthesis fail.
    voice = (os.getenv("TTS_VOICE") or "").strip().lower() or DEFAULT_TTS_VOICE
    instructions = (os.getenv("TTS_INSTRUCTIONS") or "").strip() or DEFAULT_TTS_INSTRUCTIONS
    if instructions.lower() == "off":
        instructions = ""
    return model, voice, instructions


def synthesize_speech(text: str, response_format: str = "pcm") -> bytes:
    """Synthesize speech (blocking). Returns raw audio bytes.

    response_format: "pcm" (24 kHz 16-bit mono, for LiveAvatar) or "mp3".
    """
    model, voice, instructions = tts_settings()
    key = (text, model, voice, instructions, response_format)

    with _cache_lock:
        cached = _cache.get(key)
        if cached is not None:
            _cache.move_to_end(key)
            return cached

    kwargs: dict = {}
    if instructions:
        kwargs["instructions"] = instructions
    response = _get_client().audio.speech.create(
        model=model,
        voice=voice,
        input=text,
        response_format=response_format,
        **kwargs,
    )
    audio_bytes = b"".join(response.iter_bytes())

    with _cache_lock:
        _cache[key] = audio_bytes
        while len(_cache) > _CACHE_MAX_ENTRIES:
            _cache.popitem(last=False)

    return audio_bytes
