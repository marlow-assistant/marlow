import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { claimAudioSession, resetAudioSessionForTests } from "./audioSession";

describe("claimAudioSession", () => {
  let session: { type: string };

  beforeEach(() => {
    session = { type: "auto" };
    Object.defineProperty(navigator, "audioSession", { value: session, configurable: true });
    resetAudioSessionForTests();
  });

  afterEach(() => {
    delete (navigator as { audioSession?: unknown }).audioSession;
  });

  it("sets the type while held and puts back auto on release", () => {
    const release = claimAudioSession("playback");
    expect(session.type).toBe("playback");
    release();
    expect(session.type).toBe("auto");
  });

  it("the latest claim wins, and releasing it hands back to the one before", () => {
    const reading = claimAudioSession("playback");
    const voice = claimAudioSession("play-and-record");
    expect(session.type).toBe("play-and-record");
    voice();
    expect(session.type).toBe("playback");
    reading();
    expect(session.type).toBe("auto");
  });

  it("an earlier claim released out of order doesn't clobber the later one", () => {
    // Read-aloud stops as voice mode opens, and its release can land after
    // voice mode's claim.
    const reading = claimAudioSession("playback");
    const voice = claimAudioSession("play-and-record");
    reading();
    expect(session.type).toBe("play-and-record");
    voice();
    expect(session.type).toBe("auto");
  });

  it("a claim that records outranks a newer playback one: the mic in use wins", () => {
    // A dictation under a Settings preview, or a read still releasing as the
    // mic opens: a playback-only session can cut the capture on iOS.
    const dictation = claimAudioSession("play-and-record");
    const preview = claimAudioSession("playback");
    expect(session.type).toBe("play-and-record");
    dictation();
    expect(session.type).toBe("playback");
    preview();
    expect(session.type).toBe("auto");
  });

  it("releasing twice is harmless", () => {
    const a = claimAudioSession("playback");
    const b = claimAudioSession("play-and-record");
    b();
    b();
    expect(session.type).toBe("playback");
    a();
  });

  it("does nothing where the browser has no audio session", () => {
    delete (navigator as { audioSession?: unknown }).audioSession;
    const release = claimAudioSession("playback");
    expect(() => release()).not.toThrow();
  });
});
