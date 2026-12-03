from __future__ import annotations

import logging
import os
from datetime import datetime
from typing import Optional

from app.models.schemas import (
    CollectedData,
    Message,
    MessageRole,
    Session,
    SessionStatus,
    SubmitResponse,
)

logger = logging.getLogger(__name__)


class SessionManager:
    """In-memory session storage. Replace with DB-backed implementation for production."""

    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}
        # Submit guard: sessions currently being submitted, and the first
        # submit's response so a repeated /submit never re-sends anything.
        self._submitting: set[str] = set()
        self._submit_results: dict[str, SubmitResponse] = {}

    def create_session(self) -> Session:
        session = Session()
        self._sessions[session.id] = session
        return session

    def get_session(self, session_id: str) -> Optional[Session]:
        session = self._sessions.get(session_id)
        if not session:
            return None
        ttl = int(os.getenv("CHAT_SESSION_TTL_SECONDS", "7200"))
        if ttl > 0:
            age = (datetime.now() - session.updated_at).total_seconds()
            if age > ttl:
                if (
                    session.status == SessionStatus.ACTIVE
                    and session.collected_data.booking is not None
                ):
                    logger.warning(
                        "Booked session %s expired without a submit – the studio "
                        "never received it",
                        session_id,
                    )
                del self._sessions[session_id]
                self._submitting.discard(session_id)
                self._submit_results.pop(session_id, None)
                return None
        return session

    def add_message(self, session_id: str, role: MessageRole, content: str) -> None:
        session = self._sessions.get(session_id)
        if not session:
            raise ValueError(f"Session {session_id} not found")
        session.messages.append(Message(role=role, content=content))
        session.updated_at = datetime.now()

    def remove_last_message(self, session_id: str, role: MessageRole) -> None:
        session = self._sessions.get(session_id)
        if session and session.messages and session.messages[-1].role == role:
            session.messages.pop()

    def update_collected_data(self, session_id: str, data: CollectedData) -> None:
        session = self._sessions.get(session_id)
        if not session:
            raise ValueError(f"Session {session_id} not found")
        session.collected_data = data
        session.updated_at = datetime.now()

    def update_progress(self, session_id: str, progress: float) -> None:
        session = self._sessions.get(session_id)
        if not session:
            raise ValueError(f"Session {session_id} not found")
        session.progress = progress
        session.updated_at = datetime.now()

    def close_session(self, session_id: str) -> None:
        session = self._sessions.get(session_id)
        if not session:
            raise ValueError(f"Session {session_id} not found")
        session.status = SessionStatus.SUBMITTED
        session.updated_at = datetime.now()

    def begin_submit(self, session_id: str) -> bool:
        """Claim the submit for this session; False if submitted or in progress.

        Synchronous on purpose: no await between check and set, so concurrent
        requests on the event loop cannot both pass.
        """
        session = self._sessions.get(session_id)
        if (
            not session
            or session.status != SessionStatus.ACTIVE
            or session_id in self._submitting
        ):
            return False
        self._submitting.add(session_id)
        return True

    def auto_submit_candidates(self, idle_seconds: int) -> list[str]:
        """Active, booked sessions idle for at least `idle_seconds`, not yet claimed."""
        now = datetime.now()
        return [
            sid
            for sid, s in list(self._sessions.items())
            if s.status == SessionStatus.ACTIVE
            and s.collected_data.booking is not None
            and sid not in self._submitting
            and (now - s.updated_at).total_seconds() >= idle_seconds
        ]

    def is_submitting(self, session_id: str) -> bool:
        return session_id in self._submitting

    def abort_submit(self, session_id: str) -> None:
        """Release the claim after a failure so the customer can retry."""
        self._submitting.discard(session_id)

    def store_submit_result(self, session_id: str, result: SubmitResponse) -> None:
        self._submit_results[session_id] = result
        self._submitting.discard(session_id)

    def get_submit_result(self, session_id: str) -> SubmitResponse | None:
        return self._submit_results.get(session_id)

    def get_conversation_history(self, session_id: str) -> list[dict]:
        session = self._sessions.get(session_id)
        if not session:
            return []
        return [
            {"role": msg.role.value, "content": msg.content}
            for msg in session.messages
        ]


session_manager = SessionManager()
