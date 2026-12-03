---
name: dev-up
description: Start the local stack (FastAPI backend on :8010, Next.js frontend on :3000) and confirm both are healthy. Use when local servers are needed for testing.
disable-model-invocation: false
---

1. Check if already running: `curl -s localhost:8010/health` and `curl -s -o /dev/null -w "%{http_code}" localhost:3000`.
2. Backend (if down) – run in background:
   `cd backend && source venv/bin/activate && uvicorn app.main:app --host 127.0.0.1 --port 8010 --workers 1`
   Never kill a process you did not start. If `venv` is missing, tell the user and propose `python -m venv venv && pip install -r requirements.txt` (ask before installing).
3. Frontend (if down) – run in background: `cd frontend && npm run dev`.
4. Wait until `/health` returns `{"status":"ok"}` and :3000 returns 200 (max ~60 s), then report URLs.
5. Never print `.env` contents. If a required env var seems missing, name the variable only.
