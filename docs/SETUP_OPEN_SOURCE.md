# Setup guide – fully open source (no paid AI services)

This guide runs the same app as [SETUP_PAID.md](SETUP_PAID.md), but replaces every paid AI
service with open-source software on your own hardware:

| Function | Original version | Open-source replacement | Status |
|---|---|---|---|
| Conversation, data extraction, summary | OpenAI | [Ollama](https://ollama.com) + open-weight model (`gpt-oss:20b`) | Tested end to end |
| Speech-to-text | OpenAI `gpt-4o-transcribe` | [Speaches](https://speaches.ai) (faster-whisper) | Configuration tested, **live run not yet verified** |
| Text-to-speech | OpenAI `gpt-4o-mini-tts` | [Speaches](https://speaches.ai) (Piper, German voices) | Configuration tested, **live run not yet verified** |
| Live video avatar | HeyGen LiveAvatar | [LiveTalking](https://github.com/lipku/LiveTalking) (Wav2Lip / MuseTalk, Apache 2.0) | Integrated, **not tested** (needs an NVIDIA GPU) |
| Studio e-mail | Resend | Summaries saved as files | Tested |
| Calendar | Cal.com cloud | Cal.com self-hosted (AGPLv3) | Not tested |

Everything except the avatar also runs on a laptop. The live avatar needs a separate
machine with an NVIDIA graphics card. **Without it, the app works fully; voice mode just shows
a picture of Clara instead of video.**

"Configuration tested" means the app's code for these settings is covered by automated
tests, but the full loop with the real server has not been run yet. Please report results.

---

## Overview

| Step | What you do | Needed for |
|---|---|---|
| 1 | Install the base app (Python, Node.js, code) | everything |
| 2 | Local language model with Ollama | everything |
| 3 | Local speech with Speaches | voice mode |
| 4 | Choose the avatar: none, or LiveTalking | voice mode |
| 5 | Calendar | booking |
| 6 | Configure and start | everything |

---

## What to expect

- **Speed:** with `gpt-oss:20b` on an Apple M2 Max (64 GB), Clara answered in 5–25 seconds
  (OpenAI: 1–3 s). Text mode is fine; voice mode feels slow on a laptop. A machine with an
  NVIDIA GPU is considerably faster.
- **Booking in the chat:** with local models, Clara rarely books by herself through the
  calendar tool (`qwen3:14b` passed wrong slot ids, `gpt-oss:20b` asked the customer to use
  the form). The calendar form, which the app always shows in that step, works independently
  of the model.
- **Privacy:** conversation, speech and avatar stay on your machines. Only the calendar
  calls leave them (and not even those if Cal.com is self-hosted). With LiveTalking, the
  browser also asks a public STUN server (Google by default) for its network address; set
  `NEXT_PUBLIC_LIVETALKING_STUN=none` when browser and GPU machine are on the same network.

---

## Step 1 – Install the base app

Follow steps 1, 3, 4 and 5 of [SETUP_PAID.md](SETUP_PAID.md) (tools, download, backend,
frontend). Skip step 2: you don't need OpenAI, HeyGen or Resend accounts.

Then create the configuration files:

```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local
```

## Step 2 – Local language model with Ollama

**Hardware:** `gpt-oss:20b` needs about 16 GB of free RAM (Mac) or VRAM (NVIDIA). On a
16 GB machine use `qwen3:8b` instead.

1. Install Ollama from <https://ollama.com/download> and start it. It runs on
   `http://localhost:11434`.
2. Download the model (about 13 GB):

   ```bash
   ollama pull gpt-oss:20b
   ```

3. Quick check:

   ```bash
   ollama run gpt-oss:20b "Sag Hallo auf Deutsch."
   ```

The app talks to Ollama through its OpenAI-compatible interface; the settings follow in step 6.

## Step 3 – Local speech with Speaches

Needed for voice mode only. Requires [Docker Desktop](https://docs.docker.com/get-docker/).

1. Start Speaches on port 8020:

   ```bash
   docker run --rm --detach --publish 8020:8000 --name speaches \
     --volume hf-hub-cache:/home/ubuntu/.cache/huggingface/hub \
     ghcr.io/speaches-ai/speaches:latest-cpu
   ```

   With an NVIDIA GPU, the Speaches docs also offer a CUDA image.
2. Download a speech-recognition model and a German voice:

   ```bash
   curl -X POST "http://localhost:8020/v1/models/Systran/faster-whisper-small"
   curl -X POST "http://localhost:8020/v1/models/speaches-ai/piper-de_DE-thorsten-medium"
   curl -s "http://localhost:8020/v1/models"
   ```

   Use a multilingual Whisper model – names ending in `.en` only understand English. Other
   German voices: `piper-de_DE-thorsten-high`, `piper-de_DE-kerstin-low`,
   `piper-de_DE-ramona-low`, `piper-de_DE-eva_k-x_low`, `piper-de_DE-mls-medium`
   (all under `speaches-ai/`).
3. Test the voice:

   ```bash
   curl -s http://localhost:8020/v1/audio/speech -H "Content-Type: application/json" \
     -d '{"model":"speaches-ai/piper-de_DE-thorsten-medium","voice":"thorsten","input":"Hallo, ich bin Clara.","response_format":"mp3"}' \
     -o test.mp3
   ```

   Play `test.mp3`. **Not verified yet:** the Speaches docs don't name the `voice` value for
   Piper models. If the request fails, list the voices with
   `curl -s "http://localhost:8020/v1/registry?task=text-to-speech"` and use the value shown
   there (also for `TTS_VOICE` in step 6).

## Step 4 – Choose the avatar

### Option A – No avatar (any computer)

Nothing to install. Voice mode shows a picture of Clara and plays her voice in the browser.
Set in step 6: `NEXT_PUBLIC_AVATAR_PROVIDER=none`.

### Option B – Live avatar with LiveTalking (NVIDIA GPU required)

> **Not tested.** The integration (`frontend/src/hooks/use-livetalking-avatar.ts`) was written
> against LiveTalking's documented API and checked for a clean failure without a server, but
> it has not run against a real LiveTalking server yet.

[LiveTalking](https://github.com/lipku/LiveTalking) renders a lip-synced avatar video in real
time and streams it to the browser via WebRTC. The app sends Clara's speech audio to it, and
LiveTalking moves the avatar's lips to it.

**Hardware and software (from the LiveTalking README):**

| Model | Minimum GPU | Measured speed |
|---|---|---|
| `wav2lip` (recommended to start) | NVIDIA RTX 3060 | 60 FPS (RTX 3060), 120 FPS (RTX 3080 Ti) |
| `musetalk` (better quality) | NVIDIA RTX 3080 Ti | 42 FPS (3080 Ti), 45 FPS (3090), 72 FPS (4090) |

At least 25 FPS is needed for real time. The LiveTalking authors test on Ubuntu 22.04/24.04
with Python 3.12, PyTorch 2.9.1 and CUDA 12.8. **macOS is not supported** (no CUDA); a
Windows package is linked in the LiveTalking README.

**Installation (on the GPU machine):**

```bash
git clone https://github.com/lipku/LiveTalking.git
conda create -n livetalking python=3.12
conda activate livetalking
pip install torch==2.9.1 torchvision==0.24.1 torchaudio==2.9.1 --index-url https://download.pytorch.org/whl/cu128
cd LiveTalking
pip install -r requirements.txt
```

**Model and avatar files:** download them from the links in the LiveTalking README
(section "Quick Start", Google Drive or Quark):

- `wav2lip256.pth` → copy to `models/` and rename it to `wav2lip.pth`
- `wav2lip256_avatar1.tar.gz` → extract into `data/avatars/`

**Start LiveTalking on port 8030** (its default, 8010, is already used by this app's backend):

```bash
python app.py --transport webrtc --model wav2lip --avatar_id wav2lip256_avatar1 --listenport 8030
```

LiveTalking's own speech engine (`--tts`) is not used: the app sends finished audio.

Set in step 6:

```dotenv
NEXT_PUBLIC_AVATAR_PROVIDER=livetalking
NEXT_PUBLIC_LIVETALKING_URL=http://<gpu-machine>:8030
```

**Notes:**

- **Network:** the browser calls the API at `NEXT_PUBLIC_LIVETALKING_URL` and receives the
  video directly from the GPU machine over WebRTC (UDP). If that is a different machine, its
  firewall must allow this. Behind NAT a TURN server may be needed (not covered here).
- **HTTPS:** if the app is served over HTTPS, LiveTalking must also be reachable via HTTPS
  (e.g. through a reverse proxy), otherwise the browser blocks the calls.
- **Own avatar:** creating an avatar from your own video is described in the LiveTalking
  documentation at <https://doc.livetalking.ai>.
- **Audio format:** the app sends 16-bit mono WAV at 24 kHz (OpenAI's PCM format), which
  LiveTalking resamples. With Speaches as TTS, it is not verified that its PCM output is also
  24 kHz. If the avatar's voice sounds too fast or too slow, that is the cause.
- **Publishing:** the LiveTalking README asks that videos published on some platforms
  (Bilibili, WeChat Channels, Douyin) carry the LiveTalking watermark. The model weights
  (Wav2Lip, MuseTalk) have their own licences; check them before commercial use.

## Step 5 – Calendar

The conversation only ends with a booked appointment, so the app always needs a Cal.com
API (v2).

- **Cal.com cloud (quickest):** account and keys as in step 2.2 of
  [SETUP_PAID.md](SETUP_PAID.md). The public pricing page doesn't say whether the free plan
  includes API access; check under Settings → Developer → API keys.
- **Self-hosted (free, open source):** Cal.com can be run with Docker Compose, including its
  separate API v2 service: <https://cal.com/docs/self-hosting>. Then set `CAL_API_URL` to the
  address of your API v2 service.

## Step 6 – Configure and start

**`backend/.env`** (replace the `CAL_*` values with yours):

```dotenv
# Language model: Ollama
OPENAI_BASE_URL=http://localhost:11434/v1
OPENAI_API_KEY=ollama            # any non-empty value; Ollama ignores it
MODEL=gpt-oss:20b
EXTRACTION_MODEL=gpt-oss:20b     # does not follow MODEL – always set both

# Speech: Speaches (voice mode)
STT_BASE_URL=http://localhost:8020/v1
STT_API_KEY=local
STT_MODEL=Systran/faster-whisper-small
STT_LANGUAGE=de
TTS_BASE_URL=http://localhost:8020/v1
TTS_API_KEY=local
TTS_MODEL=speaches-ai/piper-de_DE-thorsten-medium
TTS_VOICE=thorsten               # see step 3 if speech fails
TTS_INSTRUCTIONS=off             # OpenAI-only option; local servers reject it

# Calendar
CAL_API_URL=https://api.cal.com
CAL_API_KEY=...
CAL_EVENT_TYPE_ID=...
CAL_USERNAME=...

# No paid services
HEYGEN_API_KEY=
HEYGEN_AVATAR_ID=
STORAGE_BACKEND=local
```

**`frontend/.env.local`:**

```dotenv
NEXT_PUBLIC_API_URL=http://localhost:8010
NEXT_PUBLIC_AVATAR_PROVIDER=none          # or: livetalking (step 4, option B)
# NEXT_PUBLIC_LIVETALKING_URL=http://<gpu-machine>:8030
NEXT_PUBLIC_SPEECH_PROVIDER=local         # privacy notice: speech is processed on your servers
```

`NEXT_PUBLIC_*` values are built into the frontend: restart `npm run dev` (or rebuild) after
changing them.

**Start** exactly as in step 7 of [SETUP_PAID.md](SETUP_PAID.md) (two terminals: backend and
frontend), with Ollama running – and, for voice mode, Speaches and optionally LiveTalking.
Open <http://localhost:3000>, start with **Chatmodus** to check the language model, then try
**Sprachmodus**.

The voice-mode privacy notice shown to customers follows `NEXT_PUBLIC_SPEECH_PROVIDER`
(speech) and `NEXT_PUBLIC_AVATAR_PROVIDER` (video). Its wording is in `voiceNotice` in
`frontend/src/lib/texts.ts`; have it checked before going live.

---

## Mixing paid and open source

Each part is configured separately, so any combination works, for example:

- OpenAI for conversation and speech, but no avatar: only set `NEXT_PUBLIC_AVATAR_PROVIDER=none`.
- Ollama for the conversation, OpenAI for speech (keep `NEXT_PUBLIC_SPEECH_PROVIDER` empty):
  set the Ollama lines, plus
  `TTS_BASE_URL=https://api.openai.com/v1`, `TTS_API_KEY=sk-...`,
  `STT_BASE_URL=https://api.openai.com/v1`, `STT_API_KEY=sk-...`, and keep the defaults for
  `TTS_INSTRUCTIONS`, `TTS_MODEL` and `STT_MODEL`.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| Clara never answers; log shows `Connection refused` on port 11434 | Ollama isn't running – start the Ollama app or `ollama serve` |
| Log shows `model "…" not found` | `ollama pull <model>` with exactly the name in `MODEL` / `EXTRACTION_MODEL` |
| Side panel doesn't fill in | `EXTRACTION_MODEL` not set (it defaults to an OpenAI model) |
| Replies are very slow | Use a smaller model or a machine with an NVIDIA GPU; the first reply after a start also loads the model |
| Log shows `TTS pre-warm failed` at startup | Speech isn't configured or Speaches isn't running – text mode still works |
| Voice mode: nothing is played | Check `TTS_*` and the backend log; keep `TTS_INSTRUCTIONS=off`; check `TTS_VOICE` (step 3) |
| Voice mode: transcription empty or English | Use a multilingual Whisper model (not `*.en`), keep `STT_LANGUAGE=de` |
| Avatar panel: "Der Avatar-Server ist nicht erreichbar." | LiveTalking not running, wrong `NEXT_PUBLIC_LIVETALKING_URL`, or firewall – open `<url>/` in the browser to check |
| Avatar panel: "Der Avatar-Server hat die Verbindung abgelehnt." | LiveTalking's session limit (`--max_session`) is reached, or it reported an error – see its terminal |
| Avatar connects but stays black | WebRTC media is blocked (firewall/NAT); try on the same network or add a TURN server |
