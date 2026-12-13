import { useCallback, useEffect, useRef, useState, useSyncExternalStore, type ReactNode } from "react";
import type { Api } from "../lib/api";
import { BrowserSpeech } from "../lib/browserSpeech";
import type { ChatStore } from "../lib/chatStore";
import { VoiceDictation } from "../lib/dictation";
import { MicIcon, SpeakerIcon } from "./Icons";
import { Microphone } from "../lib/segmentRecorder";
import { loadPhonon, PhononSpeech, usesPhonon } from "../lib/phononSpeech";
import { isPhononKey, phononVoiceFor } from "../lib/phononVoices";
import { KV_VOICE, kvGet } from "../lib/storage";
import { claimAudioSession } from "../lib/audioSession";
import { VoiceDebugLog } from "../lib/voiceDebug";
import { VoiceModeController, type VoicePhase } from "../lib/voiceMode";
import { playEarcon, unlockAudio } from "./feedback";
import { useChatState } from "./hooks";

/** Voice mode's screen (docs/tasks/voice-mode-android.md, after iOS
 * `VoiceModeView`): everything else goes away and one big button takes its
 * place, like a car-mode screen — usable at a glance, with a thumb. Press to
 * talk, press to send, press to interrupt. Leaving puts the user back in the
 * chat, where every voice turn is already an ordinary bubble: they went
 * through the same send and the same server transcript.
 *
 * An overlay inside Chat, under the approval card, so a request that arrives
 * mid-conversation still shows, with its tap, on this screen. It owns the
 * mode's lifetime: the screen staying awake and the controller start when it
 * mounts and end when it goes; the microphone is opened per press. */
