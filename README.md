# First Contact AI Agent

An AI agent for the first contact between a customer and a business. The reference
scenario is a kitchen studio: the customer talks (voice + video avatar) or types with
**Clara**, who collects the key facts of the kitchen project, books a real consultation
appointment in **Cal.com** and, on submit, hands a Markdown summary to the studio.

The product language is **German** (UI, prompts, speech, summary). The code, comments and
this documentation are in English.

| Area | Technology |
|---|---|
| Frontend | Next.js 16, React 19, TypeScript, Tailwind CSS v4, shadcn/ui |
| Backend | Python 3.12, FastAPI, Pydantic v2 |
| LLM | OpenAI (conversation, data extraction, summary); CrewAI Flow for the summary step |
| Speech | OpenAI `gpt-4o-transcribe` (speech-to-text), `gpt-4o-mini-tts` (text-to-speech) |
| Avatar | HeyGen LiveAvatar (optional) |
| Booking | Cal.com API v2 |
| E-mail | Resend HTTP API (optional) |

For the full architecture with diagrams see [ARCHITECTURE_OVERVIEW.md](ARCHITECTURE_OVERVIEW.md).

> **No budget for OpenAI or HeyGen?** [docs/FREE_SETUP.md](docs/FREE_SETUP.md) shows how to
> run Clara with a local open-weight model (Ollama), local speech (Speaches) and without the
> video avatar.

**Author:** Nick Tugarin · **License:** [Apache License 2.0](LICENSE)

---

## 1. Prerequisites

Install once:

- **Python 3.12** (tested; 3.10/3.11 should work, 3.13+ is untested) – check with `python3.12 --version`
- **Node.js 20.9 or newer** – check with `node --version`
- **git**

Accounts and keys:

