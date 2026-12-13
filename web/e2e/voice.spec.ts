// Web dictation and voice mode (docs/tasks/voice-mode-android.md), in a real
// Chromium against the dev server. The microphone is Chromium's fake device
// (a tone, playwright.config.ts), so what is recorded is real WebM/Opus from
// MediaRecorder; transcription is answered here at the route, since the dev
// server has no model; speechSynthesis is replaced by a recorder of what would
// be said, since headless Chromium has no voices. Nothing here hears audio.
import { composerInput, expect, test, type Page } from "./fixtures";

interface Upload {
  seq: number;
  final: boolean;
  type: string;
  bytes: number;
  head: string;
}

/** Answers /v1/transcribe with `heard`, and records every upload. */
async function fakeTranscription(page: Page, heard: string): Promise<Upload[]> {
  const uploads: Upload[] = [];
  await page.route("**/v1/transcribe**", async (route) => {
    const req = route.request();
    if (req.method() === "GET") return route.fulfill({ json: { available: true } });
    const url = new URL(req.url());
    const body = req.postDataBuffer() ?? Buffer.alloc(0);
    uploads.push({
      seq: Number(url.searchParams.get("seq")),
      final: url.searchParams.get("final") === "true",
      type: req.headers()["content-type"] ?? "",
      bytes: body.length,
      head: body.subarray(0, 4).toString("hex"),
    });
    return route.fulfill({ json: { seq: 0, text: heard, final: true, transcript: heard } });
  });
  // Phonon is the default voice, and its model comes from Hugging Face. Left
  // reachable, the download raced the reply: when it won, the reply was read
  // through an AudioContext, correctly and aloud, and the recorder below saw
  // only unlock()'s empty utterance. That read as `[""]` and a timeout in most
  // runs on a fast connection (2026-11-06). With the model unreachable every
  // reply takes the browser's voice, the promise that voice mode is never
  // silent; phononSpeech.test.ts covers the Phonon route.
  await page.context().route("https://huggingface.co/**", (route) => route.abort());
  await page.addInitScript(() => {
    const w = window as unknown as { __spoken: string[] };
    w.__spoken = [];
    const fake = {
      speaking: false,
      pending: false,
      getVoices: () => [],
      addEventListener: () => {},
      removeEventListener: () => {},
      cancel: () => {},
      speak(u: SpeechSynthesisUtterance) {
        w.__spoken.push(u.text);
        setTimeout(() => u.onend?.(new Event("end") as SpeechSynthesisEvent), 50);
      },
    };
    Object.defineProperty(window, "speechSynthesis", { value: fake, configurable: true });
  });
  return uploads;
}

function messagePosts(page: Page): Array<Record<string, unknown>> {
  const posts: Array<Record<string, unknown>> = [];
  page.on("request", (r) => {
    if (r.method() === "POST" && new URL(r.url()).pathname === "/v1/message") posts.push(r.postDataJSON());
  });
  return posts;
}

const bigButton = (page: Page) => page.locator(".voice-button");

test("voice mode: talk, send as spoken, hear the reply, and every turn is in the chat", async ({ newDevice }) => {
  let uploads: Upload[] = [];
  const heard = `what is on today ${Date.now().toString(36)}`;
  const { page } = await newDevice({
    setup: async (p) => {
      uploads = await fakeTranscription(p, heard);
    },
  });
  const posts = messagePosts(page);

  await page.getByTestId("voice-open").click();
  await expect(page.getByTestId("voice-mode")).toBeVisible();
  await expect(bigButton(page)).toHaveAttribute("data-phase", "idle");

  await bigButton(page).click();
  await expect(bigButton(page)).toHaveAttribute("data-phase", "recording");
  await page.waitForTimeout(1_500);
  await bigButton(page).click();

  // Sent spoken, and Marlow's reply read out sentence by sentence.
  await expect.poll(() => posts.length).toBe(1);
  expect(posts[0]).toMatchObject({ text: heard, spoken: true });
  await expect
    .poll(() => page.evaluate(() => (window as unknown as { __spoken: string[] }).__spoken), { timeout: 30_000 })
    .toContain("This reply streamed in small deltas, as a real one does.");
  await expect(bigButton(page)).toHaveAttribute("data-phase", "idle", { timeout: 30_000 });

  // One upload: a real WebM file (EBML magic) from MediaRecorder, as Opus.
  expect(uploads).toHaveLength(1);
  expect(uploads[0]).toMatchObject({ seq: 0, final: true, head: "1a45dfa3" });
  expect(uploads[0].type).toMatch(/^audio\/webm;\s*codecs=opus$/);
  expect(uploads[0].bytes).toBeGreaterThan(1_000);

  // The debug report: the cut, the timings and the voice, never the words.
  await page.context().grantPermissions(["clipboard-read", "clipboard-write"]);
  await page.getByTestId("voice-debug").click();
  await expect(page.getByTestId("voice-debug")).toHaveText("Copied");
  const report = await page.evaluate(() => navigator.clipboard.readText());
  expect(report).toContain("Marlow voice mode debug");
  expect(report).toMatch(/seg 0: \d+\.\d s, cut: release/);
  expect(report).toMatch(/release -> text: \d+ ms \(\d+ words\)/);
  expect(report).toMatch(/release -> first speech: \d+ ms/);
  expect(report).toContain("Phonon not in use");
  expect(report).not.toContain(heard);

  // Leaving puts the user back in the chat, where the turn is an ordinary bubble.
  await page.getByRole("button", { name: "Leave voice mode" }).click();
  await expect(page.getByTestId("voice-mode")).toHaveCount(0);
  await expect(page.locator(".row[data-role=user]").filter({ hasText: heard })).toBeVisible();
});