export function VoiceMode({ store, api, onClose }: { store: ChatStore; api: Api; onClose: () => void }) {
  const [error, setError] = useState<string | null>(null);
  const [level, setLevel] = useState(0);

  // Built in the effect, not a memo, so each mount owns what it built and
  // tears down only that: StrictMode's mount-unmount-mount in development
  // otherwise closed the speech the second mount was still using.
  const [controller, setController] = useState<VoiceModeController | null>(null);
  // Outlives a StrictMode remount on purpose: it holds only timings.
  const debugLog = useRef(new VoiceDebugLog());
  const speechRef = useRef<PhononSpeech | null>(null);
  // The download's progress, 0 to 1, while there is one to show.
  const [download, setDownload] = useState<number | null>(null);
  const [copied, setCopied] = useState<string | null>(null);
  const state = useChatState(store);

  useEffect(() => {
    // Opened on each press and closed when that recording ends
    // (VoiceDictation), so the phone's mic indicator is on only while it is
    // recording. Opening on entry saved the press a few hundred ms, but kept
    // the iPhone's orange dot on for as long as the mode was open.
    // Heard with the phone set to silent: a page left at "auto" plays Web
    // Audio as ambient, which the switch mutes (lib/audioSession.ts). Held
    // from open to close, never switched mid-turn: switching to playback
    // while Marlow spoke muted the mic for half a second as it reopened and
    // left the level meter reading nothing (Mike's iPhone, 2026-12-13).
    // Claiming it with the mic opened on entry made the phone record silence;
    // with the mic opened on the press, as dictation does, it records.
    const releaseSession = claimAudioSession("play-and-record");
    const log = debugLog.current;
    const note = (event: string) => log.note(event);
    const sessionType = () =>
      (navigator as Navigator & { audioSession?: { type: string } }).audioSession?.type ?? "none";
    note(`opened, session ${sessionType()}`);
    // The mic track's state for the report, since a muted track records
    // silence.
    const microphone = new Microphone((c) =>
      navigator.mediaDevices.getUserMedia(c).then((stream) => {
        for (const t of stream.getAudioTracks()) {
          note(`mic open, muted=${t.muted}, session ${sessionType()}`);
          t.addEventListener("mute", () => note("mic muted"));
          t.addEventListener("unmute", () => note("mic unmuted"));
          t.addEventListener("ended", () => note("mic ended"));
        }
        return stream;
      }),
    );
    const browser = new BrowserSpeech();
    const speech = new PhononSpeech({
      fallback: browser,
      load: loadPhonon,
      makeContext: () => new AudioContext(),
      now: () => performance.now(),
    });
    speechRef.current = speech;
    speech.onSpeak = () => {
      log.latest?.spoke();
      note(`speaking, audio ${speech.audioState}, session ${sessionType()}`);
    };
    speech.onSynthesized = (ms, seconds) => log.latest?.synthesized(ms, seconds);
    speech.onLoad = (status) => setDownload(status.state === "loading" ? status.fraction : null);
    // The voice picked in Settings. Read long before the first reply, which
    // needs a press, a recording and a turn first. Phonon is only started,
    // and its model only fetched, for someone who reads with it; until then,
    // and for everyone else, replies are the browser's voice.
    void kvGet<string>(KV_VOICE)
      .catch(() => null)
      .then((v) => {
        const stored = v ?? null;
        // A Phonon voice is no voiceURI; the browser's voice stays its default.
        if (!isPhononKey(stored)) browser.setChosenVoice(stored);
        speech.setVoice(phononVoiceFor(stored).name);
        if (usesPhonon(stored)) speech.start();
      });
    const recorder = new VoiceDictation(
      api,
      microphone,
      setError,
      (l, threshold) => {
        log.latest?.level(l);
        setLevel(Math.min(1, l / Math.max(threshold * 4, 0.05)));
      },
      log,
    );
    const voice = new VoiceModeController({
      recorder,
      speech,
      send: (text) => {
        const id = store.sendSpoken(text);
        if (id) log.latest?.sent();
        return id;
      },
      earcon: playEarcon,
    });
    setController(voice);
    const notePhase = () => note(`phase ${voice.phase}, session ${sessionType()}, audio ${speech.audioState}`);
    notePhase();
    const offPhase = voice.subscribe(notePhase);
    const offProgress = store.onReplyProgress((id, text, marks) => voice.replyProgress(id, text, marks));

    // A car-mode screen: it stays on while the mode is open. The lock goes
    // whenever the page is hidden, so it is asked for again on return.
    let wakeLock: WakeLockSentinel | null = null;
    let left = false;
    const holdAwake = () => {
      if (document.visibilityState !== "visible" || !("wakeLock" in navigator)) return;
      navigator.wakeLock.request("screen").then(
        (lock) => {
          if (left) void lock.release().catch(() => {});
          else wakeLock = lock;
        },
        () => {},
      );
    };
    holdAwake();

    // Nothing keeps listening or speaking in the background: a page can't,
    // and iOS stops there too. Stop cleanly, send nothing, and let go of the
    // mic so the phone's indicator goes off; the next press reopens it.
    const onHidden = () => {
      note(`page ${document.visibilityState}`);
      if (document.visibilityState === "visible") {
        holdAwake();
        return;
      }
      voice.stopAll();
      microphone.close();
    };
    document.addEventListener("visibilitychange", onHidden);
    window.addEventListener("pagehide", onHidden);

    return () => {
      left = true;
      voice.stopAll();
      offPhase();
      releaseSession();
      offProgress();
      document.removeEventListener("visibilitychange", onHidden);
      window.removeEventListener("pagehide", onHidden);
      void wakeLock?.release().catch(() => {});
      speech.close();
      microphone.close();
    };
  }, [store, api]);

  const subscribe = useCallback((fn: () => void) => controller?.subscribe(fn) ?? (() => {}), [controller]);
  const phase = useSyncExternalStore(subscribe, () => controller?.getPhase() ?? "idle");
  useEffect(() => controller?.messagesChanged(state.messages), [controller, state.messages]);
  const approvalId = state.pendingPermission?.request_id ?? null;
  useEffect(() => controller?.approvalChanged(approvalId), [controller, approvalId]);

  const copyDebug = () => {
    const log = debugLog.current;
    log.voice = speechRef.current?.voiceName ?? log.voice;
    log.voices = speechRef.current?.englishVoices ?? log.voices;
    const text = log.format({ build: typeof __WEB_BUILD__ === "string" ? __WEB_BUILD__ : "dev" });
    const done = (label: string) => {
      setCopied(label);
      setTimeout(() => setCopied(null), 2000);
    };
    navigator.clipboard?.writeText(text).then(
      () => done("Copied"),
      () => done("Couldn't copy"),
    ) ?? done("Couldn't copy");
  };

  const press = () => {
    unlockAudio();
    speechRef.current?.unlock();
    controller?.press();
  };

  return (
    <div className="voice-mode" role="dialog" aria-label="Voice mode" data-testid="voice-mode">
      <button type="button" className="voice-close" aria-label="Leave voice mode" onClick={onClose}>
        ✕
      </button>
      <div className="voice-centre">
        <p className="voice-caption" aria-hidden="true">
          {CAPTION[phase]}
        </p>
        <button
          type="button"
          className={`voice-button voice-${phase}`}
          onClick={press}
          disabled={phase === "transcribing"}
          aria-label={LABEL[phase]}
          data-phase={phase}
        >
          <span className="voice-icon" aria-hidden="true">
            {ICON[phase]}
          </span>
          {phase === "recording" && <LevelMeter level={level} />}
        </button>
        {error ? (
          <p className="voice-notice" role="status">
            {error}
          </p>
        ) : (
          // Quiet, and only while there is a download to show. Nothing when it
          // fails: the debug report says why (it reads in the browser's voice).
          download !== null && (
            <p className="voice-notice" role="status">
              Downloading Marlow's voice… {Math.round(download * 100)}%
            </p>
          )
        )}
      </div>
      {/* For a user to paste back to whoever looks after their box: cuts,
          timings and the voice, never the words (lib/voiceDebug.ts). */}
      <button type="button" className="voice-debug" onClick={copyDebug} data-testid="voice-debug">
        {copied ?? "Copy debug info"}
      </button>
    </div>
  );
}

function LevelMeter({ level }: { level: number }) {
  const ref = useRef<HTMLSpanElement>(null);
  // Set through the CSSOM, not a style attribute: the CSP has no
  // 'unsafe-inline' for styles.
  useEffect(() => {
    ref.current?.style.setProperty("--level", String(level));
  }, [level]);
  return (
    <span className="voice-meter" aria-hidden="true">
      <span ref={ref} className="voice-meter-fill" />
    </span>
  );
}

const CAPTION: Record<VoicePhase, string> = {
  idle: "Tap to talk",
  starting: "Starting the mic…",
  recording: "Listening — tap to send",
  transcribing: "Transcribing…",
  waiting: "Marlow is thinking — tap to interrupt",
  speaking: "Tap to interrupt",
};

const LABEL: Record<VoicePhase, string> = {
  idle: "Talk to Marlow",
  starting: "Starting the microphone, tap to cancel",
  recording: "Send",
  transcribing: "Transcribing",
  waiting: "Interrupt and talk",
  speaking: "Interrupt and talk",
};

const ICON: Record<VoicePhase, ReactNode> = {
  idle: <MicIcon size="1em" />,
  starting: <MicIcon size="1em" />,
  recording: "↑",
  transcribing: "…",
  waiting: "…",
  speaking: <SpeakerIcon size="1em" />,
};
