from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import time
from dataclasses import dataclass

from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.agents.flow import (
    BotTurn,
    SentenceChunker,
    SummaryFlow,
    compute_progress,
    detect_guided_inputs,
    extract_collected_data,
    generate_bot_response,
    generate_nudge_response,
    get_openai_client,
    is_ready_to_submit,
    stream_bot_response,
)
from app.models.schemas import (
    BookedAppointment,
    BookSlotRequest,
    BookSlotResponse,
    ChatMessageRequest,
    ChatMessageResponse,
    CollectedData,
    MessageRole,
    NewSessionRequest,
    NewSessionResponse,
    NudgeRequest,
    NudgeResponse,
    Session,
    SessionDetailResponse,
    SessionStatus,
    SlotsResponse,
    SubmitRequest,
    SubmitResponse,
)
from app import texts
from app.services import calcom
from app.services.markdown import generate_filename, generate_markdown_summary
from app.services.ratelimit import rate_limit
from app.services.session import session_manager
from app.services.storage import LocalFileStorage, get_storage
from app.services.studio_notify import notify_studio
from app.services.tts import synthesize_speech

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/chat", tags=["chat"])

_ALLOWED_TTS_FORMATS = {"pcm", "mp3"}


async def _synthesize_or_none(text: str, tts_format: str | None) -> str | None:
    """Generate base64 TTS audio; never fail the request because of TTS."""
    if not tts_format or tts_format not in _ALLOWED_TTS_FORMATS:
        return None
    try:
        audio_bytes = await asyncio.to_thread(synthesize_speech, text, tts_format)
        return base64.b64encode(audio_bytes).decode("ascii")
    except Exception as e:
        logger.error("Inline TTS failed: %s", e)
        return None


@dataclass
class _TurnContext:
    """Session state captured before the assistant answers a user message."""

    session: Session
    history: list[dict]
    existing_data: dict
    previous_email: str
    previous_booking: BookedAppointment | None


def _require_open(session: Session) -> None:
    """Reject changes once the summary is (being) produced — they'd never reach the studio."""
    if session.status != SessionStatus.ACTIVE:
        raise HTTPException(status_code=400, detail=texts.ERR_SESSION_CLOSED)
    if session_manager.is_submitting(session.id):
        raise HTTPException(status_code=409, detail=texts.ERR_SUBMIT_RUNNING)


def _env_int(name: str, default: int) -> int:
    try:
        return int((os.getenv(name) or "").strip() or default)
    except ValueError:
        return default


def _require_media_session(session_id: str | None) -> None:
    """TTS and STT cost money per call: only for an existing chat session."""
    if not session_id or not session_manager.get_session(session_id):
        raise HTTPException(status_code=403, detail=texts.ERR_SESSION_REQUIRED)


def _welcome_for(mode: str | None, compact: bool = False) -> str:
    if mode == "text":
        return texts.WELCOME_MESSAGE_TEXT_COMPACT if compact else texts.WELCOME_MESSAGE_TEXT
    return texts.WELCOME_MESSAGE_VOICE_COMPACT if compact else texts.WELCOME_MESSAGE_VOICE


@router.post(
    "/new-session",
    response_model=NewSessionResponse,
    dependencies=[Depends(rate_limit("new_session", "5/minute,100/day"))],
)
async def create_new_session(request: NewSessionRequest | None = None):
    welcome = (
        _welcome_for(request.mode, request.compact) if request else _welcome_for(None)
    )

    session = session_manager.create_session()
    session_manager.add_message(session.id, MessageRole.ASSISTANT, welcome)

    # Welcome audio is served from the TTS cache after the first call
    audio_b64 = await _synthesize_or_none(
        welcome, request.tts_format if request else None
    )

    return NewSessionResponse(
        session_id=session.id,
        welcome_message=welcome,
        audio_b64=audio_b64,
    )


