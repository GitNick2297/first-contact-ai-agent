from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Optional

from crewai.flow.flow import Flow, start
from openai import OpenAI
from pydantic import BaseModel, Field

from app import texts
from app.services import calcom
from app.agents.prompts import (
    CONVERSATION_SYSTEM_PROMPT,
    EXTRACTION_SYSTEM_PROMPT,
    NUDGE_INSTRUCTION,
    SUMMARY_JSON_INSTRUCTION,
    SUMMARY_SYSTEM_PROMPT,
    TOPIC_DETECTION_MAP,
)
from app.models.schemas import CollectedData, GuidedInputOption, GuidedInputs

logger = logging.getLogger(__name__)

DEFAULT_AGENT_MODEL = "gpt-5.6-terra"

# Reuse a single client across requests (connection pooling → lower latency)
_openai_client: OpenAI | None = None


def get_openai_client() -> OpenAI:
    global _openai_client
    if _openai_client is None:
        # Explicit timeout: the SDK default (~10 min) would stall a submit far too long.
        try:
            timeout = float(os.getenv("OPENAI_TIMEOUT_SECONDS", "120"))
        except ValueError:
            logger.warning("OPENAI_TIMEOUT_SECONDS is not a number – using 120")
            timeout = 120.0
        _openai_client = OpenAI(timeout=timeout)
    return _openai_client


def get_agent_model() -> str:
    """Return the model used for every customer-facing agent response.

    An empty MODEL= line (as in .env.example) falls back to the default.
    """
    return (os.getenv("MODEL") or "").strip() or DEFAULT_AGENT_MODEL


def compute_progress(data: CollectedData) -> float:
    """Progress across the conversation checkpoints.

    E-mail is collected in the calendar form (not as its own chat step), so it
    is folded into the final appointment checkpoint. Once booking exists the
    request is ready to submit — even if an earlier field was skipped.
    """
    if data.booking:
        return 100.0

    checks = {
        "name": bool(data.name),
        "space_info": bool(data.space_info),
        "style_preference": bool(data.style_preference),
        "special_wishes": bool(data.special_wishes),
        "budget": bool(data.budget),
        "appointment": False,
    }
    filled = sum(checks.values())
    return round((filled / len(checks)) * 100, 1)


def is_ready_to_submit(data: CollectedData) -> bool:
    """Submit is offered after the last question: a confirmed booking."""
    return bool(data.booking)


def detect_guided_inputs(
    bot_response: str,
    current_topic: str | None,
    collected_data: CollectedData,
) -> Optional[GuidedInputs]:
    """Show chips/slider/slots only for fields not yet filled."""
    filled_fields: set[str] = set()
    if collected_data.booking:
        filled_fields.add("appointment")
    if collected_data.style_preference:
        filled_fields.add("style_preference")
    if collected_data.special_wishes:
        filled_fields.add("special_wishes")
    if collected_data.budget:
        filled_fields.add("budget")

    # Once the kitchen questions are done, keep the slot picker visible until booked.
    # E-mail is collected inside the picker form, not beforehand.
    kitchen_done = (
        bool(collected_data.name)
        and bool(collected_data.space_info)
        and bool(collected_data.style_preference)
        and bool(collected_data.special_wishes)
        and bool(collected_data.budget)
    )
    if kitchen_done and not collected_data.booking:
        return GuidedInputs(
            topic=TOPIC_DETECTION_MAP["appointment"]["topic"],
            input_type="slots",
            options=[],
            allow_multiple=False,
        )

    if not current_topic or current_topic not in TOPIC_DETECTION_MAP or current_topic in filled_fields:
        return None

    config = TOPIC_DETECTION_MAP[current_topic]
    input_type = config.get("input_type", "chips")
    return GuidedInputs(
        topic=config["topic"],
        input_type=input_type,
        options=[GuidedInputOption(**o) for o in config["options"]],
        slider_config=config.get("slider_config"),
        allow_multiple=config["allow_multiple"],
    )


# --- Cal.com exposed as agent tools ---

CALENDAR_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_available_slots",
            "description": (
                "Holt die freien Termine mit dem Küchenexperten aus dem Kalender. Immer "
                "aufrufen, bevor du dem Kunden konkrete Zeiten nennst."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "days_ahead": {
                        "type": "integer",
                        "description": "Zeitraum in Tagen ab heute (Standard 14).",
                    }
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "book_appointment",
            "description": (
                "Bucht den Termin mit dem Küchenexperten verbindlich im Kalender. Nur mit einer "
                "slot_id aufrufen, die vorher von get_available_slots kam."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "slot_id": {
                        "type": "string",
                        "description": (
                            "Die slot_id des gewünschten Termins, Zeichen für Zeichen "
                            "so übernommen, wie get_available_slots sie geliefert hat."
                        ),
                    },
                    "name": {"type": "string", "description": "Name des Kunden."},
                    "email": {
                        "type": "string",
                        "description": "E-Mail-Adresse des Kunden.",
                    },
                },
                "required": ["slot_id"],
            },
        },
    },
]

