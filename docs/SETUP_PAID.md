# Setup guide – original version (OpenAI, HeyGen, Cal.com)

This guide sets up the app exactly as it was built: OpenAI for conversation and speech,
HeyGen LiveAvatar for the live video avatar, Cal.com for bookings and Resend for the studio
e-mail. It assumes no prior experience with Python or Node.js.

Want to run it without paid services? See [SETUP_OPEN_SOURCE.md](SETUP_OPEN_SOURCE.md).

**Time needed:** about 45 minutes, most of it for creating the accounts.

---

## Overview

| Step | What you do |
|---|---|
| 1 | Install Python, Node.js and git |
| 2 | Create the accounts and copy the keys |
| 3 | Download the code |
| 4 | Install the backend |
| 5 | Install the frontend |
| 6 | Enter your keys |
| 7 | Start the app |
| 8 | Test the conversation |
| 9 | Run the automated tests (optional) |

Commands are typed into a terminal: on macOS the app **Terminal**, on Windows **PowerShell**.
A line starting with `#` is a comment, not a command.

---

## Step 1 – Install the tools

You need three programs. Check first whether they are already installed:

```bash
python3.12 --version   # Windows: py -3.12 --version
node --version
git --version
```

| Program | Required version | Download |
|---|---|---|
| Python | 3.12 | <https://www.python.org/downloads/> (macOS also: `brew install python@3.12`) |
| Node.js | 20.9 or newer (LTS) | <https://nodejs.org/> |
| git | any | <https://git-scm.com/downloads> (included on macOS with the Xcode command line tools) |

On Windows, tick **"Add python.exe to PATH"** in the Python installer.

---

## Step 2 – Create the accounts

Keep a text file open and paste each key into it as you go. **Never share or commit these keys.**

### 2.1 OpenAI (required)

Used for Clara's replies, data extraction, speech recognition and speech output.

1. Sign up at <https://platform.openai.com>.
2. **Settings → Billing:** add a payment method and some credit. Set a monthly limit under
   **Limits** so costs can't run away.
3. **API keys → Create new secret key.** Copy the key (starts with `sk-`) – it is shown only once.

Cost: usually a few cents per conversation, more in voice mode.

### 2.2 Cal.com (required)

Customers book a real appointment; the conversation can only be finished with a booking.

1. Sign up at <https://cal.com>.
2. **Event Types → New:** create the appointment customers should book (e.g. "Küchenberatung",
   60 minutes) and set your availability.
3. Open the event type. The number at the end of the browser address
   (`…/event-types/123456`) is the **event type ID**.
4. Your **username** is the part after `cal.com/` in your public booking link.
5. **Settings → Developer → API keys → Add:** copy the **API key**.

Cal.com sends the confirmation e-mail to the customer itself.

### 2.3 HeyGen LiveAvatar (optional – live video avatar)

Without it, voice mode still works: Clara's voice is played in the browser, just without video.
In that case set `NEXT_PUBLIC_AVATAR_PROVIDER=none` in `frontend/.env.local` (step 6), so the
avatar panel shows a picture of Clara instead of an error.

1. Sign up at <https://www.liveavatar.com> (a HeyGen product; video minutes are billed by plan).
2. Create an **API key** in the dashboard and copy it.
3. Choose an avatar and copy its **avatar ID**.

### 2.4 Resend (optional – summary e-mail to the studio)

Without it, summaries are saved as files on your computer (`backend/data/requests/`).

1. Sign up at <https://resend.com> (free tier: 3,000 mails per month).
2. **API Keys → Create API Key:** copy the key (starts with `re_`).
3. For testing, use the sender `Clara <onboarding@resend.dev>` – it only delivers to the e-mail
   address of your Resend account. For real use, verify your own domain under **Domains**.

---

## Step 3 – Download the code

```bash
git clone https://github.com/GitNick2297/first-contact-ai-agent.git
cd first-contact-ai-agent
```

All following commands start in this folder unless stated otherwise.

---

## Step 4 – Install the backend

```bash
cd backend
python3.12 -m venv venv           # Windows: py -3.12 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
python -m pip install -r requirements-dev.txt
cd ..
```

The first install takes a few minutes. When the virtual environment is active, the terminal
prompt starts with `(venv)`.

