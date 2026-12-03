# Backend (FastAPI)

- Entry: `app/main.py` (loads `backend/.env` via `load_dotenv()` from CWD → always start from `backend/`).
- Routes: `app/api/routes.py` (prefix `/api/chat`). Models: `app/models/schemas.py` (Pydantic v2).
- Agent logic: `app/agents/flow.py` (reply generation, extraction, progress, guided inputs, `SummaryFlow`), prompts in `app/agents/prompts.py`.
- Services live in `app/services/` – one module per external system (`calcom.py`, `tts.py`, `storage.py`, `markdown.py`, `session.py`). New integrations (e.g. e-mail) get their own module with the same shape: env-configured, typed function API, own `XxxError`, `logger`, timeout.
- Cal.com: v2 API, version header per endpoint family (`SLOTS_API_VERSION`, `BOOKINGS_API_VERSION`, `EVENT_TYPES_API_VERSION`). Cal.com sends the attendee confirmation mail itself – do not duplicate it.
- Booking can happen via UI (`POST /book`) **or** via agent tool call inside `/message` (`turn.booking`) – any booking-related feature must cover both paths.
- Summary is produced only in `POST /submit` (SummaryFlow → markdown → storage → `close_session`).
- Tests: `backend/tests/` with pytest; use `fastapi.testclient.TestClient` and monkeypatch services. `e2e_*.py` are live scripts against a running server, not unit tests.
- Python style: type hints, `from __future__ import annotations`, f-strings, `logger = logging.getLogger(__name__)`.
