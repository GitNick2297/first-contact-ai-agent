from __future__ import annotations

import asyncio
import logging
import os

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

load_dotenv()

# CrewAI sends telemetry by default; customer data must not leave via it.
# Set before crewai is imported (via app.api.routes); env can still override.
os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")
os.environ.setdefault("CREWAI_TRACING_ENABLED", "false")

from app import texts  # noqa: E402

logging.basicConfig(level=logging.INFO)

_background_tasks: set[asyncio.Task] = set()


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except ValueError:
        logging.getLogger(__name__).warning(
            "%s is not a number – using default %s", name, default
        )
        return default


app = FastAPI(
    title="First Contact AI Agent API",
    version="1.0.0",
    description="Backend for the AI-powered kitchen studio consultation chatbot",
)


@app.middleware("http")
async def reject_oversized_uploads(request: Request, call_next):
    """Refuse too-large audio uploads before the body is read (memory/disk).

    Registered before CORSMiddleware so CORS stays the outer layer and the
    browser can read the German 413 message.
    """
    if request.url.path.endswith("/transcribe"):
        limit = int(_env_float("MAX_AUDIO_BYTES", 5 * 1024 * 1024))
        try:
            length = int(request.headers.get("content-length") or 0)
        except ValueError:
            length = 0
        # Multipart overhead is small; allow a little headroom over the file limit
        if length > limit + 64 * 1024:
            return JSONResponse(status_code=413, content={"detail": texts.ERR_AUDIO_TOO_LARGE})
    return await call_next(request)


app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:3000").split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

from app.api.routes import router  # noqa: E402

app.include_router(router)


@app.on_event("startup")
async def check_production_config():
    """Loud log lines for settings that silently break the go-live setup."""
    from app.services.studio_notify import warn_if_mail_is_unsafe

    log = logging.getLogger(__name__)
    warn_if_mail_is_unsafe()
    on_railway = any(key.startswith("RAILWAY_") for key in os.environ)
    if on_railway and (os.getenv("RATE_LIMIT_TRUST_PROXY") or "").strip().lower() != "true":
        log.warning(
            "Running on Railway without RATE_LIMIT_TRUST_PROXY=true – all visitors "
            "share one rate-limit bucket (proxy address)"
        )


@app.on_event("startup")
async def prewarm_tts_cache():
    """Synthesize the static welcome message once at startup so the first
    session gets its audio instantly from the cache."""
    from app.services.tts import synthesize_speech

    async def _warm():
        try:
            await asyncio.to_thread(synthesize_speech, texts.WELCOME_MESSAGE_VOICE, "pcm")
            # Phones get the shorter welcome (no notes panel) – warm that one too
            await asyncio.to_thread(synthesize_speech, texts.WELCOME_MESSAGE_VOICE_COMPACT, "pcm")
            logging.getLogger(__name__).info("TTS cache pre-warmed (welcome message)")
        except Exception as e:
            logging.getLogger(__name__).warning("TTS pre-warm failed: %s", e)

    asyncio.create_task(_warm())


@app.on_event("startup")
async def start_auto_submit_sweeper():
    """Periodically submit booked sessions the customer never submitted."""
    from app.api.routes import auto_submit_idle_sessions
    from app.services.studio_notify import retry_pending_mails

    log = logging.getLogger(__name__)
    idle_seconds = int(_env_float("AUTO_SUBMIT_IDLE_MINUTES", 30) * 60)
    interval = max(5.0, _env_float("AUTO_SUBMIT_CHECK_SECONDS", 60))
    auto_submit = idle_seconds > 0
    if not auto_submit:
        # The sweeper still runs: queued studio e-mails need their retries.
        log.info("Auto-submit disabled")

    ttl = int(_env_float("CHAT_SESSION_TTL_SECONDS", 7200))
    if auto_submit and 0 < ttl <= idle_seconds + interval:
        log.warning(
            "AUTO_SUBMIT_IDLE_MINUTES (%ss) + check interval exceeds "
            "CHAT_SESSION_TTL_SECONDS (%ss) – sessions expire before auto-submit",
            idle_seconds,
            ttl,
        )

    async def _sweep():
        while True:
            await asyncio.sleep(interval)
            if auto_submit:
                try:
                    await auto_submit_idle_sessions(idle_seconds)
                except Exception:
                    log.exception("Auto-submit sweep failed")
            try:
                await asyncio.to_thread(retry_pending_mails)
            except Exception:
                log.exception("Studio e-mail retry sweep failed")

    # Keep a reference so the task is not garbage-collected mid-run.
    task = asyncio.create_task(_sweep())
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)


@app.on_event("shutdown")
async def stop_background_tasks():
    for task in list(_background_tasks):
        task.cancel()


@app.get("/health")
async def health():
    return {"status": "ok"}