## Step 5 – Install the frontend

```bash
cd frontend
npm ci
cd ..
```

## Step 6 – Enter your keys

Create the two configuration files from the templates:

```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local
```

(Windows PowerShell: `Copy-Item backend\.env.example backend\.env` and
`Copy-Item frontend\.env.example frontend\.env.local`.)

Open `backend/.env` in a text editor and fill in:

```dotenv
OPENAI_API_KEY=sk-...

CAL_API_KEY=cal_...
CAL_EVENT_TYPE_ID=123456
CAL_USERNAME=your-username

# optional: live avatar
HEYGEN_API_KEY=...
HEYGEN_AVATAR_ID=...

# optional: studio e-mail
RESEND_API_KEY=re_...
EMAIL_FROM=Clara <onboarding@resend.dev>
STUDIO_NOTIFY_EMAIL=you@example.com
```

Leave everything else as it is. Each variable is explained in the file itself and in
[ARCHITECTURE_OVERVIEW.md §14](../ARCHITECTURE_OVERVIEW.md#14-configuration).

`frontend/.env.local` needs no changes for running on your own computer, except
`NEXT_PUBLIC_AVATAR_PROVIDER=none` if you skipped HeyGen.

**These files contain your keys. Never commit or share them** (git already ignores them).

---

## Step 7 – Start the app

You need two terminal windows.

**Terminal 1 – backend:**

```bash
cd backend
source venv/bin/activate          # Windows: venv\Scripts\activate
uvicorn app.main:app --host 127.0.0.1 --port 8010 --workers 1
```

Wait for `Application startup complete`. Leave this window open.

**Terminal 2 – frontend:**

```bash
cd frontend
npm run dev
```

Wait for `Ready`. Leave this window open too.

Check the backend in a browser: <http://localhost:8010/health> should show `{"status":"ok"}`.

On macOS/Linux, `make backend` and `make frontend` (from the project folder) do the same.

## Step 8 – Test the conversation

1. Open <http://localhost:3000>.
2. Choose **Chatmodus** (text) or **Sprachmodus** (voice; allow the microphone).
3. Answer Clara's questions: name, room, style, wishes, budget.
4. Pick a slot in the calendar, enter name and e-mail, book. The booking appears in your
   Cal.com account and the confirmation mail arrives.
5. Check the summary and click **Absenden**. The studio receives the e-mail (or, without
   Resend, the file appears in `backend/data/requests/`).
6. Cancel the test booking in Cal.com.

To stop the app, press `Ctrl+C` in both terminals.

## Step 9 – Automated tests (optional)

```bash
cd backend && source venv/bin/activate && python -m pytest -q
cd ../frontend && npm run lint && npx tsc --noEmit && npm run build
```

The backend tests need no keys and cause no costs: every external service is simulated.

---

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `python3.12: command not found` | Python 3.12 is not installed or not on the PATH – repeat step 1 |
| `python3.12 -m venv venv` fails with an `ensurepip` error | Some Python builds ship without `ensurepip`; install Python 3.12 from python.org or Homebrew and run the command again with `--clear` |
| The page says the server is unreachable | Terminal 1 is not running, or it was started outside `backend/` (it reads `.env` from the current folder) |
| Clara doesn't answer; backend log shows an OpenAI error | Key missing/wrong, no credit, or no access to the model – set `MODEL` to a model your account can use (and `EXTRACTION_MODEL` too) |
| Calendar shows an error | `CAL_API_KEY`, `CAL_EVENT_TYPE_ID` or `CAL_USERNAME` wrong; the backend log names the missing variable |
| Avatar shows "Fehler" | `HEYGEN_API_KEY` / `HEYGEN_AVATAR_ID` missing or wrong – voice still works without video |
| No studio e-mail | Search the backend log for `Studio e-mail`; with the test sender, mail only goes to your own Resend address |
| Microphone doesn't work | Browsers only allow the microphone on `localhost` or HTTPS; check the browser's site permissions |
| Port 8010 is already in use | Start the backend with `--port 8012` and set `NEXT_PUBLIC_API_URL=http://localhost:8012` in `frontend/.env.local`, then restart `npm run dev` |

For a public deployment see [README.md → Deployment notes](../README.md#6-deployment-notes).
