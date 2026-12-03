# Project Architecture Overview

This project is a two-tier AI consultation application for a kitchen studio. The frontend is built with Next.js and React, while the backend is built with FastAPI and Python. The system supports both text chat and voice-based interaction, integrates with HeyGen for avatar-based conversations, uses OpenAI for conversation, extraction, speech-to-text, and text-to-speech, and connects to Cal.com for appointment booking.

**Language:** the product is German throughout (formal "Sie"): UI, Clara's prompts and replies, STT (`de`), TTS, slot labels ("Donnerstag, 6. August um 9 Uhr", 24 h), Cal.com attendee language, studio e-mail and Markdown summary. There is no i18n framework: fixed backend texts live in `backend/app/texts.py`, LLM prompts and chip labels in `backend/app/agents/prompts.py`, shared frontend texts in `frontend/src/lib/texts.ts` and de-DE formatting in `frontend/src/lib/format.ts`. JSON keys, field names and API routes stay English. `backend/tests/test_no_english.py` scans UI and backend texts for English words.

---

## 1. High-level architecture

```mermaid
flowchart TB
    subgraph Browser["Browser (Next.js on :3000)"]
        UI[React UI]
        Voice[Voice Pipeline<br/>Mic → STT]
        Avatar[HeyGen LiveAvatar<br/>WebRTC + WebSocket]
        UI --> Voice
        UI --> Avatar
    end

    subgraph Backend["FastAPI Backend (:8010 local)"]
        API["/api/chat/* routes"]
        Session[SessionManager<br/>in-memory]
        Agent[Agent Layer<br/>flow.py + prompts.py]
        Services[Services<br/>TTS · Cal.com · Storage]
        API --> Session
        API --> Agent
        API --> Services
    end

    subgraph External["External APIs"]
        OpenAI[OpenAI<br/>GPT · TTS · STT]
        Cal[Cal.com v2<br/>Slots & Bookings]
        HeyGen[HeyGen LiveAvatar API]
        Disk[(Local Markdown<br/>data/requests/)]
    end

    UI <-->|REST JSON| API
    Voice -->|audio blob| API
    Avatar -->|session token| API
    Avatar <-->|video + lip-sync audio| HeyGen
    Agent --> OpenAI
    Services --> OpenAI
    Services --> Cal
    Services --> Disk
    API --> HeyGen
```

In short, the browser handles the user interface and media interaction, while the backend manages sessions, AI orchestration, booking, speech, and persistence.

---

## 2. Repository structure

```text
first-contact-ai-agent/
├── frontend/                 # Next.js 16, React 19, TypeScript, Tailwind v4, shadcn/ui
│   └── src/
│       ├── app/page.tsx      # Root page and overall app shell
│       ├── components/       # Chat, avatar, layout, controls
│       ├── hooks/            # Voice and avatar behavior
│       ├── lib/api.ts        # Frontend API client
│       ├── lib/texts.ts      # All fixed German UI texts
│       └── types/            # TypeScript mirrors of the backend schemas
│
└── backend/                  # FastAPI + Python
    ├── app/
    │   ├── main.py           # FastAPI app bootstrap, background sweeper
    │   ├── texts.py          # All fixed German texts (welcome, errors, confirmations)
    │   ├── api/routes.py     # REST endpoints
    │   ├── agents/
    │   │   ├── flow.py       # Reply generation, calendar tools, extraction, SummaryFlow
    │   │   └── prompts.py    # System prompts and guided flow rules
    │   ├── models/schemas.py # Pydantic models
    │   └── services/
    │       ├── session.py    # In-memory session management
    │       ├── calcom.py     # Cal.com integration
    │       ├── tts.py        # OpenAI TTS with cache
    │       ├── email.py      # Transactional e-mail (Resend HTTP API)
    │       ├── studio_notify.py # Studio summary mail + in-memory retry queue
    │       ├── ratelimit.py  # Per-IP rate limiting
    │       ├── storage.py    # none / local / Supabase storage
    │       └── markdown.py   # Final markdown summary generation
    ├── tests/                # pytest suite, all external calls mocked
    ├── scripts/              # Manual live helpers (e.g. send a test summary mail)
    └── e2e_*.py              # Live checks against real Cal.com/OpenAI (create real bookings)
```

---

## 3. Frontend architecture

The frontend is organized around a root page component that manages mode selection, progress, sidebar state, and the main chat experience.