| Service | Needed for | Required? |
|---|---|---|
| [OpenAI](https://platform.openai.com/api-keys) | Clara's replies, speech, summary | **Yes** – or free and local, see [docs/FREE_SETUP.md](docs/FREE_SETUP.md) |
| [Cal.com](https://cal.com) | Free slots and the booking – the conversation only finishes with a booking | **Yes**, for the full flow |
| [HeyGen LiveAvatar](https://www.liveavatar.com) | Video avatar in voice mode | No – without it, voice mode plays the speech in the browser |
| [Resend](https://resend.com) | E-mail of the summary to the studio | No – with `STORAGE_BACKEND=local` summaries are written to disk |

---

## 2. Setup, step by step

All commands are run from the project root (the folder containing this README) unless
stated otherwise. On Windows use `venv\Scripts\activate` instead of `source venv/bin/activate`.

### Step 1 – Get the code

```bash
git clone <repository-url> first-contact-ai-agent
cd first-contact-ai-agent
```

### Step 2 – Install the backend

```bash
cd backend
python3.12 -m venv venv
source venv/bin/activate
python -m pip install -r requirements-dev.txt
cd ..
```

`requirements-dev.txt` installs the runtime dependencies plus `pytest`. The first install
takes a few minutes (CrewAI pulls in many packages).

### Step 3 – Install the frontend

```bash
cd frontend
npm ci
cd ..
```

### Step 4 – Create the configuration files

```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local
```

Never commit these two files – they are listed in `.gitignore`.

### Step 5 – Fill in `backend/.env`

Open `backend/.env` in an editor and set at least:

| Variable | Where to get it |
|---|---|
| `OPENAI_API_KEY` | OpenAI dashboard → API keys |
| `CAL_API_KEY` | Cal.com → Settings → Developer → API keys |
| `CAL_EVENT_TYPE_ID` | Cal.com → Event Types → open the event type that customers should book; the number in the browser URL (`…/event-types/123456`) is the ID |
| `CAL_USERNAME` | Your Cal.com username (the part after `cal.com/` in your public booking link); Cal.com needs it to book an event type by its slug |

Leave `STORAGE_BACKEND=local` for development: every submitted consultation is then saved
as a Markdown file in `backend/data/requests/`.

Optional:

- **Video avatar:** `HEYGEN_API_KEY`, `HEYGEN_AVATAR_ID`
- **Studio e-mail:** `RESEND_API_KEY`, `EMAIL_FROM`, `STUDIO_NOTIFY_EMAIL`. With the Resend
  test sender `onboarding@resend.dev`, mails are only delivered to the address of your own
  Resend account.
- **Model:** `MODEL` and `EXTRACTION_MODEL` (both empty = `gpt-5.6-terra`, independently of each
  other – if you change `MODEL` because your account lacks access, set `EXTRACTION_MODEL` too)

Every variable is explained in `backend/.env.example` and in
[ARCHITECTURE_OVERVIEW.md §14](ARCHITECTURE_OVERVIEW.md#14-configuration).

`frontend/.env.local` works unchanged for local development
(`NEXT_PUBLIC_API_URL=http://localhost:8010`).

### Step 6 – Start the backend (terminal 1)

```bash
cd backend
source venv/bin/activate
uvicorn app.main:app --host 127.0.0.1 --port 8010 --workers 1
```

Check in a second terminal:

```bash
curl -s localhost:8010/health
# {"status":"ok"}
```

Always start the backend from inside `backend/` – that is where it reads `.env` from.

### Step 7 – Start the frontend (terminal 2)

```bash
cd frontend
npm run dev
```

Open <http://localhost:3000>, choose **text** or **voice** mode and talk to Clara.
Voice mode needs microphone permission; browsers only allow it on `localhost` or HTTPS.

### Step 8 – Run the tests

```bash
cd backend && source venv/bin/activate && python -m pytest -q
cd ../frontend && npm run lint && npx tsc --noEmit && npm run build
```

The backend tests mock every external service: they need no API keys and create no
bookings, e-mails or OpenAI costs.

### Shortcut: `make`

On macOS/Linux the `Makefile` wraps the steps above:

```bash
make setup      # steps 2–4
make backend    # step 6
make frontend   # step 7
make test       # step 8
```

---

## 3. How a conversation works

1. `POST /api/chat/new-session` – Clara greets the customer (with speech in voice mode).
2. `POST /api/chat/message` (text) or `/message-stream` (voice, sentence by sentence) – Clara
   replies; in parallel a second LLM call extracts structured data (name, space, style,
   wishes, budget) that appears live in the side panel.
3. Funnel: **Name → Space → Style → Wishes → Budget → appointment**. Chips and a budget
   slider are offered for the matching questions.
4. Booking: the customer picks a slot and enters name + e-mail (`POST /api/chat/book`), or
   Clara books via an LLM tool call. Cal.com sends the confirmation mail to the customer.
5. `POST /api/chat/submit` – a CrewAI `SummaryFlow` writes the summary, which is rendered as
   Markdown and stored and/or e-mailed to the studio. Booked sessions that are never
   submitted are submitted automatically after `AUTO_SUBMIT_IDLE_MINUTES`.

## 4. Where to change things

| What | File |
|---|---|
| Clara's behaviour, question order, summary prompt | `backend/app/agents/prompts.py` |
| Chip options and slider per question (`TOPIC_DETECTION_MAP`) | `backend/app/agents/prompts.py` |
| Reply generation, calendar tools, extraction, progress | `backend/app/agents/flow.py` |
| Fixed backend texts (welcome, errors, confirmations) | `backend/app/texts.py` |
| Fixed frontend texts | `frontend/src/lib/texts.ts` |
| Fields that are collected | `backend/app/models/schemas.py` **and** `frontend/src/types/index.ts` (keep in sync) |
| Layout of the studio summary | `backend/app/services/markdown.py` |
| API endpoints | `backend/app/api/routes.py` |

`backend/tests/test_no_english.py` fails if English words slip into customer-facing texts,
and `test_localization.py` checks that the welcome texts still contain the phrases the
frontend intro tour looks for.

## 5. Project structure

```text
first-contact-ai-agent/
├── backend/
│   ├── app/                  # FastAPI application (see ARCHITECTURE_OVERVIEW.md §2)
│   ├── tests/                # pytest suite, all external calls mocked
│   ├── scripts/              # Manual helper: send one test summary e-mail
│   ├── e2e_cal_test.py       # Live check: real Cal.com booking, cancelled afterwards
│   ├── e2e_tools_test.py     # Live check: agent books via tool call, cancelled afterwards
│   ├── data/requests/        # Summaries with STORAGE_BACKEND=local (git-ignored)
│   └── .env.example
├── frontend/
│   ├── src/                  # Next.js app (components, hooks, API client, texts)
│   └── .env.example
├── docs/FREE_SETUP.md        # Guide: run without paid services (Ollama, Speaches)
├── .claude/                  # Optional Claude Code setup: review/verify agents, safety hooks
├── ARCHITECTURE_OVERVIEW.md
├── CLAUDE.md                 # Working rules for Claude Code (also a good summary for humans)
├── LICENSE / NOTICE          # Apache 2.0
└── Makefile
```

The `e2e_*.py` scripts are **not** part of the test suite: they call the real services and
create a real Cal.com booking (which they cancel again). Run them only with a test calendar.

## 6. Known limitations

- **Sessions live in memory.** A backend restart ends all running conversations, and the
  backend must run as exactly one process (`--workers 1`).
- **Retries of failed studio e-mails are in memory too** and are lost on restart.
- **Rate limits are per IP and in memory** (`backend/app/services/ratelimit.py`); disable
  them for load tests with `RATE_LIMIT_ENABLED=false`.

## 7. Deployment notes

The app has been run with the frontend and backend as two services on a PaaS (Railway;
`backend/railpack.json` holds the start command). For any host:

- Backend start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1`
- Set `CORS_ORIGINS` (backend) to the frontend URL and `NEXT_PUBLIC_API_URL` (frontend) to
  the backend URL. `NEXT_PUBLIC_*` values are inlined at build time – rebuild after a change.
- Use HTTPS (microphone and WebRTC need a secure context).
- The filesystem of most PaaS is ephemeral: use the studio e-mail (`STORAGE_BACKEND=none`)
  or `supabase` instead of `local`.
- Behind a proxy that sets `X-Real-IP`, set `RATE_LIMIT_TRUST_PROXY=true`.
- Set `NEXT_PUBLIC_IMPRINT_URL` and `NEXT_PUBLIC_PRIVACY_URL` for a public deployment.

## 8. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| Frontend shows "server unreachable" | Backend not running on port 8010, or `NEXT_PUBLIC_API_URL` wrong (restart `npm run dev` after changing it) |
| Clara does not answer, backend log shows an OpenAI error | `OPENAI_API_KEY` missing/invalid, or the account has no access to the configured `MODEL` |
| Calendar shows an error | `CAL_API_KEY` or `CAL_EVENT_TYPE_ID` missing/wrong; the backend log names the variable |
| Avatar shows "Fehler" in voice mode | `HEYGEN_API_KEY` / `HEYGEN_AVATAR_ID` not set – expected without HeyGen; speech is played in the browser instead |
| Submit works but no summary arrives | With `STORAGE_BACKEND=local` look in `backend/data/requests/`; for e-mail, search the backend log for `Studio e-mail` and check `RESEND_API_KEY`, `EMAIL_FROM`, `STUDIO_NOTIFY_EMAIL` |
| `pip install` fails | Check `python --version` inside the venv – use Python 3.12 |
| `python3.12 -m venv venv` fails with an `ensurepip` error | Some Python builds (e.g. tool-managed ones) ship without `ensurepip`; use a Python 3.12 from python.org or Homebrew and create the venv again with `--clear` |
| Port 8010 already in use | Start the backend on another port and set `NEXT_PUBLIC_API_URL` accordingly |

## 9. License

Copyright 2026 Nick Tugarin. Licensed under the [Apache License, Version 2.0](LICENSE).
Contributions are welcome via pull requests.
