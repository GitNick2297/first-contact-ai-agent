"use client";

import { useMemo, useState } from "react";
import type { ChatMode, CollectedData } from "@/types";
import { Header } from "@/components/layout/header";
import { SiteFooter } from "@/components/layout/site-footer";
import { Sidebar } from "@/components/layout/sidebar";
import { ChatContainer, type IntroSection } from "@/components/chat/chat-container";
import { ModeSelect } from "@/components/chat/mode-select";
import { AvatarPanel } from "@/components/avatar/avatar-panel";
import { useAvatar } from "@/hooks/use-avatar";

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

export default function Home() {
  const [mode, setMode] = useState<ChatMode | null>(null);
  const [progress, setProgress] = useState(0);
  const [collectedData, setCollectedData] = useState<CollectedData>(EMPTY_DATA);
  const [introSection, setIntroSection] = useState<IntroSection>(null);
  const avatar = useAvatar();
  const avatarSlot = useMemo(() => <AvatarPanel avatar={avatar} />, [avatar]);

  function selectMode(next: ChatMode) {
    setMode(next);
    if (next === "voice") avatar.startAvatar();
    else avatar.stopAvatar();
  }

  function restart() {
    avatar.stopAvatar();
    setMode(null);
    setProgress(0);
    setCollectedData(EMPTY_DATA);
    setIntroSection(null);
  }

  return (
    <div className="flex h-dvh flex-col bg-stone-50">
      <Header progress={progress} />
      <div className="flex flex-1 overflow-hidden">
        {mode === null ? (
          <ModeSelect onSelect={selectMode} />
        ) : (
          <>
            <ChatContainer
              mode={mode}
              onModeChange={selectMode}
              onRestart={restart}
              onProgressChange={setProgress}
              onDataChange={setCollectedData}
              avatarStatus={avatar.status}
              avatarSpeak={avatar.speak}
              avatarSpeakAudio={avatar.speakAudio}
              avatarBeginSpeech={avatar.beginSpeech}
              avatarInterrupt={avatar.interrupt}
              avatarConnected={
                avatar.status === "connected" || avatar.status === "speaking"
              }
              onUserActivity={avatar.notifyActivity}
              onChatReset={avatar.stopAvatar}
              avatarSlot={avatarSlot}
              onIntroSectionChange={setIntroSection}
            />
            <Sidebar
              data={collectedData}
              progress={progress}
              className="hidden xl:flex"
              highlight={introSection === "sidebar"}
            />
          </>
        )}
      </div>
      <SiteFooter />
    </div>
  );
}