```mermaid
flowchart LR
    subgraph Page["page.tsx"]
        ModeSelect[ModeSelect<br/>voice | text]
        Header[Header + Progress]
        Sidebar[Sidebar<br/>live CollectedData]
        Chat[ChatContainer]
        AvatarPanel[AvatarPanel]
    end

    ModeSelect --> Chat
    Chat --> Sidebar
    Chat --> AvatarPanel

    subgraph Hooks
        useAvatar[use-avatar.ts<br/>HeyGen SDK]
        useVoice[use-voice-capture.ts<br/>Mic + VAD]
    end

    Chat --> useAvatar
    Chat --> useVoice
    Chat --> api[lib/api.ts]
```

### Main frontend responsibilities

- Let the user choose between voice mode and chat mode.
- Create and maintain the current chat session.
- Render transcript, progress, sidebar, and guided UI.
- Record microphone input in voice mode.
- Drive the HeyGen avatar for spoken replies.
- Send requests to backend endpoints.

### Main frontend components

| Component | Responsibility |
|---|---|
| `page.tsx` | Top-level shell, mode switching, sidebar, progress |
| `ChatContainer` | Core chat state, session lifecycle, submit flow |
| `ChatLog` | Renders conversation transcript |
| `SlotPicker` | Displays available appointment slots and booking form |
| `GuidedChips` | Structured selection UI for predefined options |
| `BudgetSlider` | Guided UI for budget input |
| `Sidebar` | Live view of collected consultation data |
| `AvatarPanel` | Displays the HeyGen avatar in voice mode |

### Voice vs chat mode

| Aspect | Voice mode | Chat mode |
|---|---|---|
| Input | Microphone recording | Text input |
| Output | HeyGen avatar + TTS audio | Plain text |
| Transcript behavior | Reply appears after speech finishes | Reply appears immediately |
| Guided UI | Overlay near avatar | Inline in transcript |

---

## 4. Backend architecture

The backend is a FastAPI service that exposes chat-related endpoints and delegates business logic to agents and services.

```mermaid
flowchart TB
    subgraph Routes["api/routes.py"]
        NS["POST /new-session"]
        MSG["POST /message"]
        BOOK["POST /book"]
        SLOTS["GET /slots"]
        SUB["POST /submit"]
        NUDGE["POST /nudge"]
        STT["POST /transcribe"]
        TTS["POST /speak-b64"]
        AV["POST /avatar-token"]
    end

    subgraph Agent["agents/flow.py"]
        Gen["generate_bot_response()"]
        Ext["extract_collected_data()"]
        Prog["compute_progress()"]
        Guide["detect_guided_inputs()"]
        Tools["Cal.com tools<br/>get_available_slots · book_appointment"]
        SF["SummaryFlow<br/>CrewAI Flow on submit"]
    end

    subgraph Svc["services/"]
        SM[session.py]
        CC[calcom.py]
        TTSsvc[tts.py]
        STOR[storage.py]
        MD[markdown.py]
    end

    MSG --> Gen
    MSG --> Ext
    MSG --> Prog
    MSG --> Guide
    Gen --> Tools
    BOOK --> CC
    SLOTS --> CC
    SUB --> SF
    SUB --> MD
    SUB --> STOR
    NS --> SM
    MSG --> SM
    MSG --> TTSsvc
```

### Main backend responsibilities

- Create and manage sessions.
- Accept user chat messages.
- Generate Clara's response with AI.
- Extract structured kitchen data from the conversation.
- Compute progress and guided UI hints.
- Fetch and book Cal.com slots.
- Generate the final markdown consultation summary.
- Return TTS audio and avatar session tokens.

---

## 5. Session and state model

The whole application revolves around a session object that contains both the transcript and the structured data collected so far.

```mermaid
erDiagram
    Session ||--o{ Message : contains
    Session ||--|| CollectedData : has
    CollectedData ||--o| BookedAppointment : may_have
    CollectedData ||--o| AppointmentPreference : may_have

    Session {
        string id
        float progress
        enum status
        datetime created_at
        datetime updated_at
    }

    Message {
        string role
        string content
        datetime timestamp
    }

    CollectedData {
        string name
        string contact_email
        string space_info
        string style_preference
        list special_wishes
        string budget
    }

    BookedAppointment {
        string uid
        string start
        string attendee_email
        string display
    }
```

### Key session properties

- `messages`: full conversation history
- `collected_data`: structured customer/project data
- `progress`: percentage representing funnel completion
- `status`: active, submitted, or closed