MAX_TOOL_ROUNDS = 3
# Enough choice for the agent to make a suggestion, short enough to stay readable
MAX_SLOTS_FOR_AGENT = 12


@dataclass
class BotTurn:
    """An assistant reply plus whatever the agent did on the side."""

    text: str
    booking: Optional[dict] = None


def _slot_id(iso_start: str) -> str:
    """A wall-clock token like '2026-08-06_09-00'.

    Models routinely "helpfully" rewrite an ISO offset into UTC, which silently
    books a different hour. An opaque id removes that whole failure mode.
    """
    try:
        moment = datetime.fromisoformat(iso_start.replace("Z", "+00:00"))
    except ValueError:
        return iso_start.strip()
    return moment.strftime("%Y-%m-%d_%H-%M")


def _slot_lookup(days_ahead: int) -> dict[str, str]:
    slots = calcom.get_available_slots(days_ahead=days_ahead)
    return {_slot_id(start): start for day in slots.values() for start in day}


def _tool_get_available_slots(args: dict) -> dict:
    days_ahead = int(args.get("days_ahead") or calcom.DEFAULT_DAYS_AHEAD)
    try:
        slots = calcom.get_available_slots(days_ahead=days_ahead)
    except calcom.CalComError as e:
        return {"error": str(e)}

    flat: list[dict] = []
    for day_slots in slots.values():
        for slot_start in day_slots:
            flat.append(
                {"slot_id": _slot_id(slot_start), "label": calcom.format_slot_de(slot_start)}
            )
            if len(flat) >= MAX_SLOTS_FOR_AGENT:
                return {"slots": flat, "truncated": True}
    return {"slots": flat, "truncated": False}


def _tool_book_appointment(args: dict, existing_data: dict) -> tuple[dict, Optional[dict]]:
    slot_id = _slot_id(str(args.get("slot_id") or ""))
    name = (args.get("name") or existing_data.get("name") or "").strip()
    email = (args.get("email") or existing_data.get("contact_email") or "").strip()

    if not slot_id:
        return {"error": "Die slot_id fehlt."}, None
    if not name or not email:
        return {
            "error": "Name und E-Mail fehlen noch. Bitte den Kunden, einen Termin "
            "anzutippen und Name und E-Mail dort im Formular einzutragen. "
            "Frag im Gespräch nicht nach der E-Mail."
        }, None

    # Resolve against live availability so we book the exact instant Cal.com offered
    try:
        start = _slot_lookup(calcom.DEFAULT_DAYS_AHEAD).get(slot_id)
    except calcom.CalComError as e:
        return {"error": str(e)}, None

    if not start:
        return {
            "error": "Dieser Termin ist nicht mehr frei. Ruf get_available_slots "
            "erneut auf und biete dem Kunden die aktuellen Zeiten an."
        }, None

    try:
        booking = calcom.create_booking(start=start, name=name, email=email)
    except calcom.CalComError as e:
        if str(e) == texts.CAL_ERR_SLOT_TAKEN:
            return {
                "error": f"{e}. Ruf get_available_slots erneut auf und biete dem "
                "Kunden die aktuellen Zeiten an."
            }, None
        return {"error": str(e)}, None

    return {
        "booked": True,
        "start": booking.get("start", start),
        "label": calcom.format_slot_de(booking.get("start", start)),
        "uid": booking.get("uid"),
    }, booking


def _run_tool(name: str, args: dict, existing_data: dict) -> tuple[dict, Optional[dict]]:
    if name == "get_available_slots":
        return _tool_get_available_slots(args), None
    if name == "book_appointment":
        return _tool_book_appointment(args, existing_data)
    return {"error": f"Unbekanntes Werkzeug: {name}"}, None


def _calendar_stage(existing_data: dict) -> bool:
    """Offer calendar tools once kitchen questions are done (email comes via form)."""
    return bool(
        existing_data.get("name")
        and existing_data.get("space_info")
        and existing_data.get("style_preference")
        and existing_data.get("special_wishes")
        and existing_data.get("budget")
        and not existing_data.get("booking")
    )


def _completion(messages: list[dict], with_tools: bool):
    kwargs: dict = {
        "model": get_agent_model(),
        "messages": messages,
        "max_completion_tokens": 500,
    }
    if with_tools:
        kwargs["tools"] = CALENDAR_TOOLS
        # chat.completions rejects function tools unless reasoning is switched off
        kwargs["reasoning_effort"] = "none"
    return get_openai_client().chat.completions.create(**kwargs)


