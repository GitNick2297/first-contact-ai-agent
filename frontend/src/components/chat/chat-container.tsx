"use client";

import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import type {
  ChatMessageResponse,
  ChatMode,
  ChatStatus,
  CollectedData,
  GuidedInputs,
  Message,
} from "@/types";
import {
  setActiveSession,
  customerMessage,
  ApiError,
  bookSlot,
  createSession,
  requestNudge,
  sendMessage,
  sendMessageStream,
  speakText,
  submitRequest,
} from "@/lib/api";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { ACTIONS, ERRORS, INTRO_MARKERS } from "@/lib/texts";
import { ChatLog } from "./chat-log";
import { ChatInput } from "./chat-input";
import { SlotPicker, type SlotAttendee } from "./slot-picker";
import { GuidedChips } from "./guided-chips";
import { BudgetSlider } from "./budget-slider";
import { ModeToggle } from "./mode-toggle";
import { VoiceBar } from "./voice-bar";
import { ReviewDialog } from "./review-dialog";
import { SuccessScreen } from "./success-screen";
import { useVoiceCapture } from "@/hooks/use-voice-capture";
import type { AvatarStatus, SpeechStream } from "@/hooks/use-avatar";

interface ChatContainerProps {
  mode: ChatMode;
  onModeChange: (mode: ChatMode) => void;
  /** Return to the mode selection and drop the current conversation */
  onRestart: () => void;
  onProgressChange: (progress: number) => void;
  onDataChange: (data: CollectedData) => void;
  avatarStatus?: AvatarStatus;
  avatarSpeak?: (text: string) => void;
  /** Instantly play pre-generated base64 PCM audio via the avatar */
  avatarSpeakAudio?: (audioB64: string, onStarted?: () => void) => void;
  /** Start an avatar utterance that sentence audio can be appended to */
  avatarBeginSpeech?: (onStarted?: () => void) => SpeechStream | null;
  avatarInterrupt?: () => void;
  avatarConnected?: boolean;
  /** Avatar idle timer: call when the user sends input */
  onUserActivity?: () => void;
  /** Stop LiveAvatar when chat resets (new session / after submit) */
  onChatReset?: () => void;
  /** Avatar component rendered in the center column */
  avatarSlot?: ReactNode;
  /** Fired as Clara explains each UI area, so the matching area can be highlighted in sync */
  onIntroSectionChange?: (section: IntroSection) => void;
}

/** Which UI area Clara is currently explaining (null = none) */
export type IntroSection = "chatlog" | "sidebar" | "input" | null;

/** PCM 24 kHz 16-bit mono → 48000 bytes/second. Estimate playback length. */
function pcmBase64DurationMs(b64: string): number {
  const len = b64.length;
  const padding = b64.endsWith("==") ? 2 : b64.endsWith("=") ? 1 : 0;
  const bytes = Math.floor((len * 3) / 4) - padding;
  return (bytes / 48000) * 1000;
}

const REVEAL_PADDING_MS = 700;

function estimateDurationMs(text: string): number {
  // ~14 characters per second for German TTS speech (longer words than English)
  return (text.length / 14) * 1000;
}

/** Map welcome-text segments to timed highlight steps, proportional to where
 *  each area is mentioned inside the spoken text. */
function computeIntroSteps(
  text: string,
  durationMs: number
): Array<{ at: number; section: IntroSection }> {
  const len = text.length || 1;
  const timeAt = (...markers: string[]): number | null => {
    for (const marker of markers) {
      const i = text.indexOf(marker);
      if (i >= 0) return (i / len) * durationMs;
    }
    return null;
  };

  const steps: Array<{ at: number; section: IntroSection }> = [];
  const sidebar = timeAt(...INTRO_MARKERS.sidebar);
  const chatlog = timeAt(...INTRO_MARKERS.chatlog);
  const input = timeAt(...INTRO_MARKERS.input);
  const end = timeAt(...INTRO_MARKERS.end) ?? durationMs;

  if (sidebar != null) steps.push({ at: sidebar, section: "sidebar" });
  if (chatlog != null) steps.push({ at: chatlog, section: "chatlog" });
  if (input != null) steps.push({ at: input, section: "input" });
  steps.push({ at: end, section: null });

  return steps.sort((a, b) => a.at - b.at);
}