### Storage model

At runtime, sessions are stored in memory. On final submit, the generated markdown summary is persisted via a storage backend. By default, this is local file storage, but the code also supports Supabase storage.

---

## 6. End-to-end conversation flow

Every new user message goes through a well-defined orchestration pipeline.

```mermaid
sequenceDiagram
    participant U as User
    participant FE as Frontend
    participant API as FastAPI
    participant SM as SessionManager
    participant GPT as OpenAI GPT
    participant Ext as Extraction Step
    participant TTS as TTS Service

    U->>FE: Send text or speak
    FE->>API: POST /message
    API->>SM: Store user message
    API->>GPT: generate_bot_response()
    GPT-->>API: assistant reply (+ optional booking result)

    par Parallel
        API->>Ext: extract_collected_data()
        API->>TTS: synthesize bot reply
    end

    Ext-->>API: merged structured data
    TTS-->>API: audio_b64

    API->>SM: Save assistant reply
    API->>SM: Update collected_data
    API->>SM: Update progress
    API-->>FE: response + data + progress + guided inputs + audio
```

### Important implementation detail

The backend does not only ask the model for a natural-language reply. It also performs a second extraction pass that turns the conversation into structured data. This gives you both:

1. A human-like conversation.
2. A reliable machine-readable consultation state.

---

## 7. Guided flow and question order

The project implements a guided consultation funnel.

### Current logical order

1. Name
2. Space situation
3. Kitchen style
4. Special wishes
5. Budget
6. Appointment booking

The email is no longer asked verbally as a conversation step. Instead, it is entered in the booking form when the customer selects a calendar slot.

```mermaid
flowchart TD
    Start[New session] --> Name
    Name --> Space
    Space --> Style
    Style --> Wishes
    Wishes --> Budget
    Budget --> Calendar[Show available slots]
    Calendar --> BookingForm[Name/Email form in SlotPicker]
    BookingForm --> Booked[Cal.com booking confirmed]
    Booked --> Review[Submit button appears]
    Review --> Submit[Final request submitted]
```

### Guided UI generation

The backend decides which guided control to show based on the current conversation state:

| Input type | Purpose |
|---|---|
| `chips` | Style and special wishes |
| `slider` | Budget |
| `slots` | Appointment selection |

This is computed in the backend and returned to the frontend as `guided_inputs`.

### Progress and submit readiness

- Progress reaches **100%** once a Cal.com booking exists.
- The submit button appears after booking, even if earlier fields were skipped.
- If the customer changes their email after booking, the backend can rebook via Cal.com so a new confirmation is sent.

---

## 8. Voice architecture

Voice mode is not just text chat with a microphone. It is a separate media pipeline.

```mermaid
sequenceDiagram
    participant Mic as Browser Mic
    participant Voice as use-voice-capture
    participant FE as ChatContainer
    participant API as Backend
    participant STT as OpenAI STT
    participant TTS as OpenAI TTS
    participant HG as HeyGen Avatar

    Mic->>Voice: Record speech
    Voice->>Voice: Detect silence
    Voice->>API: POST /transcribe
    API->>STT: Speech-to-text
    STT-->>API: transcript
    API-->>FE: recognized text

    FE->>API: POST /message
    API->>TTS: Generate PCM/MP3 speech
    API-->>FE: response + audio
    FE->>HG: stream audio to avatar
    HG-->>User: lip-synced spoken reply
```

### Voice pipeline details

- Silence detection triggers automatic send after a short pause (~1.6s).
- Long silence can trigger a nudge response (~14s via `/api/chat/nudge`).
- The avatar receives pre-generated PCM audio for fast lip sync.
- Transcript reveal is delayed until speech finishes, so text and spoken output stay aligned.
- Audio is sent to HeyGen in paced chunks to avoid WebRTC dropouts.

---

## 9. Avatar architecture

The HeyGen avatar is encapsulated behind the `use-avatar` hook and `AvatarPanel`.

### Responsibilities

- Request a session token from backend (`POST /api/chat/avatar-token`).
- Connect to HeyGen via WebRTC and WebSocket.
- Receive video/audio stream.
- Send TTS PCM chunks to drive speech.
- Provide a clean interface to React UI.

This keeps avatar complexity out of the main chat UI logic.

