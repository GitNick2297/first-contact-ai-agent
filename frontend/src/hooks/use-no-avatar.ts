"use client";

import type { AvatarHandle } from "./avatar-types";

const noop = () => {};

/** NEXT_PUBLIC_AVATAR_PROVIDER=none: voice mode without video. The chat falls
 *  back to plain browser playback because the avatar never connects. */
const NO_AVATAR: AvatarHandle = {
  enabled: false,
  status: "inactive",
  errorMessage: null,
  startAvatar: noop,
  stopAvatar: noop,
  speak: noop,
  speakAudio: noop,
  beginSpeech: () => null,
  interrupt: noop,
  reconnect: noop,
  bindVideo: noop,
  notifyActivity: noop,
};

export function useNoAvatar(): AvatarHandle {
  return NO_AVATAR;
}