def _prepare_turn(request: ChatMessageRequest) -> _TurnContext:
    """Validate the message and record the user turn (shared by both message routes)."""
    session = session_manager.get_session(request.session_id)
    if not session:
        raise HTTPException(status_code=404, detail=texts.ERR_SESSION_NOT_FOUND)

    _require_open(session)

    if len(request.message) > _env_int("MAX_MESSAGE_CHARS", 2000):
        raise HTTPException(status_code=413, detail=texts.ERR_MESSAGE_TOO_LONG)
    user_turns = sum(1 for m in session.messages if m.role == MessageRole.USER)
    if user_turns >= _env_int("MAX_MESSAGES_PER_SESSION", 60):
        raise HTTPException(status_code=429, detail=texts.ERR_TOO_MANY_MESSAGES)

    session_manager.add_message(request.session_id, MessageRole.USER, request.message)
    history = session_manager.get_conversation_history(request.session_id)
    return _TurnContext(
        session=session,
        history=history[:-1],
        existing_data=session.collected_data.model_dump(exclude_none=True),
        previous_email=(session.collected_data.contact_email or "").strip().lower(),
        previous_booking=session.collected_data.booking,
    )


async def _apply_turn(
    ctx: _TurnContext,
    turn: BotTurn,
    merged_data: dict,
) -> tuple[CollectedData, str | None]:
    """Merge extraction + booking into the collected data.

    Returns the updated data and an optional sentence that must be appended to
    Clara's reply (outcome of an e-mail-change rebook).
    """
    try:
        updated_data = CollectedData(**merged_data)
    except Exception:
        updated_data = ctx.session.collected_data.model_copy()

    if turn.booking:
        updated_data.booking = _to_booked_appointment(
            turn.booking, updated_data.contact_email
        )
    elif ctx.previous_booking and not updated_data.booking:
        # Extraction must never wipe a confirmed Cal.com reservation.
        updated_data.booking = ctx.previous_booking

    # If the customer changes their e-mail after booking, re-issue the Cal.com
    # reservation so a fresh confirmation goes to the new address.
    new_email = (updated_data.contact_email or "").strip()
    booking = updated_data.booking
    if (
        booking
        and booking.uid
        and booking.start
        and new_email
        and new_email.lower() != ctx.previous_email
        and new_email.lower() != (booking.attendee_email or "").strip().lower()
    ):
        try:
            raw = await asyncio.to_thread(
                calcom.rebook_with_email,
                booking.uid,
                booking.start,
                (updated_data.name or texts.FALLBACK_CUSTOMER_NAME).strip(),
                new_email,
            )
            updated_data.booking = _to_booked_appointment(raw, new_email)
            return updated_data, texts.rebook_done(new_email)
        except calcom.CalComError as e:
            logger.error("Email-change rebook failed: %s", e)
            return updated_data, texts.rebook_failed(new_email)

    return updated_data, None


def _commit_turn(
    session_id: str,
    bot_response: str,
    updated_data: CollectedData,
    current_topic: str | None,
    audio_b64: str | None = None,
) -> ChatMessageResponse:
    session_manager.add_message(session_id, MessageRole.ASSISTANT, bot_response)
    session_manager.update_collected_data(session_id, updated_data)
    progress = compute_progress(updated_data)
    session_manager.update_progress(session_id, progress)

    ready = is_ready_to_submit(updated_data)
    guided = None
    if not ready:
        guided = detect_guided_inputs(bot_response, current_topic, updated_data)

    return ChatMessageResponse(
        response=bot_response,
        progress=progress,
        collected_data=updated_data,
        guided_inputs=guided,
        phase="review" if ready else "conversation",
        audio_b64=audio_b64,
    )


def _ms(since: float) -> int:
    return round((time.perf_counter() - since) * 1000)


