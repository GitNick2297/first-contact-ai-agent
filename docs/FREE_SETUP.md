# Running First Contact AI Agent without paid services

The default setup (see [README.md](../README.md)) uses OpenAI for the language model and
speech, and HeyGen LiveAvatar for the video avatar. This guide replaces both with free,
open-source software running on your own machine. Nothing leaves your computer except the
calendar calls, which is also useful for research with sensitive conversation data.

| Component | Default (paid) | Free alternative | Status |
|---|---|---|---|
| Language model (replies, extraction, summary) | OpenAI API | [Ollama](https://ollama.com) with an open-weight model | Tested end to end |
| Video avatar | HeyGen LiveAvatar | No avatar: voice mode plays the speech in the browser | Built in |
| Speech-to-text | OpenAI `gpt-4o-transcribe` | [Speaches](https://speaches.ai) (faster-whisper) | Configuration tested, live run pending |
| Text-to-speech | OpenAI `gpt-4o-mini-tts` | [Speaches](https://speaches.ai) (Piper, German voices) | Configuration tested, live run pending |
| Studio e-mail | Resend | Save summaries to disk (`STORAGE_BACKEND=local`) | Tested |
| Calendar | Cal.com cloud | Self-hosted Cal.com (open source) | See step 5 |

"Configuration tested" means the backend is covered by automated tests for these settings,
but the full voice loop against a running Speaches server has not been verified yet.

You can mix: for example a local language model with OpenAI speech.

---

## What to expect

- **Hardware:** the recommended model `gpt-oss:20b` needs about 16 GB of free RAM (or VRAM).
  On a 16 GB laptop use a smaller model such as `qwen3:8b`.
- **Speed:** on an Apple M2 Max (64 GB) a reply took 5–25 seconds with `gpt-oss:20b`,
  compared with 1–3 seconds with OpenAI. Text mode is pleasant; voice mode feels slow.
- **Quality:** the conversation, data extraction and summary work. Booking *through the
  chat* (the model calling the calendar tool itself) is unreliable with local models:
  `qwen3:14b` passed wrong slot ids, `gpt-oss:20b` asked the customer to use the calendar
  form instead. Booking via the calendar form, which the app always shows in that step,
  does not depend on the model and works normally.

---

## Step 1 – Local language model with Ollama

1. Install Ollama from <https://ollama.com/download> and start it (it listens on
   `http://localhost:11434`).
2. Download a model (about 13 GB):

   ```bash
   ollama pull gpt-oss:20b
   ```

   Alternatives that also worked in our tests: `qwen3:14b` (9 GB, slower).
3. In `backend/.env` set:

   ```dotenv
   OPENAI_BASE_URL=http://localhost:11434/v1
   OPENAI_API_KEY=ollama            # any non-empty value; Ollama ignores it
   MODEL=gpt-oss:20b
   EXTRACTION_MODEL=gpt-oss:20b
   ```

   `OPENAI_BASE_URL` is read by the OpenAI Python SDK, so every LLM call goes to Ollama.
   Set `EXTRACTION_MODEL` as well – it does not follow `MODEL`.
4. Restart the backend and open the app in **text mode**. Check that Clara answers.

Without step 2 below, speech calls also go to `OPENAI_BASE_URL` and fail. The app handles
that gracefully: text mode works fully, only the "read aloud" button stays silent, and the
backend logs `TTS pre-warm failed` at startup.

## Step 2 – Local speech (STT + TTS) with Speaches

[Speaches](https://speaches.ai) is an OpenAI-compatible server for speech-to-text
(faster-whisper) and text-to-speech (Piper, Kokoro). It needs
[Docker](https://docs.docker.com/get-docker/).

1. Start Speaches on port 8020 (8000 inside the container):

   ```bash
   docker run --rm --detach --publish 8020:8000 --name speaches \
     --volume hf-hub-cache:/home/ubuntu/.cache/huggingface/hub \
     ghcr.io/speaches-ai/speaches:latest-cpu
   ```

2. Download a multilingual Whisper model and a German Piper voice:

   ```bash
   curl -X POST "http://localhost:8020/v1/models/Systran/faster-whisper-small"
   curl -X POST "http://localhost:8020/v1/models/speaches-ai/piper-de_DE-thorsten-medium"
   curl -s "http://localhost:8020/v1/models"   # lists the installed models
   ```

   Use a multilingual Whisper model – models ending in `.en` only understand English.
   Other German Piper voices: `piper-de_DE-thorsten-high`, `piper-de_DE-kerstin-low`,
   `piper-de_DE-ramona-low`, `piper-de_DE-eva_k-x_low`, `piper-de_DE-mls-medium`
   (all under `speaches-ai/`).
3. In `backend/.env` set:

   ```dotenv
   STT_BASE_URL=http://localhost:8020/v1
   STT_API_KEY=local
   STT_MODEL=Systran/faster-whisper-small

   TTS_BASE_URL=http://localhost:8020/v1
   TTS_API_KEY=local
   TTS_MODEL=speaches-ai/piper-de_DE-thorsten-medium
   TTS_VOICE=thorsten
   TTS_INSTRUCTIONS=off
   ```

   `TTS_INSTRUCTIONS=off` matters: the app normally sends a speaking-style instruction that
   only OpenAI's TTS understands, and local speech servers can reject the request because
   of it.

   **Check the voice name:** the Speaches docs don't specify the `voice` value for Piper
   models. If speech fails, the backend log shows the server's error. List the available
   voices with `curl -s "http://localhost:8020/v1/registry?task=text-to-speech"` and set
   `TTS_VOICE` accordingly.
4. Test speech directly:

   ```bash
   curl -s http://localhost:8020/v1/audio/speech -H "Content-Type: application/json" \
     -d '{"model":"speaches-ai/piper-de_DE-thorsten-medium","voice":"thorsten","input":"Hallo, ich bin Clara.","response_format":"mp3"}' \
     -o test.mp3 && open test.mp3
   ```

5. Restart the backend, choose **voice mode** and speak to Clara.

## Step 3 – No video avatar

Leave `HEYGEN_API_KEY` and `HEYGEN_AVATAR_ID` empty. In voice mode the avatar panel then
shows an error badge, and Clara's replies are played through the browser instead (the app
falls back to `/api/chat/speak`). Conversation, transcript and booking are unaffected.

Open-source talking-head avatars could replace HeyGen as a research extension. The avatar
code is isolated in `frontend/src/hooks/use-avatar.ts` and
`frontend/src/components/avatar/avatar-panel.tsx`. No such integration exists yet.

## Step 4 – Summaries without an e-mail service

Keep the default from `backend/.env.example`:

```dotenv
STORAGE_BACKEND=local
```

Every submitted consultation is saved as Markdown in `backend/data/requests/`. Leave the
`RESEND_*` and `STUDIO_NOTIFY_EMAIL` variables empty.

## Step 5 – Calendar

The conversation only ends with a booked appointment, so the app always needs a Cal.com
API (v2).

- **Cal.com cloud:** create an account at <https://cal.com> and check whether your plan
  includes API keys (Settings → Developer → API keys). The public pricing page does not
  say whether the free plan has API access.
- **Self-hosted, free:** Cal.com is open source (AGPLv3) and can be run with Docker Compose,
  including the separate API v2 service. Follow the official guide at
  <https://cal.com/docs/self-hosting>. Then point the app at your instance:

  ```dotenv
  CAL_API_URL=http://localhost:<port-of-the-api-v2-service>
  CAL_API_KEY=<key created in your instance>
  CAL_EVENT_TYPE_ID=<id of your event type>
  CAL_USERNAME=<your username>
  ```

  Self-hosting Cal.com is the most involved step in this guide; for a first test, a cloud
  account is quicker.

---

## Complete `backend/.env` for the free setup

```dotenv
OPENAI_BASE_URL=http://localhost:11434/v1
OPENAI_API_KEY=ollama
MODEL=gpt-oss:20b
EXTRACTION_MODEL=gpt-oss:20b

STT_BASE_URL=http://localhost:8020/v1
STT_API_KEY=local
STT_MODEL=Systran/faster-whisper-small
STT_LANGUAGE=de

TTS_BASE_URL=http://localhost:8020/v1
TTS_API_KEY=local
TTS_MODEL=speaches-ai/piper-de_DE-thorsten-medium
TTS_VOICE=thorsten
TTS_INSTRUCTIONS=off

CAL_API_KEY=...
CAL_API_URL=https://api.cal.com
CAL_EVENT_TYPE_ID=...
CAL_USERNAME=...

HEYGEN_API_KEY=
HEYGEN_AVATAR_ID=

STORAGE_BACKEND=local
CORS_ORIGINS=http://localhost:3000
```

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| Clara never answers, log shows `Connection refused` on port 11434 | Ollama is not running – start the Ollama app or `ollama serve` |
| Log shows `model "…" not found` | Run `ollama pull <model>` with exactly the name set in `MODEL` / `EXTRACTION_MODEL` |
| Side panel does not fill in | `EXTRACTION_MODEL` is still empty (defaults to an OpenAI model) – set it to your Ollama model |
| Replies are very slow | Use a smaller model, or keep using text mode; first request after start also loads the model into memory |
| Voice mode: nothing is played | Check `TTS_*` settings and the backend log; keep `TTS_INSTRUCTIONS=off` |
| Voice mode: transcription is English or empty | Use a multilingual Whisper model (not `*.en`) and keep `STT_LANGUAGE=de` |
