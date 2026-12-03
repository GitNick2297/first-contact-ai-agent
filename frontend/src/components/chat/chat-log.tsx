"use client";

import type { ChatStatus, GuidedInputs, Message } from "@/types";
import { ChatMessage } from "./chat-message";
import { StatusIndicator } from "./status-indicator";
import { GuidedChips } from "./guided-chips";
import { BudgetSlider } from "./budget-slider";
import { SlotPicker, type SlotAttendee } from "./slot-picker";

interface ChatLogProps {
  messages: Message[];
  status: ChatStatus;
  progress: number;
  guidedInputs: GuidedInputs | null;
  /** Hold chips/slider/slots until Clara has finished speaking her reply */
  showGuided?: boolean;
  autoTts: boolean;
  avatarConnected: boolean;
  avatarSpeak?: (text: string) => void;
  onChipConfirm: (values: string[]) => void;
  onBudgetConfirm: (value: string) => void;
  /** Omitted in voice mode, where pickers float over the avatar instead */
  onBookSlot?: (start: string, attendee?: SlotAttendee) => Promise<void>;
  /** When true, chips/slider are rendered as an overlay elsewhere */
  hideChoiceUi?: boolean;
  needsAttendee?: boolean;
  attendeeName?: string;
  attendeeEmail?: string;
}

export function ChatLog({
  messages,
  status,
  progress,
  guidedInputs,
  showGuided = true,
  autoTts,
  avatarConnected,
  avatarSpeak,
  onChipConfirm,
  onBudgetConfirm,
  onBookSlot,
  hideChoiceUi = false,
  needsAttendee = false,
  attendeeName = "",
  attendeeEmail = "",
}: ChatLogProps) {
  const ready =
    showGuided &&
    !hideChoiceUi &&
    guidedInputs &&
    status === "idle" &&
    progress < 100;

  return (
    <>
      {messages.map((msg, i) => (
        <ChatMessage
          key={i}
          message={msg}
          autoTts={autoTts}
          avatarConnected={avatarConnected}
          avatarSpeak={avatarSpeak}
        />
      ))}

      {(status === "thinking" ||
        status === "analyzing" ||
        status === "processing") && <StatusIndicator status={status} />}

      {ready && guidedInputs.input_type === "chips" && (
        <GuidedChips guidedInputs={guidedInputs} onConfirm={onChipConfirm} />
      )}

      {ready &&
        guidedInputs.input_type === "slider" &&
        guidedInputs.slider_config && (
          <BudgetSlider
            config={guidedInputs.slider_config}
            onConfirm={onBudgetConfirm}
          />
        )}

      {ready && guidedInputs.input_type === "slots" && onBookSlot && (
        <div className="sm:ml-[44px]">
          <SlotPicker
            variant="inline"
            onBook={onBookSlot}
            needsAttendee={needsAttendee}
            initialName={attendeeName}
            initialEmail={attendeeEmail}
          />
        </div>
      )}
    </>
  );
}
