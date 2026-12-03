@AGENTS.md

# Project notes (frontend)

- All backend calls go through `src/lib/api.ts`; base URL from `NEXT_PUBLIC_API_URL` (inlined at build time – a changed value needs a rebuild/redeploy).
- Types in `src/types/index.ts` mirror `backend/app/models/schemas.py` – keep in sync.
- Key components: `components/chat/chat-container.tsx` (session lifecycle, submit), `slot-picker.tsx` (slots + e-mail + `/book`), `success-screen.tsx`, `layout/sidebar.tsx` (live CollectedData), `avatar/avatar-panel.tsx` + `hooks/use-avatar.ts` (HeyGen), `hooks/use-voice-capture.ts` (mic + silence detection).
- Voice mode needs a secure context (HTTPS or localhost) for microphone + WebRTC.
- Checks: `npm run lint`, `npx tsc --noEmit`, `npm run build`.