@router.post(
    "/message",
    response_model=ChatMessageResponse,
    dependencies=[Depends(rate_limit("message", "20/minute"))],
)
async def send_message(request: ChatMessageRequest):
    t0 = time.perf_counter()
    ctx = _prepare_turn(request)

    # Step 1: generate the assistant reply (the only latency the user must wait for).
    # The agent may book a Cal.com slot on the way — that comes back on the turn.
    try:
        turn = await asyncio.to_thread(
            generate_bot_response, request.message, ctx.history, ctx.existing_data
        )
    except Exception:
        # Drop the unanswered user turn so a retry doesn't duplicate it.
        session_manager.remove_last_message(request.session_id, MessageRole.USER)
        raise
    bot_response = turn.text
    t_reply = _ms(t0)

    # Step 2: data extraction and TTS run CONCURRENTLY — the TTS round trip
    # is hidden behind the extraction call instead of adding to total latency.
    extraction_task = asyncio.to_thread(
        extract_collected_data, request.message, bot_response, ctx.history, ctx.existing_data
    )
    tts_task = _synthesize_or_none(bot_response, request.tts_format)
    (merged_data, current_topic), audio_b64 = await asyncio.gather(
        extraction_task, tts_task
    )

    updated_data, addition = await _apply_turn(ctx, turn, merged_data)
    if addition:
        bot_response = f"{bot_response.rstrip()} {addition}"
        # Original TTS was generated before the amendment — refresh it.
        audio_b64 = await _synthesize_or_none(bot_response, request.tts_format)

    logger.info(
        "Timing /message: reply=%dms total=%dms chars=%d tts=%s",
        t_reply, _ms(t0), len(bot_response), bool(audio_b64),
    )
    return _commit_turn(
        request.session_id, bot_response, updated_data, current_topic, audio_b64
    )


def _ndjson(event: dict) -> bytes:
    return (json.dumps(event, ensure_ascii=False) + "\n").encode("utf-8")


# Strong references so running stream turns are not garbage-collected
_STREAM_TURNS: set[asyncio.Task] = set()


