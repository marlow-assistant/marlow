// Safari's `navigator.audioSession` (iOS 17+). Left at "auto", a page playing
// Web Audio is "ambient": the iPhone's silent switch mutes it. Voice mode's
// Phonon voice, read-aloud and Settings' previews all play through an
// AudioContext, so on a phone set to silent the web client made each reply
// and played it to no one, while the native app, which reads as
// `.spokenAudio`, was heard (an iPhone home-screen user, 2026-12-12: the
// debug report showed first speech at 4.9 s and nothing came out). Other
// browsers have no audioSession, and this does nothing there.
//
// Voice mode holds play-and-record from open to close. The first try,
// claiming it with the mic opened on entry, made Mike's iPhone record silence
// (2026-12-13: 3.8 s recorded, a 5 KB upload, 0 words). A lab of three ways
// on the same phone, the mic now opened on each press: holding play-and-record
// worked; switching to playback while Marlow spoke muted the mic for half a
// second as it reopened; playing through an <audio> element looped glitched
// audio after the app was swiped away.
//
// Claims, not a plain setter, because the users overlap: read-aloud stops as
// voice mode or a dictation opens, and its release can land after; Settings
// can preview a voice over a dictation still recording. A claim that
// records wins over any playback one, since a playback-only session can cut
// a live capture on iOS; otherwise the newest decides, and with none, "auto".

export type AudioSessionType = "auto" | "playback" | "play-and-record";

interface AudioSessionLike {
  type: string;
}

let claims: { type: AudioSessionType }[] = [];

function apply(): void {
  const session = (navigator as Navigator & { audioSession?: AudioSessionLike }).audioSession;
  if (!session) return;
  const type = claims.some((c) => c.type === "play-and-record") ? "play-and-record" : (claims.at(-1)?.type ?? "auto");
  try {
    if (session.type !== type) session.type = type;
  } catch {
    // A type this Safari doesn't know: it stays as it was.
  }
}

/** Holds the page's audio session at `type` until the returned release is
 * called. "playback" plays through the silent switch; "play-and-record" does
 * too and keeps the microphone usable, for voice mode. */
export function claimAudioSession(type: AudioSessionType): () => void {
  const claim = { type };
  claims.push(claim);
  apply();
  return () => {
    const before = claims.length;
    claims = claims.filter((c) => c !== claim);
    if (claims.length !== before) apply();
  };
}

export function resetAudioSessionForTests(): void {
  claims = [];
}