const EMPTY_DATA: CollectedData = {
  name: null,
  contact_phone: null,
  contact_email: null,
  appointment: null,
  booking: null,
  space_info: null,
  style_preference: null,
  special_wishes: [],
  budget: null,
  appliance_wishes: [],
  special_requirements: null,
};

export function ChatContainer({
  mode,
  onModeChange,
  onRestart,
  onProgressChange,
  onDataChange,
  avatarStatus = "inactive",
  avatarSpeak,
  avatarSpeakAudio,
  avatarBeginSpeech,
  avatarInterrupt,
  avatarConnected = false,
  onUserActivity,
  onChatReset,
  avatarSlot,
  onIntroSectionChange,
}: ChatContainerProps) {
  const [messages, setMessages] = useState<Message[]>([]);
  /** In voice mode Clara's reply only joins the transcript once she said it */
  const [revealedCount, setRevealedCount] = useState(0);
  /** Soft lock so the mic stays closed while Clara is audibly talking */
  const [micHold, setMicHold] = useState(false);
  const [hasSession, setHasSession] = useState(false);
  const [introSection, setIntroSection] = useState<IntroSection>(null);
  const [status, setStatus] = useState<ChatStatus>("idle");
  const [collectedData, setCollectedData] = useState<CollectedData>(EMPTY_DATA);
  const [progress, setProgress] = useState(0);
  const [guidedInputs, setGuidedInputs] = useState<GuidedInputs | null>(null);
  const [showReview, setShowReview] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [submitted, setSubmitted] = useState(false);

  const isVoice = mode === "voice";

  const scrollRef = useRef<HTMLDivElement>(null);
  const sessionIdRef = useRef<string | null>(null);
  const ttsAudioRef = useRef<HTMLAudioElement | null>(null);
  const lastSpokenIndexRef = useRef(-1);
  /** A streamed reply was just spoken sentence by sentence by handleSend —
   *  the auto-speak effect must take it as already spoken (consumed once). */
  const streamSpokenRef = useRef(false);
  /** A sentence-by-sentence utterance is still being delivered: gaps between
   *  sentences must not count as "Clara finished speaking". */
  const speechOpenRef = useRef(false);
  const introTimersRef = useRef<ReturnType<typeof setTimeout>[]>([]);
  const introDoneRef = useRef(false);
  const messagesRef = useRef<Message[]>([]);
  const revealTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const statusRef = useRef<ChatStatus>("idle");
  const initStartedRef = useRef(false);

  useEffect(() => {
    messagesRef.current = messages;
  }, [messages]);

  useEffect(() => {
    statusRef.current = status;
  }, [status]);

  const updateIntroSection = useCallback(
    (section: IntroSection) => {
      setIntroSection(section);
      onIntroSectionChange?.(section);
    },
    [onIntroSectionChange]
  );

  const clearIntroSequence = useCallback(() => {
    introTimersRef.current.forEach(clearTimeout);
    introTimersRef.current = [];
    updateIntroSection(null);
  }, [updateIntroSection]);

  const runIntroSequence = useCallback(
    (text: string, durationMs: number) => {
      if (introDoneRef.current) return;
      introDoneRef.current = true;
      introTimersRef.current.forEach(clearTimeout);
      introTimersRef.current = [];

      const steps = computeIntroSteps(text, durationMs);
      for (const { at, section } of steps) {
        const handle = setTimeout(
          () => updateIntroSection(section),
          Math.max(0, at)
        );
        introTimersRef.current.push(handle);
      }
    },
    [updateIntroSection]
  );

  useEffect(() => {
    return () => introTimersRef.current.forEach(clearTimeout);
  }, []);

  const clearRevealTimer = useCallback(() => {
    if (revealTimerRef.current) {
      clearTimeout(revealTimerRef.current);
      revealTimerRef.current = null;
    }
  }, []);

  const revealAll = useCallback(() => {
    clearRevealTimer();
    setRevealedCount(messagesRef.current.length);
  }, [clearRevealTimer]);

  /** Safety net in case the avatar never reports the end of its turn. The
   *  padding gives the real "speak ended" event a chance to win the race. */
  const scheduleReveal = useCallback(
    (durationMs: number) => {
      clearRevealTimer();
      revealTimerRef.current = setTimeout(
        () => setRevealedCount(messagesRef.current.length),
        Math.max(0, durationMs) + REVEAL_PADDING_MS
      );
    },
    [clearRevealTimer]
  );

  // Hold the mic closed for Clara's spoken turn, then force-release even if
  // HeyGen never flips out of "speaking" (that was stranding the customer mute).
  useEffect(() => {
    if (!isVoice) {
      setMicHold(false);
      return;
    }
    if (status !== "idle" || revealedCount < messages.length) {
      setMicHold(true);
      return;
    }
    if (avatarStatus === "speaking") {
      // Reply already visible — keep muted briefly for the audible tail, then
      // force-open so a stuck "speaking" status cannot silence the customer.
      setMicHold(true);
      const release = setTimeout(() => setMicHold(false), 4000);
      return () => clearTimeout(release);
    }
    setMicHold(false);
  }, [isVoice, status, revealedCount, messages.length, avatarStatus]);

  useEffect(() => clearRevealTimer, [clearRevealTimer]);

  const scrollToBottom = useCallback(() => {
    setTimeout(() => {
      if (scrollRef.current)
        scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }, 60);
  }, []);

  const updateData = useCallback(
    (data: CollectedData) => {
      setCollectedData(data);
      onDataChange(data);
    },
    [onDataChange]
  );

  const updateProgress = useCallback(
    (p: number) => {
      setProgress(p);
      onProgressChange(p);
    },
    [onProgressChange]
  );

  // In chat mode everything is visible immediately; in voice mode only Clara's
  // trailing reply is held back until she has finished speaking it.
  useEffect(() => {
    if (!isVoice) {
      clearRevealTimer();
      setRevealedCount(messages.length);
      return;
    }
    const last = messages[messages.length - 1];
    if (!last || last.role !== "assistant") setRevealedCount(messages.length);
  }, [messages, isVoice, clearRevealTimer]);

  // HeyGen tells us precisely when the avatar stopped talking.
  const prevAvatarStatusRef = useRef(avatarStatus);
  useEffect(() => {
    if (
      prevAvatarStatusRef.current === "speaking" &&
      avatarStatus !== "speaking" &&
      !speechOpenRef.current
    )
      revealAll();
    prevAvatarStatusRef.current = avatarStatus;
  }, [avatarStatus, revealAll]);

  // Auto-speak new assistant messages (voice mode only)
  useEffect(() => {
    if (!isVoice) return;
    const lastMsg = messages[messages.length - 1];
    const lastIndex = messages.length - 1;
    if (
      !lastMsg ||
      lastMsg.role !== "assistant" ||
      lastIndex <= lastSpokenIndexRef.current
    )
      return;

    if (streamSpokenRef.current) {
      // handleSend already spoke it sentence by sentence
      streamSpokenRef.current = false;
      lastSpokenIndexRef.current = lastIndex;
      return;
    }

    if (avatarStatus === "loading") return;

    // The welcome message (first assistant message) drives the guided UI tour
    const isWelcome = lastIndex === 0;
    const welcomeText = lastMsg.content;

    if (avatarConnected && lastMsg.audioB64 && avatarSpeakAudio) {
      // Audio was pre-generated on the server — play instantly
      lastSpokenIndexRef.current = lastIndex;
      const b64 = lastMsg.audioB64;
      const durationMs = pcmBase64DurationMs(b64);
      avatarSpeakAudio(b64, () => {
        if (isWelcome) runIntroSequence(welcomeText, durationMs);
        scheduleReveal(durationMs);
      });
    } else if (avatarConnected && avatarSpeak) {
      lastSpokenIndexRef.current = lastIndex;
      avatarSpeak(lastMsg.content);
      const durationMs = estimateDurationMs(lastMsg.content);
      if (isWelcome) runIntroSequence(welcomeText, durationMs);
      scheduleReveal(durationMs);
    } else if (avatarStatus === "inactive" && !hasSession) {
      return;
    } else {
      lastSpokenIndexRef.current = lastIndex;
      if (ttsAudioRef.current) {
        ttsAudioRef.current.pause();
        ttsAudioRef.current = null;
      }
      // Fallback without a live avatar: plain browser playback
      scheduleReveal(estimateDurationMs(lastMsg.content));
      speakText(lastMsg.content)
        .then((url) => {
          const audio = new Audio(url);
          ttsAudioRef.current = audio;
          audio.onended = () => {
            URL.revokeObjectURL(url);
            revealAll();
          };
          audio.onplay = () => {
            const dur =
              Number.isFinite(audio.duration) && audio.duration > 0
                ? audio.duration * 1000
                : estimateDurationMs(welcomeText);
            if (isWelcome) runIntroSequence(welcomeText, dur);
            scheduleReveal(dur);
          };
          audio.play().catch(() => revealAll());
        })
        .catch(() => revealAll());
    }
  }, [
    messages,
    isVoice,
    avatarConnected,
    avatarSpeak,
    avatarSpeakAudio,
    avatarStatus,
    hasSession,
    runIntroSequence,
    scheduleReveal,
    revealAll,
  ]);

  // Chat mode has no narration, so the guided tour follows reading speed.
  useEffect(() => {
    if (isVoice || introDoneRef.current) return;
    const welcome = messages[0];
    if (!welcome || welcome.role !== "assistant") return;
    runIntroSequence(welcome.content, estimateDurationMs(welcome.content));
  }, [isVoice, messages, runIntroSequence]);

  const initSession = useCallback(
    async (sessionMode: ChatMode): Promise<string | null> => {
      try {
        // Request welcome audio inline — it's ready before the avatar connects
        const res = await createSession(
          sessionMode === "voice" ? "pcm" : undefined,
          sessionMode
        );
        sessionIdRef.current = res.session_id;
        setActiveSession(res.session_id);
        setHasSession(true);
        setMessages([
          {
            role: "assistant",
            content: res.welcome_message,
            audioB64: res.audio_b64 ?? undefined,
          },
        ]);
        lastSpokenIndexRef.current = -1;
        setRevealedCount(sessionMode === "voice" ? 0 : 1);
        updateProgress(0);
        updateData(EMPTY_DATA);
        setGuidedInputs(res.guided_inputs ?? null);
        setSubmitted(false);
        setShowReview(false);
        setStatus("idle");
        introDoneRef.current = false;
        return res.session_id;
      } catch (err) {
        const msg = customerMessage(err, ERRORS.noConnection);
        setMessages([{ role: "assistant", content: msg }]);
        setRevealedCount(1);
        setStatus("error");
        return null;
      }
    },
    [updateData, updateProgress]
  );

  useEffect(() => {
    if (initStartedRef.current) return;
    initStartedRef.current = true;
    void initSession(mode);
  }, [initSession, mode]);

  // Also when chips / slider / calendar appear, so they are not below the fold on phones
  useEffect(() => {
    scrollToBottom();
  }, [revealedCount, status, guidedInputs, scrollToBottom]);

  async function recoverSession(): Promise<string | null> {
    try {
      const res = await createSession(undefined, mode);
      sessionIdRef.current = res.session_id;
      setActiveSession(res.session_id);
      return res.session_id;
    } catch {
      return null;
    }
  }

  function wantedTtsFormat() {
    return isVoice && (avatarConnected || avatarStatus === "loading")
      ? ("pcm" as const)
      : undefined;
  }

  async function handleSend(text: string) {
    const sid = sessionIdRef.current;
    if (!sid || !text.trim()) return;

    onUserActivity?.();
    clearIntroSequence();

    setMessages((prev) => [...prev, { role: "user", content: text }]);
    setStatus("thinking");
    setGuidedInputs(null);

    // Ask the server to generate speech in parallel with the reply when the
    // avatar pipeline is (or is becoming) active — audio arrives with the text.
    const wantTts = wantedTtsFormat();
    // With a live avatar, Clara's reply streams in sentence by sentence and
    // she starts talking after the first one instead of after the whole reply.
    const streaming = wantTts === "pcm" && avatarConnected && !!avatarBeginSpeech;
    let streamStarted = false;
    streamSpokenRef.current = false;

    const send = async (id: string): Promise<ChatMessageResponse> => {
      if (!streaming) return sendMessage(id, text, wantTts);

      let speech: SpeechStream | null = null;
      let spokenText = "";
      let audioMs = 0;
      let firstAt = 0;
      try {
        const res = await sendMessageStream(id, text, "pcm", (sentence, audio) => {
          spokenText = spokenText ? `${spokenText} ${sentence}` : sentence;
          const content = spokenText;
          if (!streamStarted) {
            streamStarted = true;
            firstAt = performance.now();
            speech = avatarBeginSpeech?.() ?? null;
            speechOpenRef.current = !!speech;
            streamSpokenRef.current = true;
            setMessages((prev) => [...prev, { role: "assistant", content }]);
          } else {
            setMessages((prev) => [
              ...prev.slice(0, -1),
              { role: "assistant", content },
            ]);
          }
          if (audio && speech) {
            speech.push(audio);
            audioMs += pcmBase64DurationMs(audio);
          } else {
            audioMs += estimateDurationMs(sentence);
          }
          // Safety net for the reveal, re-armed with the speech still ahead
          scheduleReveal(firstAt + audioMs - performance.now());
        });
        (speech as SpeechStream | null)?.end();
        // Re-arm the reveal for the audio still queued after the last sentence
        speechOpenRef.current = false;
        if (streamStarted) scheduleReveal(firstAt + audioMs - performance.now());
        return res;
      } catch (err) {
        (speech as SpeechStream | null)?.end();
        speechOpenRef.current = false;
        if (streamStarted) {
          // A half-spoken reply the backend dropped must not stay on screen
          avatarInterrupt?.();
          streamSpokenRef.current = false;
          setMessages((prev) => prev.slice(0, -1));
          streamStarted = false;
        }
        throw err;
      }
    };

    try {
      let res: ChatMessageResponse;
      try {
        res = await send(sid);
      } catch (err) {
        if (err instanceof ApiError && err.status === 404) {
          setStatus("processing");
          const newId = await recoverSession();
          if (!newId) throw err;
          res = await send(newId);
        } else {
          throw err;
        }
      }

      if (streamStarted) {
        // Final text (may carry an appended rebook note, already spoken)
        setMessages((prev) => [
          ...prev.slice(0, -1),
          { role: "assistant", content: res.response },
        ]);
      } else {
        setMessages((prev) => [
          ...prev,
          {
            role: "assistant",
            content: res.response,
            audioB64: res.audio_b64 ?? undefined,
          },
        ]);
      }
      updateData(res.collected_data);
      updateProgress(res.progress);
      setGuidedInputs(res.guided_inputs);
      setStatus("idle");
    } catch (err) {
      if (err instanceof ApiError && err.status === 400) {
        // The backend already submitted this booked session after inactivity —
        // fetch that (cached) result and show the success screen.
        await handleSubmit();
        return;
      }
      const errorMsg = customerMessage(err, ERRORS.generic);
      setMessages((prev) => [...prev, { role: "assistant", content: errorMsg }]);
      setStatus("error");
      setTimeout(() => setStatus("idle"), 2000);
    }
  }

  /** The customer went quiet — let Clara ask again instead of waiting forever. */
  async function handleSilenceNudge() {
    const sid = sessionIdRef.current;
    if (!sid || statusRef.current !== "idle" || showReview || submitted) return;

    setStatus("thinking");
    try {
      const res = await requestNudge(sid, wantedTtsFormat());
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: res.response,
          audioB64: res.audio_b64 ?? undefined,
        },
      ]);
    } catch {
      /* a failed reminder must not disturb the conversation */
    } finally {
      setStatus("idle");
    }
  }

  const assistantPending = revealedCount < messages.length;
  const agentBusy = status !== "idle" || assistantPending || micHold;

  // While the calendar booking UI is open, give the customer more quiet time
  // to pick a slot and type their e-mail before Clara nudges (45s vs 14s).
  const bookingUiOpen =
    guidedInputs?.input_type === "slots" &&
    !collectedData.booking &&
    status === "idle";

  const { voiceState } = useVoiceCapture({
    enabled: isVoice && hasSession && !submitted,
    paused: agentBusy || showReview,
    onUtterance: (text) => void handleSend(text),
    onSilenceNudge: () => void handleSilenceNudge(),
    nudgeMs: bookingUiOpen ? 45000 : 14000,
  });

  function stopLocalPlayback() {
    if (ttsAudioRef.current) {
      ttsAudioRef.current.pause();
      ttsAudioRef.current = null;
    }
  }

  /** Cut Clara short and jump straight to her written answer. */
  function handleSkipSpeech() {
    avatarInterrupt?.();
    stopLocalPlayback();
    clearIntroSequence();
    revealAll();
    setMicHold(false);
  }

  function handleModeChange(next: ChatMode) {
    if (next === mode) return;
    avatarInterrupt?.();
    stopLocalPlayback();
    clearIntroSequence();
    revealAll();
    // Switching to voice: Clara says her last message again so the customer can
    // answer by voice right away. Treated like a fresh reply: hidden until
    // spoken, which also keeps the mic and the choice UI closed meanwhile.
    if (next === "voice") {
      const all = messagesRef.current;
      const lastIsAssistant = all[all.length - 1]?.role === "assistant";
      lastSpokenIndexRef.current = all.length - (lastIsAssistant ? 2 : 1);
      if (lastIsAssistant) setRevealedCount(all.length - 1);
    }
    onModeChange(next);
  }

  function handleChipConfirm(values: string[]) {
    if (values.length > 0) {
      setGuidedInputs(null);
      handleSend(values.join(", "));
    }
  }

  function handleBudgetConfirm(value: string) {
    setGuidedInputs(null);
    handleSend(value);
  }

  /** Book the picked slot in Cal.com. Rejects so the picker can offer a retry. */
  async function handleBookSlot(start: string, attendee?: SlotAttendee) {
    const sid = sessionIdRef.current;
    if (!sid) throw new Error("Keine Sitzung");

    onUserActivity?.();
    clearIntroSequence();
    setStatus("thinking");

    try {
      const res = await bookSlot(sid, start, wantedTtsFormat(), attendee);
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: res.response,
          audioB64: res.audio_b64 ?? undefined,
        },
      ]);
      updateData(res.collected_data);
      updateProgress(res.progress);
      setGuidedInputs(res.guided_inputs ?? null);
      setStatus("idle");
    } catch (err) {
      setStatus("idle");
      throw err;
    }
  }

  async function handleSubmit() {
    const sid = sessionIdRef.current;
    if (!sid) return;
    setSubmitting(true);
    try {
      setStatus("processing");
      onChatReset?.();
      await submitRequest(sid);
      setSubmitting(false);
      setShowReview(false);
      setSubmitted(true);
      setStatus("idle");
    } catch {
      setSubmitting(false);
      setStatus("error");
      setTimeout(() => setStatus("idle"), 2000);
    }
  }

  function handleNewSession() {
    stopLocalPlayback();
    clearIntroSequence();
    avatarInterrupt?.();
    onChatReset?.();
    onRestart();
  }

  if (submitted) {
    return <SuccessScreen onNewSession={handleNewSession} />;
  }

  const showSubmitBar = Boolean(collectedData.booking) && status === "idle";
  const visibleMessages = messages.slice(0, revealedCount);

  // Choice UI (chips / slider / slots) waits for Clara to finish speaking —
  // same delay as the transcript reveal.
  const guidedReady =
    Boolean(guidedInputs) &&
    status === "idle" &&
    progress < 100 &&
    !assistantPending;

  const showChoiceOverlay =
    isVoice &&
    guidedReady &&
    (guidedInputs?.input_type === "chips" ||
      guidedInputs?.input_type === "slider" ||
      (guidedInputs?.input_type === "slots" && !collectedData.booking));

  // E-mail is typed in the calendar form — always collect it there when missing.
  const needsAttendee = !collectedData.contact_email;

  const chatLog = (
    <ChatLog
      messages={visibleMessages}
      status={status}
      progress={progress}
      guidedInputs={guidedInputs}
      showGuided={guidedReady}
      hideChoiceUi={isVoice}
      autoTts={isVoice}
      avatarConnected={avatarConnected}
      avatarSpeak={avatarSpeak}
      onChipConfirm={handleChipConfirm}
      onBudgetConfirm={handleBudgetConfirm}
      onBookSlot={isVoice ? undefined : handleBookSlot}
      needsAttendee={needsAttendee}
      attendeeName={collectedData.name ?? ""}
      attendeeEmail={collectedData.contact_email ?? ""}
    />
  );

  return (
    <main className="flex flex-1 min-w-0 overflow-hidden">
      {/* ── Voice mode: transcript in the left rail, avatar in the center ── */}
      {isVoice && (
        <div
          className={cn(
            "hidden lg:flex w-72 xl:w-80 shrink-0 flex-col border-r border-stone-200 bg-white transition-all duration-500",
            introSection === "chatlog" &&
              "ring-2 ring-inset ring-amber-400/60 bg-amber-50/40"
          )}
        >
          <div className="shrink-0 px-4 py-3 border-b border-stone-100">
            <h2
              className={cn(
                "text-[11px] font-semibold uppercase tracking-wider transition-colors duration-500",
                introSection === "chatlog" ? "text-amber-600" : "text-stone-400"
              )}
            >
              Gesprächsverlauf
            </h2>
          </div>
          <div ref={scrollRef} className="flex-1 overflow-y-auto">
            <div className="space-y-4 px-4 py-5">{chatLog}</div>
          </div>
        </div>
      )}

      <div className="flex flex-1 flex-col min-w-0">
        {isVoice ? (
          <div className="relative flex-1 min-h-0">
            {avatarSlot}
            {showChoiceOverlay && guidedInputs && (
              <div className="pointer-events-none absolute inset-0 z-20 flex items-end justify-center p-2 sm:p-4">
                {/* Scrolls inside the video area on short phone screens instead of being cut off */}
                <div className="pointer-events-auto max-h-full w-full max-w-md overflow-y-auto overscroll-contain">
                  {guidedInputs.input_type === "chips" && (
                    <GuidedChips
                      guidedInputs={guidedInputs}
                      onConfirm={handleChipConfirm}
                      variant="overlay"
                    />
                  )}
                  {guidedInputs.input_type === "slider" &&
                    guidedInputs.slider_config && (
                      <BudgetSlider
                        config={guidedInputs.slider_config}
                        onConfirm={handleBudgetConfirm}
                        variant="overlay"
                      />
                    )}
                  {guidedInputs.input_type === "slots" && (
                    <SlotPicker
                      variant="overlay"
                      onBook={handleBookSlot}
                      needsAttendee={needsAttendee}
                      initialName={collectedData.name ?? ""}
                      initialEmail={collectedData.contact_email ?? ""}
                    />
                  )}
                </div>
              </div>
            )}
          </div>
        ) : (
          /* ── Chat mode: the transcript takes the center stage ── */
          <div
            ref={scrollRef}
            className={cn(
              "flex-1 min-h-0 overflow-y-auto transition-colors duration-500",
              introSection === "chatlog" ? "bg-amber-50/40" : "bg-stone-50"
            )}
          >
            <div className="mx-auto max-w-2xl space-y-4 px-3 py-4 sm:px-6 sm:py-6">
              {chatLog}
            </div>
          </div>
        )}

        <div className="border-t border-stone-200 bg-white/90 backdrop-blur-xl">
          <div className="mx-auto max-w-2xl px-3 py-2.5 space-y-2.5 pb-[max(0.625rem,env(safe-area-inset-bottom))] sm:px-6 sm:py-3">
            {showSubmitBar && (
              <div className="flex items-center justify-center gap-4 animate-in fade-in slide-in-from-bottom-2 duration-300">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={handleNewSession}
                  className="rounded-full text-xs border-stone-300"
                >
                  {ACTIONS.newRequest}
                </Button>
                <div className="relative">
                  <span className="pointer-events-none absolute -inset-1 animate-ping rounded-full bg-emerald-400/25 [animation-duration:2s]" />
                  <Button
                    size="lg"
                    onClick={() => setShowReview(true)}
                    className="relative rounded-full bg-emerald-600 px-10 text-base font-semibold text-white shadow-lg shadow-emerald-600/30 transition-all hover:bg-emerald-500 hover:shadow-emerald-500/40 hover:scale-[1.03]"
                  >
                    {ACTIONS.submit}
                  </Button>
                </div>
              </div>
            )}

            {isVoice ? (
              <div className="flex flex-col items-center gap-2.5">
                <VoiceBar
                  voiceState={voiceState}
                  agentSpeaking={assistantPending}
                  thinking={status !== "idle" && !assistantPending}
                  onSkip={handleSkipSpeech}
                  onSwitchToText={() => handleModeChange("text")}
                />
                <ModeToggle mode={mode} onChange={handleModeChange} />
              </div>
            ) : (
              <div className="flex items-end gap-2 sm:gap-2.5">
                <ModeToggle mode={mode} onChange={handleModeChange} />
                <div className="min-w-0 flex-1">
                  <ChatInput
                    onSend={handleSend}
                    showMic={false}
                    disabled={
                      !hasSession || (status !== "idle" && status !== "error")
                    }
                    placeholder={
                      hasSession ? undefined : "Das Gespräch wird vorbereitet …"
                    }
                    highlight={introSection === "input"}
                  />
                </div>
              </div>
            )}
          </div>
        </div>
      </div>

      <ReviewDialog
        open={showReview}
        onOpenChange={setShowReview}
        data={collectedData}
        onSubmit={handleSubmit}
        submitting={submitting}
      />
    </main>
  );
}