@router.post(
    "/message-stream",
    dependencies=[Depends(rate_limit("message", "20/minute"))],
)
async def send_message_stream(request: ChatMessageRequest):
    """Like /message, but streams Clara's reply sentence by sentence (NDJSON).

    Events, one JSON object per line:
      {"type": "sentence", "text": str, "audio_b64": str | null}  (in order)
      {"type": "done", ...ChatMessageResponse fields}
      {"type": "error", "status": int, "detail": str}
    Each sentence is sent as soon as its speech is ready, so the avatar starts
    talking while the rest of the reply, its speech and the data extraction
    are still being produced.

    The turn itself runs in its own task, decoupled from the HTTP response: if
    the customer disconnects mid-reply, the turn still completes and commits
    (an agent booking or rebook must never get lost) — only speech is skipped.
    """
    t0 = time.perf_counter()
    # Validation errors (404/400/409/413/429) still come back as plain HTTP errors.
    ctx = _prepare_turn(request)
    out: asyncio.Queue[bytes | None] = asyncio.Queue()
    client_gone = asyncio.Event()

    task = asyncio.create_task(_run_stream_turn(request, ctx, out, client_gone, t0))
    _STREAM_TURNS.add(task)
    task.add_done_callback(_STREAM_TURNS.discard)

    async def events():
        try:
            while True:
                item = await out.get()
                if item is None:
                    return
                yield item
        finally:
            client_gone.set()

    return StreamingResponse(
        events(),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def _run_stream_turn(
    request: ChatMessageRequest,
    ctx: _TurnContext,
    out: asyncio.Queue[bytes | None],
    client_gone: asyncio.Event,
    t0: float,
) -> None:
    loop = asyncio.get_running_loop()
    deltas: asyncio.Queue[str | None] = asyncio.Queue()

    def on_delta(delta: str) -> None:
        loop.call_soon_threadsafe(deltas.put_nowait, delta)

    async def run_reply() -> BotTurn:
        try:
            return await asyncio.to_thread(
                stream_bot_response,
                request.message,
                ctx.history,
                ctx.existing_data,
                on_delta,
            )
        finally:
            deltas.put_nowait(None)

    tts_tasks: list[tuple[str, asyncio.Task]] = []
    sent = 0
    committed = False
    timings: dict[str, int] = {}

    def emit(event: dict) -> None:
        if not client_gone.is_set():
            out.put_nowait(_ndjson(event))

    def schedule(sentence: str) -> None:
        # Nobody listens any more: don't pay for speech
        tts_format = None if client_gone.is_set() else request.tts_format
        tts_tasks.append(
            (sentence, asyncio.create_task(_synthesize_or_none(sentence, tts_format)))
        )

    async def send_sentences(wait: bool) -> None:
        """Emit synthesized sentences in order; with wait=False only those already done."""
        nonlocal sent
        while sent < len(tts_tasks):
            if client_gone.is_set():
                for _, task in tts_tasks[sent:]:
                    task.cancel()
                sent = len(tts_tasks)
                return
            text, task = tts_tasks[sent]
            if not task.done():
                if not wait:
                    return
                await asyncio.wait({task})
            audio = None if task.cancelled() else task.result()
            timings.setdefault("first_sentence", _ms(t0))
            emit({"type": "sentence", "text": text, "audio_b64": audio})
            sent += 1

    reply_task = asyncio.create_task(run_reply())
    try:
        chunker = SentenceChunker()
        while True:
            delta = await deltas.get()
            if delta is None:
                break
            timings.setdefault("first_token", _ms(t0))
            for sentence in chunker.feed(delta):
                schedule(sentence)
            await send_sentences(wait=False)
        for sentence in chunker.flush():
            schedule(sentence)

        try:
            turn = await reply_task
        except Exception as e:
            logger.error("Streamed reply failed: %s", e)
            session_manager.remove_last_message(request.session_id, MessageRole.USER)
            committed = True
            emit({"type": "error", "status": 500, "detail": texts.ERR_REPLY_FAILED})
            return
        timings["reply"] = _ms(t0)
        bot_response = turn.text

        # Extraction no longer holds back speech: it runs while the remaining
        # sentences are synthesized and sent.
        extraction_task = asyncio.create_task(
            asyncio.to_thread(
                extract_collected_data,
                request.message,
                bot_response,
                ctx.history,
                ctx.existing_data,
            )
        )
        await send_sentences(wait=True)

        merged_data, current_topic = await extraction_task
        timings["extraction_done"] = _ms(t0)

        updated_data, addition = await _apply_turn(ctx, turn, merged_data)
        if addition:
            bot_response = f"{bot_response.rstrip()} {addition}"
            schedule(addition)
            await send_sentences(wait=True)

        result = _commit_turn(request.session_id, bot_response, updated_data, current_topic)
        committed = True
        logger.info(
            "Timing /message-stream: first_token=%sms first_sentence=%sms reply=%sms "
            "extraction_done=%sms total=%dms sentences=%d chars=%d client_gone=%s",
            timings.get("first_token"), timings.get("first_sentence"),
            timings.get("reply"), timings.get("extraction_done"), _ms(t0),
            len(tts_tasks), len(bot_response), client_gone.is_set(),
        )
        emit({"type": "done", **result.model_dump(mode="json")})
    except Exception as e:
        logger.error("Message stream failed: %s", e)
        if not committed:
            session_manager.remove_last_message(request.session_id, MessageRole.USER)
            committed = True
        emit({"type": "error", "status": 500, "detail": texts.ERR_REPLY_FAILED})
    finally:
        for _, task in tts_tasks:
            task.cancel()
        if not committed:
            # Only on server shutdown (task cancelled): leave no unanswered turn
            session_manager.remove_last_message(request.session_id, MessageRole.USER)
        out.put_nowait(None)


# --- Cal.com: availability and booking ---

def _to_booked_appointment(raw: dict, fallback_email: str | None) -> BookedAppointment:
    """Map a Cal.com booking payload onto our own, much smaller shape."""
    attendees = raw.get("attendees") or []
    attendee_email = None
    if attendees and isinstance(attendees[0], dict):
        attendee_email = attendees[0].get("email")

    # `meetingUrl` carries the location *type* for in-person events, not a link
    meeting_url = raw.get("meetingUrl") or ""
    if not meeting_url.startswith("http"):
        meeting_url = None

    start = raw.get("start") or ""
    return BookedAppointment(
        uid=str(raw.get("uid") or raw.get("id") or ""),
        start=start,
        end=raw.get("end"),
        attendee_email=attendee_email or fallback_email,
        meeting_url=meeting_url,
        display=calcom.format_slot_de(start) if start else None,
    )


@router.get(
    "/slots",
    response_model=SlotsResponse,
    dependencies=[Depends(rate_limit("slots", "30/minute"))],
)
async def get_slots(days: int = calcom.DEFAULT_DAYS_AHEAD, time_zone: str | None = None):
    tz = time_zone or calcom.default_time_zone()
    try:
        slots = await asyncio.to_thread(calcom.get_available_slots, days, tz)
        duration = await asyncio.to_thread(calcom.event_duration_minutes)
    except calcom.CalComError as e:
        raise HTTPException(status_code=502, detail=str(e))

    return SlotsResponse(slots=slots, time_zone=tz, duration_minutes=duration)


@router.post(
    "/book",
    response_model=BookSlotResponse,
    dependencies=[Depends(rate_limit("book", "10/hour"))],
)
async def book_slot(request: BookSlotRequest):
    session = session_manager.get_session(request.session_id)
    if not session:
        raise HTTPException(status_code=404, detail=texts.ERR_SESSION_NOT_FOUND)
    _require_open(session)

    data = session.collected_data
    name = (request.name or data.name or "").strip()
    email = (request.email or data.contact_email or "").strip()
    if not name or not email:
        raise HTTPException(
            status_code=400,
            detail=texts.ERR_NAME_EMAIL_REQUIRED,
        )

    try:
        raw = await asyncio.to_thread(
            calcom.create_booking,
            request.start,
            name,
            email,
            request.time_zone or calcom.default_time_zone(),
        )
    except calcom.CalComError as e:
        raise HTTPException(status_code=502, detail=str(e))

    booking = _to_booked_appointment(raw, email)
    # Prefer the form values — the customer may correct name/email while booking.
    updated_data = data.model_copy(
        update={
            "booking": booking,
            "name": name,
            "contact_email": email,
        }
    )
    session_manager.update_collected_data(request.session_id, updated_data)

    progress = compute_progress(updated_data)
    session_manager.update_progress(request.session_id, progress)

    confirmation = texts.booking_confirmation(booking.display or request.start, email)
    session_manager.add_message(
        request.session_id, MessageRole.ASSISTANT, confirmation
    )
    audio_b64 = await _synthesize_or_none(confirmation, request.tts_format)

    return BookSlotResponse(
        booking=booking,
        response=confirmation,
        progress=progress,
        collected_data=updated_data,
        audio_b64=audio_b64,
        guided_inputs=None,
    )


@router.post(
    "/nudge",
    response_model=NudgeResponse,
    dependencies=[Depends(rate_limit("nudge", "10/minute"))],
)
async def nudge_session(request: NudgeRequest):
    """Re-engage a customer who went quiet in voice mode.

    No user turn happened, so nothing is extracted and the progress stays put —
    this only appends a short assistant follow-up to the conversation.
    """
    session = session_manager.get_session(request.session_id)
    if not session:
        raise HTTPException(status_code=404, detail=texts.ERR_SESSION_NOT_FOUND)

    _require_open(session)

    history = session_manager.get_conversation_history(request.session_id)
    existing_data = session.collected_data.model_dump(exclude_none=True)

    bot_response = await asyncio.to_thread(
        generate_nudge_response, history, existing_data
    )
    audio_b64 = await _synthesize_or_none(bot_response, request.tts_format)

    session_manager.add_message(
        request.session_id, MessageRole.ASSISTANT, bot_response
    )

    return NudgeResponse(response=bot_response, audio_b64=audio_b64)


@router.post(
    "/submit",
    response_model=SubmitResponse,
    dependencies=[Depends(rate_limit("submit", "5/minute"))],
)
async def submit_request(request: SubmitRequest):
    session = session_manager.get_session(request.session_id)
    if not session:
        raise HTTPException(status_code=404, detail=texts.ERR_SESSION_NOT_FOUND)

    # A repeated submit returns the first result — no second summary or e-mail.
    previous = session_manager.get_submit_result(request.session_id)
    if previous is not None:
        return previous
    if not session_manager.begin_submit(request.session_id):
        raise HTTPException(
            status_code=409, detail=texts.ERR_SUBMIT_RUNNING
        )

    return await _submit_session(session)


def _save_summary(filename: str, markdown: str) -> str:
    """Save via the configured backend; fall back to local disk if it fails.

    A broken remote store (e.g. Supabase unreachable) must not swallow the
    customer's request — the local copy plus the studio e-mail still exist.
    With STORAGE_BACKEND=none nothing is written (NoStorage never fails).
    """
    try:
        return get_storage().save(filename, markdown)
    except Exception:
        logger.exception("Configured storage failed – saving %s locally instead", filename)
        return LocalFileStorage(os.getenv("STORAGE_PATH", "data/requests")).save(
            filename, markdown
        )


async def _submit_session(
    session: Session, *, auto_submitted: bool = False
) -> SubmitResponse:
    """Summary → Markdown → storage → studio e-mail. Caller must hold `begin_submit`."""
    try:
        history = session_manager.get_conversation_history(session.id)
        data_dict = session.collected_data.model_dump(exclude_none=True)

        # The LLM summary is a nice-to-have: if it fails, the studio still gets
        # the collected data and the booking instead of nothing at all.
        summary_text = texts.SUMMARY_FALLBACK
        open_questions: list[str] | None = None
        recommended_topics: list[str] | None = None
        try:
            summary_flow = SummaryFlow()
            await asyncio.to_thread(
                summary_flow.kickoff,
                inputs={
                    "conversation_history": history,
                    "collected_data": data_dict,
                },
            )
            summary_state = summary_flow.state
            summary_text = summary_state.summary_text or texts.SUMMARY_FALLBACK
            open_questions = summary_state.open_questions
            recommended_topics = summary_state.recommended_topics
        except Exception:
            logger.exception("Summary generation failed for session %s", session.id)

        markdown = generate_markdown_summary(
            collected_data=session.collected_data,
            conversation_summary=summary_text,
            open_questions=open_questions,
            recommended_topics=recommended_topics,
            auto_submitted=auto_submitted,
        )

        filename = generate_filename(session.collected_data)
        file_path = await asyncio.to_thread(_save_summary, filename, markdown)
    except BaseException:
        # BaseException: a cancelled request must release the claim as well.
        session_manager.abort_submit(session.id)
        raise
    session_manager.close_session(session.id)

    # Only after the summary is safely stored; never fails the submit.
    studio_email_sent = await asyncio.to_thread(
        notify_studio,
        session_id=session.id,
        markdown=markdown,
        filename=filename,
        data=session.collected_data,
    )

    response = SubmitResponse(
        success=True,
        summary_markdown=markdown,
        file_path=file_path,
        studio_email_sent=studio_email_sent,
    )
    session_manager.store_submit_result(session.id, response)
    return response


async def auto_submit_idle_sessions(idle_seconds: int) -> int:
    """Submit booked-but-never-submitted sessions after `idle_seconds` of silence.

    Without this the studio never hears about a customer who booked a slot but
    closed the tab before pressing submit. Returns the number of submissions.
    """
    submitted = 0
    for session_id in session_manager.auto_submit_candidates(idle_seconds):
        session = session_manager.get_session(session_id)
        if not session or not session_manager.begin_submit(session_id):
            continue
        try:
            await _submit_session(session, auto_submitted=True)
            submitted += 1
            logger.info("Auto-submitted idle booked session %s", session_id)
        except Exception:
            logger.exception("Auto-submit failed for session %s", session_id)
    return submitted


@router.get(
    "/session/{session_id}",
    response_model=SessionDetailResponse,
    dependencies=[Depends(rate_limit("session_detail", "30/minute"))],
)
async def get_session_detail(session_id: str):
    session = session_manager.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail=texts.ERR_SESSION_NOT_FOUND)

    return SessionDetailResponse(
        session_id=session.id,
        messages=session.messages,
        collected_data=session.collected_data,
        progress=session.progress,
        status=session.status,
    )