/** The mic is open only while recording, so the phone's mic indicator means
 * what it says (Mike, 2026-12-13: on an iPhone the orange dot stayed on for
 * as long as voice mode was open). Counts getUserMedia streams and live tracks. */
test("voice mode: the mic opens on the press and closes once the recording ends", async ({ newDevice }) => {
  const { page } = await newDevice({
    setup: async (p) => {
      await fakeTranscription(p, "hello there");
      await p.addInitScript(() => {
        const w = window as unknown as { __opens: number; __tracks: MediaStreamTrack[] };
        w.__opens = 0;
        w.__tracks = [];
        const real = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
        navigator.mediaDevices.getUserMedia = async (c) => {
          const stream = await real(c);
          w.__opens += 1;
          w.__tracks.push(...stream.getTracks());
          return stream;
        };
      });
    },
  });
  const mic = () =>
    page.evaluate(() => {
      const w = window as unknown as { __opens: number; __tracks: MediaStreamTrack[] };
      return { opens: w.__opens, live: w.__tracks.filter((t) => t.readyState === "live").length };
    });
  await page.getByTestId("voice-open").click();
  await expect(bigButton(page)).toBeVisible();
  await page.waitForTimeout(800);
  expect(await mic()).toEqual({ opens: 0, live: 0 });
  await bigButton(page).click();
  await expect(bigButton(page)).toHaveAttribute("data-phase", "recording");
  await expect.poll(mic).toEqual({ opens: 1, live: 1 });
  await page.waitForTimeout(800);
  await bigButton(page).click();
  await expect.poll(async () => (await mic()).live).toBe(0);
  await page.getByRole("button", { name: "Leave voice mode" }).click();
});

test("voice mode: leaving mid-recording sends nothing", async ({ newDevice }) => {
  let uploads: Upload[] = [];
  const { page } = await newDevice({
    setup: async (p) => {
      uploads = await fakeTranscription(p, "never sent");
    },
  });
  const posts = messagePosts(page);
  await page.getByTestId("voice-open").click();
  await bigButton(page).click();
  await expect(bigButton(page)).toHaveAttribute("data-phase", "recording");
  await page.waitForTimeout(800);
  await page.getByRole("button", { name: "Leave voice mode" }).click();
  await page.waitForTimeout(1_500);
  expect(uploads).toHaveLength(0);
  expect(posts).toHaveLength(0);
});

test("dictation: the mic types what was heard into the draft, and sends nothing itself", async ({ newDevice }) => {
  const heard = "pick up oat milk";
  const { page } = await newDevice({
    setup: async (p) => {
      await fakeTranscription(p, heard);
    },
  });
  const posts = messagePosts(page);
  await composerInput(page).fill("Reminder:");
  const mic = page.getByTestId("mic");
  await mic.click();
  await expect(mic).toHaveAttribute("aria-pressed", "true");
  await page.waitForTimeout(1_000);
  await mic.click();
  await expect(composerInput(page)).toHaveValue(`Reminder: ${heard}`);
  expect(posts).toHaveLength(0);
});

/** iOS mutes an "ambient" page on the silent switch, so voice mode holds
 * play-and-record from open to close (lib/audioSession.ts). Claimed with the
 * mic opened on entry, the phone recorded silence; with the mic opened on the
 * press it records (Mike's iPhone, 2026-12-13). Chromium has no audioSession,
 * so a stand-in records the type. */
test("voice mode holds play-and-record while open, through a whole turn, and hands it back", async ({ newDevice }) => {
  const { page } = await newDevice({
    setup: async (p) => {
      await fakeTranscription(p, "anything");
      await p.addInitScript(() => {
        Object.defineProperty(navigator, "audioSession", { value: { type: "auto" }, configurable: true });
      });
    },
  });
  const sessionType = () => page.evaluate(() => (navigator as unknown as { audioSession: { type: string } }).audioSession.type);
  expect(await sessionType()).toBe("auto");
  await page.getByTestId("voice-open").click();
  await expect(bigButton(page)).toBeVisible();
  expect(await sessionType()).toBe("play-and-record");
  await bigButton(page).click();
  await expect(bigButton(page)).toHaveAttribute("data-phase", "recording");
  expect(await sessionType()).toBe("play-and-record");
  await page.waitForTimeout(500);
  await bigButton(page).click();
  await expect(bigButton(page)).not.toHaveAttribute("data-phase", "recording");
  expect(await sessionType()).toBe("play-and-record");
  await page.getByRole("button", { name: "Leave voice mode" }).click();
  expect(await sessionType()).toBe("auto");
});

