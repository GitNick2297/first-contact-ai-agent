from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional
from uuid import uuid4

from pydantic import BaseModel, Field


class SessionStatus(str, Enum):
    ACTIVE = "active"
    SUBMITTED = "submitted"
    CLOSED = "closed"


class MessageRole(str, Enum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class Message(BaseModel):
    role: MessageRole
    content: str
    timestamp: datetime = Field(default_factory=datetime.now)


class AppointmentPreference(BaseModel):
    preferred_days: list[str] = Field(default_factory=list)
    preferred_time: Optional[str] = None
    notes: Optional[str] = None


class BookedAppointment(BaseModel):
    """A slot confirmed in Cal.com — not a wish, an actual reservation."""

    uid: str
    start: str
    end: Optional[str] = None
    attendee_email: Optional[str] = None
    meeting_url: Optional[str] = None
    display: Optional[str] = None


class CollectedData(BaseModel):
    name: Optional[str] = None
    contact_phone: Optional[str] = None
    contact_email: Optional[str] = None
    appointment: Optional[AppointmentPreference] = None
    booking: Optional[BookedAppointment] = None
    space_info: Optional[str] = None
    style_preference: Optional[str] = None
    special_wishes: list[str] = Field(default_factory=list)
    budget: Optional[str] = None
    appliance_wishes: list[str] = Field(default_factory=list)
    special_requirements: Optional[str] = None


class Session(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex[:12])
    messages: list[Message] = Field(default_factory=list)
    collected_data: CollectedData = Field(default_factory=CollectedData)
    progress: float = 0.0
    status: SessionStatus = SessionStatus.ACTIVE
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)


class GuidedInputOption(BaseModel):
    label: str
    value: str


class GuidedInputs(BaseModel):
    topic: str
    input_type: str = "chips"
    options: list[GuidedInputOption] = Field(default_factory=list)
    slider_config: Optional[dict] = None
    allow_multiple: bool = False


# --- API Request / Response Models ---

class ChatMessageRequest(BaseModel):
    session_id: str
    message: str
    # "pcm" (LiveAvatar) or "mp3" (browser playback); None disables inline TTS
    tts_format: Optional[str] = None


class ChatMessageResponse(BaseModel):
    response: str
    progress: float
    collected_data: CollectedData
    guided_inputs: Optional[GuidedInputs] = None
    phase: str = "conversation"
    # Base64-encoded speech audio generated in parallel with data extraction
    audio_b64: Optional[str] = None


class SubmitRequest(BaseModel):
    session_id: str


class SubmitResponse(BaseModel):
    success: bool
    summary_markdown: str
    file_path: str
    # True only if the e-mail provider accepted the studio notification
    studio_email_sent: bool = False


class NewSessionRequest(BaseModel):
    tts_format: Optional[str] = None
    # "voice" (free speech with avatar) or "text" (plain chat)
    mode: Optional[str] = None
    # True on small screens (no notes panel / transcript) → welcome without directions
    compact: bool = False


class NewSessionResponse(BaseModel):
    session_id: str
    welcome_message: str
    audio_b64: Optional[str] = None
    # Shown immediately so the free appointment is the first action
    guided_inputs: Optional[GuidedInputs] = None


class NudgeRequest(BaseModel):
    session_id: str
    tts_format: Optional[str] = None


class NudgeResponse(BaseModel):
    response: str
    audio_b64: Optional[str] = None


class SlotsResponse(BaseModel):
    """Free slots grouped by day (ISO 8601 start times, in `time_zone`)."""

    slots: dict[str, list[str]] = Field(default_factory=dict)
    time_zone: str
    duration_minutes: Optional[int] = None


class BookSlotRequest(BaseModel):
    session_id: str
    start: str
    # Collected in the SlotPicker when the conversation hasn't asked yet
    name: Optional[str] = None
    email: Optional[str] = None
    time_zone: Optional[str] = None
    tts_format: Optional[str] = None


class BookSlotResponse(BaseModel):
    booking: BookedAppointment
    response: str
    progress: float
    collected_data: CollectedData
    audio_b64: Optional[str] = None
    guided_inputs: Optional[GuidedInputs] = None


class SessionDetailResponse(BaseModel):
    session_id: str
    messages: list[Message]
    collected_data: CollectedData
    progress: float
    status: SessionStatus