`NEXT_PUBLIC_AVATAR_PROVIDER` selects the implementation at build time: `use-avatar.ts` (HeyGen, default), `use-livetalking-avatar.ts` (self-hosted [LiveTalking](https://github.com/lipku/LiveTalking): WebRTC `/offer`, speech as WAV via `/humanaudio`, untested) or `use-no-avatar.ts` (voice without video). All three implement the same `AvatarHandle` (`hooks/avatar-types.ts`), so the chat UI does not change.

---

## 10. Cal.com integration

Appointment booking is handled through `calcom.py` and exposed through both API routes and agent tool calls.

```mermaid
flowchart LR
    subgraph Frontend
        Picker[SlotPicker]
        BookCall[POST /book]
    end

    subgraph Backend
        SlotsRoute[GET /slots]
        BookRoute[POST /book]
        CalSvc[calcom.py]
    end

    subgraph Cal.com
        API[Cal.com API v2]
    end

    Picker --> SlotsRoute
    Picker --> BookCall
    SlotsRoute --> CalSvc
    BookRoute --> CalSvc
    CalSvc --> API
```

### Booking paths

| Path | Trigger | Email source |
|---|---|---|
| **UI (primary)** | User clicks slot in `SlotPicker` | Form field at booking time |
| **Agent tools** | Clara calls `book_appointment` | Session data or tool args |

### Booking flow

1. Frontend requests free slots from backend.
2. Backend fetches available slots from Cal.com.
3. User picks a slot.
4. User enters email (and name if needed) in the booking form.
5. Frontend sends booking request.
6. Backend confirms the slot through Cal.com.
7. Booking is stored in session state.

### Notable behavior

If the customer later changes their email after booking, the backend can cancel and recreate the booking (`rebook_with_email`) so that Cal.com sends the confirmation again to the new email.

---

## 11. Submission and markdown generation

After the consultation and booking are finished, the user can submit the request.

```mermaid
sequenceDiagram
    participant FE as Frontend
    participant API as Backend
    participant SF as SummaryFlow
    participant GPT as OpenAI
    participant MD as markdown.py
    participant ST as Storage
    participant MAIL as E-mail provider

    FE->>API: POST /submit
    API->>SF: Run summary generation
    SF->>GPT: Generate summary and recommendations
    GPT-->>SF: summary content
    API->>MD: Build markdown document
    API->>ST: Save markdown file
    API->>MAIL: Studio e-mail (Resend, after save)
    API-->>FE: success + markdown + file path + studio_email_sent
```

The studio notification (`services/studio_notify.py` → `services/email.py`) runs only
after the Markdown is stored and never fails the submit: provider errors, timeouts or
missing config are logged and surface as `studio_email_sent=false`. The mail carries
the rendered summary (HTML + plaintext), the `.md` as attachment and `reply_to` = the
customer's e-mail. A repeated `/submit` for the same session returns the first result
(no second summary, file or mail); a concurrent one gets `409`. Resend additionally
receives an `Idempotency-Key` per session.

**Auto-submit for booked sessions:** a background task started in `main.py` checks every
`AUTO_SUBMIT_CHECK_SECONDS` for sessions that are still `active`, have a Cal.com booking and
have been idle for `AUTO_SUBMIT_IDLE_MINUTES` (default 30). It runs the same pipeline
(`routes._submit_session`) with a note "Automatisch übermittelt" in the Markdown, so the
studio hears about every booking even if the customer never presses submit. A later manual
submit returns the cached result. While a submit runs, `/message`, `/nudge` and `/book`
answer `409`; afterwards `400` – the frontend then fetches the cached submit result and shows
the success screen. If the LLM summary fails, the Markdown is still stored and mailed with a
fallback note instead of the summary. With `STORAGE_BACKEND=none` (default) nothing is stored: the studio
e-mail is the only copy. The submit request makes one attempt; transient errors (network, 409, 429,
5xx) are queued in memory and retried by the sweeper every `AUTO_SUBMIT_CHECK_SECONDS` for
`STUDIO_NOTIFY_RETRY_HOURS` (lost on restart). Final errors (missing key, 401/403/422, e.g. an
unverified sender domain) are not retried: they are logged as ERROR ("request is lost"), and at
startup the backend logs an ERROR if mail settings are missing while `STORAGE_BACKEND=none`.
Deliberately there is no last-resort local copy (decision: nothing is stored). If a configured storage backend fails (e.g. Supabase
unreachable), the Markdown is saved to local disk (`STORAGE_PATH`) and the mail still goes out
(`routes._save_summary`); on a PaaS without a persistent disk that local copy is lost on the
next restart, but the studio mail still carries the summary as attachment. A booked session that expires unsubmitted is logged as a
warning. Limit: in-memory only – a backend restart loses pending sessions.

### Output of submit

- Consultation summary
- Open questions
- Recommended sales focus areas
- Persisted markdown file path

This final document is the handoff artifact for the kitchen studio team.

---

## 12. API surface

| Method | Endpoint | Purpose |
|---|---|---|
| `POST` | `/api/chat/new-session` | Create a new consultation session |
| `POST` | `/api/chat/message` | Send one chat turn |
| `POST` | `/api/chat/message-stream` | Same turn as NDJSON stream: `sentence` events (text + PCM, in order), then `done` (= `/message` response) or `error`; used in voice mode with a live avatar |
| `POST` | `/api/chat/nudge` | Re-engage silent voice user |
| `GET` | `/api/chat/slots` | Fetch free Cal.com appointment slots |
| `POST` | `/api/chat/book` | Confirm slot booking |
| `POST` | `/api/chat/submit` | Submit consultation and generate summary |
| `POST` | `/api/chat/transcribe` | Convert recorded speech to text |
| `POST` | `/api/chat/speak` | Generate TTS audio as MP3 (replay button in text mode) |
| `POST` | `/api/chat/speak-b64` | Generate TTS audio as base64 PCM (avatar) |
| `POST` | `/api/chat/avatar-token` | Create HeyGen avatar session token |
| `GET` | `/api/chat/session/{id}` | Retrieve session details |
| `GET` | `/health` | Health check |

---

## 13. Technology stack

| Area | Technology |
|---|---|
| Frontend | Next.js 16, React, TypeScript, Tailwind CSS |
| Backend | FastAPI, Python, Pydantic |
| AI orchestration | OpenAI GPT + CrewAI Flows |
| Speech-to-text | OpenAI transcription |
| Text-to-speech | OpenAI TTS |
| Avatar | HeyGen LiveAvatar |
| Booking | Cal.com |
| Persistence | None by default (studio e-mail only); local Markdown files or Supabase optional |

---

## 14. Configuration

| Variable | Purpose |
|---|---|
| `OPENAI_API_KEY` | GPT conversation, extraction, TTS, STT |
| `OPENAI_BASE_URL` | Optional OpenAI-compatible LLM server, e.g. Ollama (read by the OpenAI SDK; see `docs/SETUP_OPEN_SOURCE.md`) |
| `MODEL` | Main agent model (default `gpt-5.6-terra`) |
| `EXTRACTION_MODEL` | Data extraction model |
| `OPENAI_TIMEOUT_SECONDS` | Timeout per OpenAI request (default 120) |
| `TTS_MODEL`, `TTS_VOICE`, `TTS_INSTRUCTIONS` | Text-to-speech settings (default voice `marin`, German speaking-style instructions; `off` sends none) |
| `TTS_BASE_URL`, `TTS_API_KEY`, `STT_BASE_URL`, `STT_API_KEY` | Separate OpenAI-compatible speech servers (default: the OpenAI settings) |
| `STT_MODEL`, `STT_LANGUAGE` | Speech-to-text (default language `de`) |
| `CAL_API_KEY`, `CAL_EVENT_TYPE_ID`, `CAL_USERNAME`, `CAL_API_URL` | Cal.com integration |
| `CAL_TIME_ZONE` | Default timezone for slots, slot labels and Markdown timestamps |
| `CAL_LANGUAGE` | Language of Cal.com's own customer mails (default `de`) |
| `HEYGEN_API_KEY`, `HEYGEN_AVATAR_ID` | LiveAvatar session |
| `CORS_ORIGINS` | Allowed frontend origins |
| `NEXT_PUBLIC_API_URL` | Frontend → backend URL |
| `STORAGE_BACKEND` | `none` (default: summary only e-mailed, nothing stored), `local` or `supabase` |
| `CHAT_SESSION_TTL_SECONDS` | Session expiry (default 7200) |
| `EMAIL_PROVIDER` | E-mail API provider (default `resend`) |
| `RESEND_API_KEY` | Resend API key (secret) |
| `EMAIL_FROM` | Sender, e.g. `Clara <onboarding@resend.dev>` (test sender only delivers to the Resend account owner) |
| `STUDIO_NOTIFY_EMAIL` | Recipient(s) of the studio summary mail, comma-separated (`a@x.de,b@y.de`); unset = no mail |
| `STUDIO_NOTIFY_ENABLED` | `true`/`false` switch for the studio mail (default `true`) |
| `AUTO_SUBMIT_IDLE_MINUTES` | Auto-submit booked sessions after this idle time (default 30, `0` = off) |
| `AUTO_SUBMIT_CHECK_SECONDS` | Interval of the background sweeper: auto-submit + studio-mail retries (default 60) |
| `STUDIO_NOTIFY_RETRY_HOURS` | How long failed studio mails are retried in memory (default 24) |
| `RATE_LIMIT_ENABLED`, `RATE_LIMIT_TRUST_PROXY` | Per-IP rate limiting on/off; trust `X-Real-IP` only behind a reverse proxy that sets it (e.g. Railway) |
| `RATE_LIMIT_<ROUTE>` | Per-route override, e.g. `RATE_LIMIT_NEW_SESSION=5/minute,30/day` (`services/ratelimit.py`) |
| `MAX_MESSAGE_CHARS`, `MAX_MESSAGES_PER_SESSION`, `MAX_TTS_CHARS`, `MAX_AUDIO_BYTES` | Size limits (2000 / 60 / 1500 / 5 MB) |
| `CREWAI_DISABLE_TELEMETRY`, `CREWAI_TRACING_ENABLED` | Default `true` / `false` (set in `main.py`) |
| `NEXT_PUBLIC_IMPRINT_URL`, `NEXT_PUBLIC_PRIVACY_URL` | Legal links in footer and voice notice (build time) |
| `NEXT_PUBLIC_AVATAR_IDLE_MS` | Avatar idle disconnect (build time, default 5 min) |
| `NEXT_PUBLIC_AVATAR_PROVIDER` | Avatar in voice mode: `heygen` (default), `livetalking` or `none` (build time) |
| `NEXT_PUBLIC_LIVETALKING_URL` | LiveTalking server for `livetalking` (build time, default `http://localhost:8030`) |
| `NEXT_PUBLIC_LIVETALKING_STUN` | STUN server for LiveTalking WebRTC (build time; empty = Google STUN, `none` = no STUN) |
| `NEXT_PUBLIC_SPEECH_PROVIDER` | Voice-mode privacy notice: speech-to-text at `openai` (default) or `local` (build time) |
| `NEXT_PUBLIC_VOICE_SILENCE_MS` | Voice mode: speech pause that ends the customer's turn (build time, default 1000 ms) |

---

## 15. Architectural strengths

This architecture has several strong design properties:

### Clear separation of concerns

- Frontend focuses on UX and media handling.
- Backend focuses on orchestration and integrations.
- External APIs are isolated in service modules.

### Extensibility

- Storage can be swapped from local filesystem to cloud.
- Session manager can later be replaced with a database-backed implementation.
- Avatar and booking integrations are modular.

### Multi-modal consistency

Both chat mode and voice mode use the same session, same backend flow, and same structured data model.

### Good performance choices

- TTS caching avoids repeated generation latency.
- TTS pre-warming improves first session responsiveness.
- Extraction and TTS run in parallel on each message.
- Avatar audio delivery is paced to reduce dropouts.

---

## 16. Architectural limitations to be aware of

### In-memory sessions

Sessions are currently stored only in memory. If the backend restarts, active sessions are lost.

### Single backend instance assumption

The current `SessionManager` is local-process memory, so scaling across multiple instances would require shared storage.

### External API dependency

The experience depends on availability of:

- OpenAI
- Cal.com
- HeyGen

### Mixed orchestration model

The live conversation (`/message`, `/message-stream`) uses direct OpenAI calls so that reply, extraction and TTS can run concurrently. CrewAI is used for the submit step (`SummaryFlow`). It is a natural extension point for multi-step agent workflows, but new steps on the hot path should keep latency in mind.

---

## 17. Summary

This project is a modular AI consultation platform with:

- A Next.js frontend for text and voice user interaction
- A FastAPI backend for session management and orchestration
- OpenAI for conversation, extraction, STT, and TTS
- HeyGen for avatar-based voice delivery
- Cal.com for appointment booking
- Markdown output for final internal business handoff

Conceptually, the system works like this:

1. Start a session.
2. Talk or type with Clara.
3. Extract structured kitchen consultation data in parallel.
4. Guide the user through a controlled funnel.
5. Book an appointment through Cal.com.
6. Submit the request and generate a markdown business summary.
