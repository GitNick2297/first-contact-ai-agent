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
| Avatar | HeyGen LiveAvatar, LiveTalking (self-hosted) or none |
| Booking | Cal.com API v2 |
| E-mail | Resend HTTP API (optional) |

For the full architecture with diagrams see [ARCHITECTURE_OVERVIEW.md](ARCHITECTURE_OVERVIEW.md).

## Screenshots

**Voice mode** – live video avatar (HeyGen LiveAvatar); the side panel fills in while Clara talks:

![Voice mode with live avatar](docs/screenshots/02-voice-avatar.jpg)

| Choosing voice or chat | Chat with quick-reply chips |
|---|---|
| ![Mode selection](docs/screenshots/01-mode-select.jpg) | ![Chat mode with style chips](docs/screenshots/03-chat-style.jpg) |
| **Budget slider** | **Booking a real Cal.com slot** |
| ![Budget slider](docs/screenshots/04-chat-budget.jpg) | ![Slot picker](docs/screenshots/05-booking.jpg) |

**Author:** Nick Tugarin · **License:** [Apache License 2.0](LICENSE)

---

## 1. Getting started

There are two step-by-step guides. Pick one:

| Guide | Uses | For whom |
|---|---|---|
| [**docs/SETUP_PAID.md**](docs/SETUP_PAID.md) | OpenAI, HeyGen LiveAvatar, Cal.com, Resend | The original version: fastest replies, best quality, pay per use |
| [**docs/SETUP_OPEN_SOURCE.md**](docs/SETUP_OPEN_SOURCE.md) | Ollama, Speaches, LiveTalking (or no avatar), local files | No paid AI services; runs on your own hardware, live avatar needs an NVIDIA GPU |

Both use the same code; only the configuration differs, and parts can be mixed.

**Short version** for experienced users (Python 3.12, Node.js ≥ 20.9):

```bash
make setup                      # venv + pip install, npm ci, copies the .env templates
# fill in backend/.env (and optionally frontend/.env.local), then in two terminals:
make backend                    # FastAPI on http://localhost:8010
make frontend                   # Next.js on http://localhost:3000
make test                       # all checks (no keys needed, external calls mocked)
```

### Choosing the avatar

`NEXT_PUBLIC_AVATAR_PROVIDER` in `frontend/.env.local` (build time):

| Value | Voice mode shows |
|---|---|
| `heygen` (default) | HeyGen LiveAvatar video (needs `HEYGEN_API_KEY`, `HEYGEN_AVATAR_ID` in the backend) |
| `livetalking` | Self-hosted LiveTalking video at `NEXT_PUBLIC_LIVETALKING_URL` (**untested**, see the open-source guide) |
| `none` | A picture of Clara; her voice is played in the browser |

If the avatar can't connect, voice mode keeps working with browser playback.

---

## 2. How a conversation works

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

## 3. Where to change things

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

## 4. Project structure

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
├── docs/
│   ├── screenshots/          # Images used in this README
│   ├── SETUP_PAID.md         # Setup guide: original version (OpenAI, HeyGen)
│   └── SETUP_OPEN_SOURCE.md  # Setup guide: open source (Ollama, Speaches, LiveTalking)
├── .claude/                  # Optional Claude Code setup: review/verify agents, safety hooks
├── ARCHITECTURE_OVERVIEW.md
├── CLAUDE.md                 # Working rules for Claude Code (also a good summary for humans)
├── LICENSE / NOTICE          # Apache 2.0
└── Makefile
```

The `e2e_*.py` scripts are **not** part of the test suite: they call the real services and
create a real Cal.com booking (which they cancel again). Run them only with a test calendar.

## 5. Known limitations

- **Sessions live in memory.** A backend restart ends all running conversations, and the
  backend must run as exactly one process (`--workers 1`).
- **Retries of failed studio e-mails are in memory too** and are lost on restart.
- **Rate limits are per IP and in memory** (`backend/app/services/ratelimit.py`); disable
  them for load tests with `RATE_LIMIT_ENABLED=false`.

## 6. Deployment notes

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

## 7. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| Frontend shows "server unreachable" | Backend not running on port 8010, or `NEXT_PUBLIC_API_URL` wrong (restart `npm run dev` after changing it) |
| Clara does not answer, backend log shows an OpenAI error | `OPENAI_API_KEY` missing/invalid, or the account has no access to the configured `MODEL` |
| Calendar shows an error | `CAL_API_KEY` or `CAL_EVENT_TYPE_ID` missing/wrong; the backend log names the variable |
| Avatar shows "Fehler" in voice mode | HeyGen: `HEYGEN_API_KEY` / `HEYGEN_AVATAR_ID` not set; LiveTalking: server not reachable. Speech is played in the browser instead; set `NEXT_PUBLIC_AVATAR_PROVIDER=none` to hide the avatar |
| Submit works but no summary arrives | With `STORAGE_BACKEND=local` look in `backend/data/requests/`; for e-mail, search the backend log for `Studio e-mail` and check `RESEND_API_KEY`, `EMAIL_FROM`, `STUDIO_NOTIFY_EMAIL` |
| `pip install` fails | Check `python --version` inside the venv – use Python 3.12 |
| `python3.12 -m venv venv` fails with an `ensurepip` error | Some Python builds (e.g. tool-managed ones) ship without `ensurepip`; use a Python 3.12 from python.org or Homebrew and create the venv again with `--clear` |
| Port 8010 already in use | Start the backend on another port and set `NEXT_PUBLIC_API_URL` accordingly |

## 8. License

Copyright 2026 Nick Tugarin. Licensed under the [Apache License, Version 2.0](LICENSE).
Contributions are welcome via pull requests.