/** Send while dictating ends it and sends what was typed plus what was heard,
 * as on iOS: stop means "let me look at it", send means "send it". The web
 * had only the stop (an Android-client user on an iPhone, 2026-12-12). */
test("dictation: send while recording stops, transcribes and sends it all in one go", async ({ newDevice }) => {
  const heard = "pick up oat milk";
  let uploads: Upload[] = [];
  const { page } = await newDevice({
    setup: async (p) => {
      uploads = await fakeTranscription(p, heard);
    },
  });
  const posts = messagePosts(page);
  await composerInput(page).fill("Reminder:");
  const mic = page.getByTestId("mic");
  await mic.click();
  await expect(mic).toHaveAttribute("aria-pressed", "true");
  await page.waitForTimeout(1_000);
  await page.getByRole("button", { name: "Send" }).click();
  await expect.poll(() => posts.length).toBe(1);
  expect(posts[0].text).toBe(`Reminder: ${heard}`);
  expect(uploads.some((u) => u.final)).toBe(true);
  await expect(composerInput(page)).toHaveValue("");
  await expect(mic).toHaveAttribute("aria-pressed", "false");
});

/** Dictation holds the mic's session too, so a read-aloud still releasing as
 * the mic opens, or a Settings preview over it, can't leave the capture in a
 * playback-only session (lib/audioSession.ts). */
test("dictation holds play-and-record while recording, and hands it back after", async ({ newDevice }) => {
  const { page } = await newDevice({
    setup: async (p) => {
      await fakeTranscription(p, "anything");
      await p.addInitScript(() => {
        Object.defineProperty(navigator, "audioSession", { value: { type: "auto" }, configurable: true });
      });
    },
  });
  const sessionType = () => page.evaluate(() => (navigator as unknown as { audioSession: { type: string } }).audioSession.type);
  const mic = page.getByTestId("mic");
  await mic.click();
  await expect(mic).toHaveAttribute("aria-pressed", "true");
  expect(await sessionType()).toBe("play-and-record");
  await page.waitForTimeout(500);
  await mic.click();
  await expect(mic).toHaveAttribute("aria-pressed", "false");
  await expect.poll(sessionType).toBe("auto");
});

test("dictation: send with nothing heard and nothing typed sends nothing and leaves the field ready", async ({ newDevice }) => {
  const { page } = await newDevice({
    setup: async (p) => {
      await fakeTranscription(p, "");
    },
  });
  const posts = messagePosts(page);
  const mic = page.getByTestId("mic");
  await mic.click();
  await expect(mic).toHaveAttribute("aria-pressed", "true");
  await page.waitForTimeout(500);
  await page.getByRole("button", { name: "Send" }).click();
  await expect(mic).toHaveAttribute("aria-pressed", "false");
  await expect(composerInput(page)).toBeFocused();
  expect(posts).toHaveLength(0);
});

/** As text they were whatever the device's emoji font drew, and 〰 was a
 * squiggle (Mike, 2026-11-06). */
test("the mic and voice mode draw their own icons, with a stop to end dictating", async ({ newDevice }) => {
  const { page } = await newDevice({
    setup: async (p) => {
      await fakeTranscription(p, "anything");
    },
  });
  const mic = page.getByTestId("mic");
  await expect(mic.locator('svg[data-icon="mic"]')).toBeVisible();
  await expect(mic).toHaveText("");
  const voiceOpen = page.getByTestId("voice-open");
  await expect(voiceOpen.locator('svg[data-icon="waveform"]')).toBeVisible();
  await expect(voiceOpen).toHaveText("");

  await mic.click();
  await expect(mic.locator('svg[data-icon="stop"]')).toBeVisible();
  await page.waitForTimeout(500);
  await mic.click();
  await expect(mic.locator('svg[data-icon="mic"]')).toBeVisible();

  await composerInput(page).fill("");
  await voiceOpen.click();
  await expect(bigButton(page).locator('svg[data-icon="mic"]')).toBeVisible();
});

test("no mic and no voice mode when the box can't transcribe", async ({ page }) => {
  // The dev server has no model: GET /v1/transcribe says so.
  await expect(composerInput(page)).toBeVisible();
  await page.waitForTimeout(500);
  await expect(page.getByTestId("mic")).toHaveCount(0);
  await expect(page.getByTestId("voice-open")).toHaveCount(0);
});

