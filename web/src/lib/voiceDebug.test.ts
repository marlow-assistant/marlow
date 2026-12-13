import { describe, expect, it } from "vitest";
import { VoiceDebugLog } from "./voiceDebug";

describe("VoiceDebugLog", () => {
  it("reports how fast Phonon made the audio against how long it plays", () => {
    const log = new VoiceDebugLog(() => 0);
    const u = log.start();
    u.released();
    u.synthesized(900, 2);
    u.synthesized(600, 1);
    const text = log.format({ userAgent: "ua", build: "b" });
    // 1.5 s to make 3 s of audio: half the audio's length.
    expect(text).toContain("synthesis: 3.0 s of audio in 1.5 s (0.50 x real time)");
  });

  it("says nothing of synthesis where the browser's voice read the reply", () => {
    const log = new VoiceDebugLog(() => 0);
    log.start().released();
    expect(log.format()).not.toContain("synthesis");
  });

  it("reports the loudest level each recording heard, so silence shows as silence", () => {
    const log = new VoiceDebugLog(() => 0);
    const u = log.start();
    u.level(0.004);
    u.level(0.0312);
    u.level(0.01);
    u.released();
    expect(log.format()).toContain("peak level 0.0312");
  });

  it("keeps a timeline of audio events against the mode's start", () => {
    let now = 1000;
    const log = new VoiceDebugLog(() => now);
    now = 1250;
    log.note("session -> playback");
    now = 2000;
    log.note("mic open, muted=false");
    const text = log.format();
    expect(text).toContain("events:");
    expect(text).toContain("  +250 ms session -> playback");
    expect(text).toContain("  +1000 ms mic open, muted=false");
  });

  it("keeps only the latest events", () => {
    let now = 0;
    const log = new VoiceDebugLog(() => now);
    for (let i = 0; i < 60; i++) {
      now = i;
      log.note(`e${i}`);
    }
    const text = log.format();
    expect(text).not.toContain(" e0\n");
    expect(text).toContain(" e59");
    expect(text.split("\n").filter((l) => /^  \+\d+ ms e/.test(l))).toHaveLength(40);
  });
});
