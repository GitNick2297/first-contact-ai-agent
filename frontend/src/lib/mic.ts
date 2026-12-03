/** Microphone selection shared by voice mode and push-to-talk. */

const AUDIO_CONSTRAINTS: MediaTrackConstraints = {
  echoCancellation: true,
  noiseSuppression: true,
  autoGainControl: true,
};

/** macOS Continuity hands the Mac an iPhone/iPad microphone; it often
 *  delivers no usable audio in the browser and vanishes on disconnect. */
export function isContinuityMic(label: string): boolean {
  return /iphone|ipad|continuity/i.test(label);
}

function pickLocalMic(
  devices: MediaDeviceInfo[],
  currentId: string | undefined
): MediaDeviceInfo | null {
  const candidates = devices.filter(
    (d) =>
      d.kind === "audioinput" &&
      d.deviceId &&
      d.deviceId !== currentId &&
      d.deviceId !== "communications" &&
      !isContinuityMic(d.label)
  );
  return (
    candidates.find((d) => /built-in|integriert|intern|macbook/i.test(d.label)) ??
    candidates[0] ??
    null
  );
}

/** Open the microphone, preferring the computer's own mic over Continuity. */
export async function openMicStream(): Promise<MediaStream> {
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: AUDIO_CONSTRAINTS,
  });
  const track = stream.getAudioTracks()[0];
  if (!track || !isContinuityMic(track.label)) return stream;

  try {
    const devices = await navigator.mediaDevices.enumerateDevices();
    const local = pickLocalMic(devices, track.getSettings().deviceId);
    if (!local) return stream;
    const localStream = await navigator.mediaDevices.getUserMedia({
      audio: { ...AUDIO_CONSTRAINTS, deviceId: { exact: local.deviceId } },
    });
    stream.getTracks().forEach((t) => t.stop());
    return localStream;
  } catch {
    return stream;
  }
}