# --- LiveAvatar: Session Token ---

@router.post(
    "/avatar-token",
    dependencies=[Depends(rate_limit("avatar_token", "3/minute,30/day"))],
)
async def get_avatar_token():
    import httpx

    api_key = os.getenv("HEYGEN_API_KEY")
    avatar_id = os.getenv("HEYGEN_AVATAR_ID")
    if not api_key or not avatar_id:
        raise HTTPException(status_code=500, detail=texts.ERR_AVATAR_NOT_CONFIGURED)

    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.post(
            "https://api.liveavatar.com/v1/sessions/token",
            headers={
                "X-API-KEY": api_key,
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            json={
                "mode": "LITE",
                "avatar_id": avatar_id,
                "video_settings": {
                    "quality": os.getenv("HEYGEN_VIDEO_QUALITY", "high"),
                    # H264 is hardware-decoded on virtually every client GPU.
                    # VP8 falls back to software decoding, which starves the
                    # WebRTC pipeline and makes video and audio stutter.
                    "encoding": os.getenv("HEYGEN_VIDEO_ENCODING", "H264"),
                },
            },
        )

    if resp.status_code != 200:
        logger.error("LiveAvatar token failed: %s %s", resp.status_code, resp.text)
        raise HTTPException(status_code=502, detail=texts.ERR_AVATAR_FAILED)

    body = resp.json()
    data = body.get("data", body)
    return {
        "session_token": data["session_token"],
        "session_id": data["session_id"],
    }


# --- STT: Speech-to-Text via OpenAI Audio API ---

@router.post(
    "/transcribe",
    dependencies=[Depends(rate_limit("transcribe", "20/minute"))],
)
async def transcribe_audio(audio: UploadFile, session_id: str | None = Form(None)):
    _require_media_session(session_id)
    if not audio.content_type or not audio.content_type.startswith("audio/"):
        raise HTTPException(status_code=400, detail=texts.ERR_INVALID_AUDIO)
    max_bytes = _env_int("MAX_AUDIO_BYTES", 5 * 1024 * 1024)
    if (audio.size or 0) > max_bytes:
        raise HTTPException(status_code=413, detail=texts.ERR_AUDIO_TOO_LARGE)

    t0 = time.perf_counter()
    try:
        transcript = await asyncio.to_thread(
            lambda: get_openai_client().audio.transcriptions.create(
                # This endpoint receives a completed browser recording, not an
                # audio stream. gpt-4o-transcribe is OpenAI's higher-accuracy
                # request-response transcription model for this use case.
                model=(os.getenv("STT_MODEL") or "").strip() or "gpt-4o-transcribe",
                file=(audio.filename or "audio.webm", audio.file, audio.content_type),
                language=(os.getenv("STT_LANGUAGE") or "").strip().lower() or "de",
            )
        )
        logger.info(
            "Timing /transcribe: stt=%dms bytes=%s", _ms(t0), audio.size or "?"
        )
        return {"text": transcript.text}
    except Exception as e:
        logger.error("Transcription failed: %s", e)
        raise HTTPException(status_code=500, detail=texts.ERR_TRANSCRIPTION_FAILED)


# --- TTS: Text-to-Speech via OpenAI TTS ---

class SpeakRequest(BaseModel):
    text: str
    # Required at runtime (403 without): binds TTS cost to a real chat session
    session_id: str | None = None


def _check_speak(request: SpeakRequest) -> None:
    _require_media_session(request.session_id)
    if not request.text.strip():
        raise HTTPException(status_code=400, detail=texts.ERR_EMPTY_TEXT)
    if len(request.text) > _env_int("MAX_TTS_CHARS", 1500):
        raise HTTPException(status_code=413, detail=texts.ERR_TEXT_TOO_LONG)


@router.post(
    "/speak",
    dependencies=[Depends(rate_limit("speak", "30/minute"))],
)
async def speak_text(request: SpeakRequest):
    _check_speak(request)

    try:
        audio_bytes = await asyncio.to_thread(synthesize_speech, request.text, "mp3")
        return StreamingResponse(
            iter([audio_bytes]),
            media_type="audio/mpeg",
            headers={"Content-Disposition": "inline"},
        )
    except Exception as e:
        logger.error("TTS failed: %s", e)
        raise HTTPException(status_code=500, detail=texts.ERR_TTS_FAILED)


@router.post(
    "/speak-b64",
    dependencies=[Depends(rate_limit("speak", "30/minute"))],
)
async def speak_text_b64(request: SpeakRequest):
    """Return TTS audio as base64-encoded PCM 24 kHz 16-bit mono (for LiveAvatar LITE mode)."""
    _check_speak(request)

    try:
        pcm_bytes = await asyncio.to_thread(synthesize_speech, request.text, "pcm")
        audio_b64 = base64.b64encode(pcm_bytes).decode("ascii")
        return {"audio": audio_b64}
    except Exception as e:
        logger.error("TTS-B64 failed: %s", e)
        raise HTTPException(status_code=500, detail=texts.ERR_TTS_FAILED)
