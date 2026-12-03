# Shortcuts for local development (macOS/Linux). Step-by-step guides: docs/SETUP_PAID.md, docs/SETUP_OPEN_SOURCE.md.
.PHONY: setup backend frontend test

VENV := backend/venv
PYTHON ?= python3.12

setup:
	$(PYTHON) -m venv $(VENV)
	$(VENV)/bin/python -m pip install -r backend/requirements-dev.txt
	cd frontend && npm ci
	test -f backend/.env || cp backend/.env.example backend/.env
	test -f frontend/.env.local || cp frontend/.env.example frontend/.env.local
	@echo "Done. Now fill in backend/.env (at least OPENAI_API_KEY and the CAL_* values)."

backend:
	cd backend && venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8010 --workers 1

frontend:
	cd frontend && npm run dev

test:
	cd backend && venv/bin/python -m pytest -q
	cd frontend && npm run lint && npx tsc --noEmit && npm run build