def _conversation_messages(
    user_message: str,
    conversation_history: list[dict],
    existing_data: dict,
) -> list[dict]:
    system_prompt = CONVERSATION_SYSTEM_PROMPT
    if existing_data:
        system_prompt += (
            "\n\nBisher erfasste Angaben:\n"
            f"{json.dumps(existing_data, ensure_ascii=False, indent=2)}"
        )

    messages: list[dict] = [{"role": "system", "content": system_prompt}]
    messages.extend(conversation_history)
    messages.append({"role": "user", "content": user_message})
    return messages


def generate_bot_response(
    user_message: str,
    conversation_history: list[dict],
    existing_data: dict,
) -> BotTurn:
    """Produce the assistant reply, letting it use the calendar tools (blocking)."""
    messages = _conversation_messages(user_message, conversation_history, existing_data)

    booking: Optional[dict] = None
    # Tools force reasoning off on chat.completions, so only offer the calendar
    # once it is actually reachable — the earlier turns keep full reasoning.
    use_tools = _calendar_stage(existing_data)

    for _ in range(MAX_TOOL_ROUNDS):
        try:
            response = _completion(messages, with_tools=use_tools)
        except Exception as e:
            if not use_tools:
                raise
            # Never let a tool-schema problem break the conversation itself.
            logger.warning("Tool-enabled completion failed, retrying plain: %s", e)
            use_tools = False
            continue

        message = response.choices[0].message
        tool_calls = getattr(message, "tool_calls", None)
        if not tool_calls:
            return BotTurn(text=message.content or "", booking=booking)

        messages.append(
            {
                "role": "assistant",
                "content": message.content,
                "tool_calls": [
                    {
                        "id": call.id,
                        "type": "function",
                        "function": {
                            "name": call.function.name,
                            "arguments": call.function.arguments,
                        },
                    }
                    for call in tool_calls
                ],
            }
        )

        for call in tool_calls:
            try:
                args = json.loads(call.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            result, made_booking = _run_tool(call.function.name, args, existing_data)
            if made_booking:
                booking = made_booking
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": json.dumps(result, ensure_ascii=False),
                }
            )

    # Tool budget exhausted — ask for a plain answer so the customer still hears something.
    response = _completion(messages, with_tools=False)
    return BotTurn(text=response.choices[0].message.content or "", booking=booking)


def stream_bot_response(
    user_message: str,
    conversation_history: list[dict],
    existing_data: dict,
    on_delta: Callable[[str], None],
) -> BotTurn:
    """Like generate_bot_response, but hands text to `on_delta` as it arrives (blocking).

    In the calendar stage the agent may call booking tools; tool rounds are not
    streamed, so the finished reply is handed over in one piece and the booking
    logic stays exactly the same as in generate_bot_response.
    """
    if _calendar_stage(existing_data):
        turn = generate_bot_response(user_message, conversation_history, existing_data)
        if turn.text:
            on_delta(turn.text)
        return turn

    stream = get_openai_client().chat.completions.create(
        model=get_agent_model(),
        messages=_conversation_messages(user_message, conversation_history, existing_data),
        max_completion_tokens=500,
        stream=True,
    )
    parts: list[str] = []
    for chunk in stream:
        if not chunk.choices:
            continue
        delta = chunk.choices[0].delta.content
        if delta:
            parts.append(delta)
            on_delta(delta)
    return BotTurn(text="".join(parts))


# --- Sentence chunking for sentence-by-sentence speech ---

# Words that end with a period without ending the sentence ("z. B.", "ca. 3 m")
_ABBREVIATIONS = frozenset(
    {
        "z", "b", "d", "h", "u", "a", "o", "ä", "ca", "bzw", "usw", "etc", "nr",
        "str", "inkl", "exkl", "zzgl", "evtl", "ggf", "bspw", "vgl", "dr", "fr",
        "hr", "tel", "max", "min", "mind", "jh", "st",
    }
)
_BOUNDARY = re.compile(r"[.!?…]+[\"'“”„»«)]*\s+")
_LAST_WORD = re.compile(r"(\w+)$")


