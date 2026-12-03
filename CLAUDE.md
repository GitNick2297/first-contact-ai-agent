# First Contact AI Agent ("Clara")

A customer lands on the page, talks or types with **Clara**, the app collects kitchen
project data, books a real **Cal.com** appointment, and on submit sends a Markdown summary
to the studio.

Code identifiers, comments and commit messages: English.
**Product language is German**: UI copy, Clara's prompts and replies, welcome/nudge texts,
STT (`de`), TTS, date/time/currency formats (`de-DE`, 24 h, EUR), Markdown summary, studio
e-mail, Cal.com attendee language. Customers are addressed formally ("Sie"). JSON/field keys
and API routes stay English.

## Layout
| Path | What | Run |
|---|---|---|
| `backend/` | FastAPI (Python 3.10–3.12), port 8010 locally | `cd backend && source venv/bin/activate && uvicorn app.main:app --host 127.0.0.1 --port 8010 --workers 1` |
| `frontend/` | Next.js 16 / React 19 / Tailwind v4 / shadcn, port 3000 | `cd frontend && npm run dev` |
| `ARCHITECTURE_OVERVIEW.md` | Full architecture with diagrams – read the relevant section before larger changes | – |

Sub-folder rules: @backend/CLAUDE.md and @frontend/CLAUDE.md (frontend: Next.js 16 has breaking changes – read `node_modules/next/dist/docs/` first).

## Request flow (hot path)
`page.tsx` → `ChatContainer` → `lib/api.ts` (`NEXT_PUBLIC_API_URL`) → `backend/app/api/routes.py`
- `/new-session` welcome (+TTS) · `/message` (or `/message-stream`) reply → extraction ∥ TTS → progress → guided UI
- `/slots`, `/book` → `services/calcom.py` (Cal.com v2, **per-endpoint `cal-api-version` headers – never unify them**)
- `/submit` → `agents/flow.py::SummaryFlow` → `services/markdown.py` → `services/storage.py` (none | local | supabase) → `services/studio_notify.py`
- `/transcribe` (OpenAI STT), `/speak` (MP3), `/speak-b64` (PCM for HeyGen LiveAvatar), `/avatar-token` (HeyGen LiveAvatar)
- Funnel order: Name → Space → Style → Wishes → Budget → Slot + e-mail form → Cal.com booking → Submit

## Commands
- Backend tests: `cd backend && python -m pytest -q` (put new tests in `backend/tests/`, mock all external HTTP)
- Backend syntax/lint: `python -m compileall -q backend/app` · `ruff check backend/app` (if ruff installed)
- Frontend: `cd frontend && npm run lint && npx tsc --noEmit && npm run build`
- Health: `curl -s localhost:8010/health`
- Avoid `uvicorn --reload`: every reload wipes the in-memory sessions.
- Live E2E (creates a REAL Cal.com booking and cancels it afterwards): `cd backend && python e2e_cal_test.py`

## Non-negotiables
1. **Secrets:** never read, print, echo or commit `backend/.env` or `frontend/.env.local`. Only reference variable *names*. New vars → add to `backend/.env.example` / `frontend/.env.example` and to ARCHITECTURE_OVERVIEW §14.
2. **Side-effect safety:** external calls (OpenAI, Cal.com, HeyGen, e-mail) must not crash the user flow. Follow the existing pattern (`_synthesize_or_none`, `CalComError`, `EmailError`): catch, log with `logger`, degrade gracefully.
3. **Blocking I/O** in async routes goes through `asyncio.to_thread(...)` (see routes.py). Prefer `httpx` for new HTTP clients.
4. **Config via env**, with sane defaults; no hard-coded e-mails, URLs, keys or IDs in code.
5. **No real side effects in tests:** no real bookings, mails or OpenAI calls in automated tests – mock them.
6. Small, reviewable diffs. Don't rename public API routes / response fields (frontend types in `frontend/src/types/index.ts` mirror `backend/app/models/schemas.py` – change both together).
7. Before saying "done": run the relevant checks above and report actual results. If something can't be verified (missing key, external service), say so explicitly.

## Known constraints
- Sessions are **in-memory** (`services/session.py`) → exactly one backend instance; a restart loses active sessions.
- `STORAGE_BACKEND=none` (code default): summaries are only e-mailed to the studio; failed mails are retried in memory only. `local` writes to `backend/data/requests/` (recommended for development), `supabase` is optional.
- `CORS_ORIGINS` (backend) and `NEXT_PUBLIC_API_URL` (frontend, baked in at build time) must match the deployed domains.
- Many PaaS block outbound SMTP → e-mail goes through an HTTP API (Resend), not SMTP.

## Workflow
- Non-trivial task: plan first, then implement, then delegate review to the `code-reviewer` subagent and verification to the `verifier` subagent.
- Skills: `/dev-up` (start stack + health), `/verify` (full check suite), `/ship-check` (production readiness audit).
- Git: work on a feature branch, conventional commits (`feat:`, `fix:`, `chore:` …). Never force-push.