class SentenceChunker:
    """Cuts streamed text into speakable sentences.

    A boundary needs whitespace after the punctuation, so "14.30 Uhr" or
    "3.000 €" never split mid-token. A period after a digit ("am 3. Juni") or
    a known abbreviation is not a boundary. Pieces shorter than `min_chars`
    are merged with the next sentence (fewer TTS calls, natural intonation).
    """

    def __init__(self, min_chars: int = 25) -> None:
        self._buf = ""
        self._min_chars = min_chars

    def _is_false_boundary(self, match: re.Match[str]) -> bool:
        if not match.group().startswith(".") or match.group().startswith(".."):
            return False
        before = self._buf[: match.start()]
        if before[-1:].isdigit():
            return True
        word = _LAST_WORD.search(before)
        return bool(word and word.group(1).lower() in _ABBREVIATIONS)

    def feed(self, text: str) -> list[str]:
        self._buf += text
        sentences: list[str] = []
        start = 0
        pos = 0
        while True:
            match = _BOUNDARY.search(self._buf, pos)
            if not match:
                break
            pos = match.end()
            if self._is_false_boundary(match):
                continue
            candidate = self._buf[start:pos].strip()
            if len(candidate) < self._min_chars:
                continue
            sentences.append(candidate)
            start = pos
        self._buf = self._buf[start:]
        return sentences

    def flush(self) -> list[str]:
        rest = self._buf.strip()
        self._buf = ""
        return [rest] if rest else []


def split_sentences(text: str, min_chars: int = 25) -> list[str]:
    chunker = SentenceChunker(min_chars)
    return chunker.feed(text) + chunker.flush()


def generate_nudge_response(
    conversation_history: list[dict],
    existing_data: dict,
) -> str:
    """Short, friendly re-engagement line after the customer stayed silent."""
    system_prompt = CONVERSATION_SYSTEM_PROMPT
    if existing_data:
        system_prompt += (
            "\n\nBisher erfasste Angaben:\n"
            f"{json.dumps(existing_data, ensure_ascii=False, indent=2)}"
        )

    messages = [{"role": "system", "content": system_prompt}]
    messages.extend(conversation_history)
    messages.append({"role": "system", "content": NUDGE_INSTRUCTION})

    response = get_openai_client().chat.completions.create(
        model=get_agent_model(),
        messages=messages,
        max_completion_tokens=200,
    )
    return response.choices[0].message.content


def extract_collected_data(
    user_message: str,
    bot_response: str,
    conversation_history: list[dict],
    existing_data: dict,
) -> tuple[dict, Optional[str]]:
    """Extract structured data from the conversation (blocking).

    Returns (merged_data, current_topic).
    """
    full_conversation = conversation_history + [
        {"role": "user", "content": user_message},
        {"role": "assistant", "content": bot_response},
    ]

    extraction_input = json.dumps({
        "conversation": full_conversation,
        "existing_data": existing_data,
    }, ensure_ascii=False)

    # Extraction is a side pass: if it fails, the reply the customer is waiting
    # for must still go out — keep the existing data instead of a 500.
    try:
        response = get_openai_client().chat.completions.create(
            model=(os.getenv("EXTRACTION_MODEL") or "").strip() or DEFAULT_AGENT_MODEL,
            messages=[
                {"role": "system", "content": EXTRACTION_SYSTEM_PROMPT},
                {"role": "user", "content": extraction_input},
            ],
            response_format={"type": "json_object"},
        )
        extracted = json.loads(response.choices[0].message.content or "{}")
        if not isinstance(extracted, dict):
            raise ValueError("extraction result is not a JSON object")
        current_topic = extracted.pop("current_topic", None)
        merged = {**existing_data}
        for key, value in extracted.items():
            if value is not None and value != "" and value != []:
                merged[key] = value
        return merged, current_topic
    except Exception as e:
        logger.warning("Extraction failed: %s", e)
        return dict(existing_data), None


class SummaryFlowState(BaseModel):
    conversation_history: list[dict] = Field(default_factory=list)
    collected_data: dict = Field(default_factory=dict)
    summary_text: str = ""
    open_questions: list[str] = Field(default_factory=list)
    recommended_topics: list[str] = Field(default_factory=list)


class SummaryFlow(Flow[SummaryFlowState]):

    @start()
    def generate_summary(self):
        input_text = json.dumps({
            "collected_data": self.state.collected_data,
            "conversation": self.state.conversation_history,
        }, ensure_ascii=False)

        response = get_openai_client().chat.completions.create(
            model=get_agent_model(),
            messages=[
                {"role": "system", "content": SUMMARY_SYSTEM_PROMPT + SUMMARY_JSON_INSTRUCTION},
                {"role": "user", "content": input_text},
            ],
            response_format={"type": "json_object"},
        )

        try:
            result = json.loads(response.choices[0].message.content)
            self.state.summary_text = result.get("summary_text", "")
            self.state.open_questions = result.get("open_questions", [])
            self.state.recommended_topics = result.get("recommended_topics", [])
        except (json.JSONDecodeError, KeyError) as e:
            logger.warning("Summary generation failed: %s", e)
            # Empty → routes uses texts.SUMMARY_FALLBACK (German)
            self.state.summary_text = ""
