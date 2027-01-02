// Files beyond photos and the Android share target (docs/tasks/share-and-files.md,
// Phases 2 and 4; the wire is share-and-files-wire.md). The server half is
// built separately, so these tests serve the server's side themselves: the send
// is answered by a mock and the transcript, attachments and share entries are
// seeded, so what is checked is the client: the request body's shape, the chips,
// and that opening a file never runs it.
import {
  composerInput,
  expect,
  pngBuffer,
  rectOf,
  recordMessages,
  send,
  test,
  uniq,
  type Page,
} from "./fixtures";

const DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
const MB = 1024 * 1024;

const pdf = () => ({ name: "Plan.pdf", mimeType: "application/pdf", buffer: Buffer.from("%PDF-1.4\n".padEnd(1234, " ")) });
const docx = () => ({ name: "Trip notes.docx", mimeType: DOCX, buffer: Buffer.from("PK\u0003\u0004".padEnd(2048, "x")) });
// A type nobody has heard of: staged like any other, with no notice.
const numbers = () => ({ name: "Budget.numbers", mimeType: "", buffer: Buffer.from("not really numbers") });
const png = () => ({ name: "photo.png", mimeType: "image/png", buffer: pngBuffer(64, 48) });

/** Answers the send and the poll of its turn, so a file send ends as an
 * ordinary exchange without the server half. */
async function mockSend(page: Page): Promise<void> {
  await page.route("**/v1/message", (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ turn_id: "turn-files" }) }),
  );
  await page.route("**/v1/turn/turn-files*", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        turn_id: "turn-files",
        status: "done",
        result_text: "Got them.",
        activities: [],
        partial_text: "",
        partial_text_marks: [],
      }),
    }),
  );
}

test("CMP-5: a PDF, a docx and a .numbers file stage as rows under the photos, one per line, named in full, each removable", async ({
  page,
}) => {
  const input = page.getByTestId("attach-input");
  expect(await input.getAttribute("accept"), "no type filter on the file input").toBeNull();
  await input.setInputFiles([png(), pdf(), docx(), numbers()]);

  const chips = page.getByTestId("file-chip");
  await expect(chips).toHaveCount(3);
  await expect(page.locator(".notice"), "an unfamiliar type is not refused").toHaveCount(0);
  const photo = await rectOf(page.getByTestId("preview").first());
  const rects = await Promise.all([0, 1, 2].map((i) => rectOf(chips.nth(i))));
  // Stacked: one per line, below the photo, each wider than a tile.
  expect(rects[0].top).toBeGreaterThanOrEqual(photo.bottom);
  expect(rects[1].top).toBeGreaterThanOrEqual(rects[0].bottom);
  expect(rects[2].top).toBeGreaterThanOrEqual(rects[1].bottom);
  for (const r of rects) {
    expect(Math.abs(r.left - rects[0].left)).toBeLessThan(1);
    expect(r.width).toBeGreaterThan(200);
  }
  // A name that fits is shown whole, beside its size and a type icon.
  await expect(chips.nth(0)).toContainText("Plan.pdf");
  await expect(chips.nth(0)).toContainText("1.2 KB");
  await expect(chips.nth(1)).toContainText("Trip notes.docx");
  await expect(chips.nth(1)).toHaveAttribute("title", "Trip notes.docx");
  await expect(chips.nth(0).locator("svg"), "a type icon").toHaveCount(1);

  await chips.nth(2).getByRole("button", { name: "Remove Budget.numbers" }).click();
  await expect(chips).toHaveCount(2);
  await expect(page.locator("button.send")).toBeVisible(); // a file alone is sendable
});

test("CMP-5: photos and files share one six-item cap and the size limits are the client's to check", async ({
  page,
}) => {
  const input = page.getByTestId("attach-input");
  await input.setInputFiles([png(), pdf(), docx(), numbers()]);
  await expect(page.getByTestId("preview")).toHaveCount(1); // the PNG decoded: a photo, whichever input picked it
  await expect(page.getByTestId("file-chip")).toHaveCount(3);

  await input.setInputFiles([pdf(), docx(), numbers()]);
  await expect(page.getByTestId("preview-row").locator("[data-testid=preview], [data-testid=file-chip]")).toHaveCount(6);
  await expect(page.locator(".notice")).toHaveText("Only the first 2 added: 6 items at most.");

  await input.setInputFiles([pdf()]);
  await expect(page.locator(".notice")).toHaveText("6 items at most.");
  await expect(page.getByTestId("preview-row").locator("[data-testid=preview], [data-testid=file-chip]")).toHaveCount(6);

  // Remove one to make room, then a file over 20MB is refused with its own notice.
  await page.getByTestId("file-chip").first().getByRole("button").click();
  await input.setInputFiles({ name: "huge.bin", mimeType: "application/octet-stream", buffer: Buffer.alloc(20 * MB + 1) });
  await expect(page.locator(".notice")).toHaveText("That file is over 20MB.");
  await expect(page.getByTestId("preview-row").locator("[data-testid=preview], [data-testid=file-chip]")).toHaveCount(5);
});

test("CMP-3: photos go as images[] and files as files[{b64, mime, name}] in one request; the bubble shows a chip per file", async ({
  page,
}) => {
  await mockSend(page);
  const bodies = recordMessages(page);
  const token = uniq("files");
  await page.getByTestId("attach-input").setInputFiles([png(), pdf(), docx(), numbers()]);
  await expect(page.getByTestId("file-chip")).toHaveCount(3);
  const user = await send(page, token);
  await expect(page.getByTestId("preview-row")).toHaveCount(0); // cleared in one step with the text

  await expect.poll(() => bodies.filter((b) => b.text === token).length).toBe(1);
  const [body] = bodies.filter((b) => b.text === token);
  expect(body.images, "the PNG went through the downscaler").toHaveLength(1);
  expect((body.images as { mime: string }[])[0].mime).toBe("image/jpeg");
  const files = body.files as { b64: string; mime: string; name: string }[];
  expect(files.map((f) => f.name)).toEqual(["Plan.pdf", "Trip notes.docx", "Budget.numbers"]);
  for (const f of files) expect(Object.keys(f).sort()).toEqual(["b64", "mime", "name"]);
  expect(files[0].mime).toBe("application/pdf");
  expect(files[1].mime).toBe(DOCX);
  expect(typeof files[2].mime, "the guess may be empty, but is a string").toBe("string");
  expect(Buffer.from(files[0].b64, "base64").toString()).toBe(pdf().buffer.toString());
  expect(Buffer.from(files[2].b64, "base64").toString()).toBe("not really numbers");

  // The bubble: the photo, then one chip row per file with its name and size.
  await expect(user.locator("img.bubble-image")).toBeVisible();
  const chips = user.getByTestId("bubble-file");
  await expect(chips).toHaveCount(3);
  await expect(chips.nth(0)).toContainText("Plan.pdf");
  await expect(chips.nth(0)).toContainText("1.2 KB");
  await expect(chips.nth(1)).toContainText("2 KB");
  await expect(chips.nth(2)).toContainText("Budget.numbers");
  const photo = await rectOf(user.locator("img.bubble-image"));
  const first = await rectOf(chips.nth(0));
  expect(first.top, "chips come after the photos").toBeGreaterThanOrEqual(photo.bottom - 1);
});

test("CMP-6: a retry after a refused send carries the same photos and files, from their saved copies", async ({
  page,
}) => {
  await page.route("**/v1/message", (route) =>
    route.fulfill({ status: 400, contentType: "application/json", body: JSON.stringify({ detail: "no" }) }),
  );
  await page.getByTestId("attach-input").setInputFiles([png(), pdf()]);
  await composerInput(page).fill("nope");
  await page.locator("button.send").click();
  // A 400 is not retried: the bubble shows its error (SND-8: the arrow beside
  // it), and Retry resends from what was saved when the message was sent.
  const arrow = page.locator(".row[data-role=user]").filter({ hasText: "nope" }).getByRole("button", { name: "Retry" });
  await expect(arrow).toBeVisible();
  const bodies = recordMessages(page);
  await arrow.click();
  await expect.poll(() => bodies.length).toBe(1);
  expect(bodies[0].images).toHaveLength(1);
  expect((bodies[0].files as { name: string }[]).map((f) => f.name)).toEqual(["Plan.pdf"]);
});

// --- opening a file from the transcript ---------------------------------------

const NOW = () => Math.floor(Date.now() / 1000);
const SCRIPT = "<script>window.__pwned=1</script>";

interface Att {
  id: string;
  mime: string;
  name: string | null;
  size: number | null;
  /** What the (mock) endpoint answers with. */
  serve: { contentType: string; body: string | Buffer };
}

/** A transcript of one user row from "another device" with these attachments,
 * and its reply, and the attachment endpoint, recording the headers it saw. */
async function serveFiles(page: Page, atts: Att[]): Promise<{ auth: string[]; fetched: string[] }> {
  const seen = { auth: [] as string[], fetched: [] as string[] };
  const rows = [
    {
      seq: 1,
      id: "row-1",
      role: "user",
      source: "ios",
      turn_id: "tf",
      client_msg_id: null,
      text: "files from the phone",
      status: "done",
      created_at: NOW() - 60,
      answers: [],
      attachments: atts.map(({ id, mime, name, size }) => ({ id, mime, name, size })),
    },
    {
      seq: 2,
      id: "row-2",
      role: "assistant",
      source: "chat",
      turn_id: "tf-reply",
      client_msg_id: null,
      text: "Read them.",
      status: "done",
      created_at: NOW() - 50,
      answers: ["tf"],
      attachments: [],
    },
  ];
  await page.route("**/v1/transcript*", (route) => {
    const after = new URL(route.request().url()).searchParams.has("after");
    return route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ rows: after ? [] : rows.slice().reverse(), latest_seq: 2, has_more: false }),
    });
  });
  await page.route("**/v1/transcript/attachment/*", (route) => {
    const id = decodeURIComponent(new URL(route.request().url()).pathname.split("/").pop()!);
    seen.auth.push(route.request().headers()["authorization"] ?? "");
    seen.fetched.push(id);
    const att = atts.find((a) => a.id === id);
    return att
      ? route.fulfill({ status: 200, contentType: att.serve.contentType, body: att.serve.body })
      : route.fulfill({ status: 404, body: "no" });
  });
  return seen;
}

/** Below the width where photos and text files open beside the chat. */
async function narrow(page: Page): Promise<void> {
  const { width, height } = page.viewportSize()!;
  if (width >= 900) await page.setViewportSize({ width: 800, height });
}

const chip = (page: Page, name: string) => page.getByTestId("bubble-file").filter({ hasText: name });

/** No page of the context ran the script. */
async function expectNothingRan(page: Page): Promise<void> {
  for (const p of page.context().pages()) {
    if (p.isClosed()) continue;
    expect(await p.evaluate(() => (window as unknown as { __pwned?: number }).__pwned), p.url()).toBeUndefined();
  }
}

test("a file from another device draws as a chip and is not fetched until it is tapped", async ({ newDevice }) => {
  const atts: Att[] = [
    { id: "f-pdf", mime: "application/pdf", name: "Plan.pdf", size: 5 * MB, serve: { contentType: "application/pdf", body: "%PDF-1.4" } },
    { id: "f-old", mime: "application/pdf", name: null, size: null, serve: { contentType: "application/pdf", body: "%PDF-1.4" } },
  ];
  let seen!: Awaited<ReturnType<typeof serveFiles>>;
  const { page } = await newDevice({ setup: async (p) => void (seen = await serveFiles(p, atts)) });
  const user = page.locator(".row[data-role=user]").filter({ hasText: "files from the phone" });
  const chips = user.getByTestId("bubble-file");
  await expect(chips).toHaveCount(2);
  await expect(chips.nth(0)).toContainText("Plan.pdf");
  await expect(chips.nth(0)).toContainText("5 MB");
  await expect(chips.nth(1), "an old row has no name or size").toContainText("File");
  await expect(chips.nth(0)).toBeEnabled();
  expect(seen.fetched, "files are fetched on tap, not to draw the bubble").toEqual([]);
});

test("opening a text file shows it as text from a blob, fetched with the bearer header, and never runs it", async ({
  newDevice,
}) => {
  // The endpoint serves it as text/plain, as the server does, and the row's mime says text/plain.
  const atts: Att[] = [
    { id: "f-html", mime: "text/plain", name: "page.html", size: SCRIPT.length, serve: { contentType: "text/plain", body: SCRIPT } },
  ];
  let seen!: Awaited<ReturnType<typeof serveFiles>>;
  const { page, ctx } = await newDevice({ setup: async (p) => void (seen = await serveFiles(p, atts)) });
  await narrow(page);
  const opened = ctx.waitForEvent("page");
  await chip(page, "page.html").click();
  const tab = await opened;
  await tab.waitForURL(/^blob:/);
  expect(seen.auth[0], "the token goes in the header, never in a URL").toMatch(/^Bearer .+/);
  expect(await tab.evaluate(() => document.contentType)).toBe("text/plain");
  expect(await tab.evaluate(() => document.body.innerText)).toContain(SCRIPT);
  await expectNothingRan(page);
  // And it is not the app's page that opened it for itself.
  expect(tab.url()).not.toContain("Bearer");
});

test("a row mis-recorded as text/html is downloaded, not opened, and nothing runs", async ({ newDevice }) => {
  const atts: Att[] = [
    // Even if the endpoint says text/plain, the row's mime decides, and html is never opened.
    { id: "f-evil", mime: "text/html", name: "evil.html", size: SCRIPT.length, serve: { contentType: "text/plain", body: SCRIPT } },
    // And a hostile Content-Type does not change a safe row: this opens as the row says.
    { id: "f-svg", mime: "image/svg+xml", name: "pic.svg", size: 10, serve: { contentType: "image/svg+xml", body: `<svg xmlns="http://www.w3.org/2000/svg"><script>window.__pwned=1</script></svg>` } },
  ];
  const { page, ctx } = await newDevice({ setup: (p) => serveFiles(p, atts).then(() => {}) });
  const pagesBefore = ctx.pages().length;

  const dl = page.waitForEvent("download");
  await chip(page, "evil.html").click();
  const saved = await dl;
  expect(saved.suggestedFilename()).toBe("evil.html");
  expect(ctx.pages().length, "no tab was opened for it").toBe(pagesBefore);

  const dl2 = page.waitForEvent("download");
  await chip(page, "pic.svg").click();
  expect((await dl2).suggestedFilename()).toBe("pic.svg");
  expect(ctx.pages().length).toBe(pagesBefore);
  await expectNothingRan(page);
});

test("a docx and a PDF download under their own names; a text file opens in a tab", async ({ newDevice }) => {
  const atts: Att[] = [
    { id: "f-docx", mime: DOCX, name: "Trip notes.docx", size: 20, serve: { contentType: DOCX, body: "PK" } },
    { id: "f-pdf", mime: "application/pdf", name: "Plan.pdf", size: 20, serve: { contentType: "application/pdf", body: "%PDF-1.4" } },
    { id: "f-txt", mime: "text/plain", name: "notes.txt", size: 20, serve: { contentType: "text/html", body: "plain words" } },
  ];
  const { page, ctx } = await newDevice({ setup: (p) => serveFiles(p, atts).then(() => {}) });
  await narrow(page);
  const dl = page.waitForEvent("download");
  await chip(page, "Trip notes.docx").click();
  expect((await dl).suggestedFilename()).toBe("Trip notes.docx");
  const pdfDl = page.waitForEvent("download");
  await chip(page, "Plan.pdf").click();
  expect((await pdfDl).suggestedFilename()).toBe("Plan.pdf");

  const opened = ctx.waitForEvent("page");
  await chip(page, "notes.txt").click();
  const tab = await opened;
  // Whatever the endpoint's Content-Type said (text/html here), it is a blob,
  // not a page: the tab's address is the blob and the app's own page is not it.
  await tab.waitForURL(/^blob:/);
  await expectNothingRan(page);
});

// --- a photo in an old message, full screen (Mike, 2026-11-14) ------------------

const photo = (id: string, rgb: [number, number, number]): Att => ({
  id,
  mime: "image/jpeg",
  name: null,
  size: null,
  serve: { contentType: "image/png", body: pngBuffer(64, 48, rgb) },
});
const viewer = (page: Page) => page.getByTestId("photo-viewer");

test("tapping a photo in an old message opens it full screen, steps through the message's photos, and Escape closes it", async ({
  newDevice,
}) => {
  const atts = [photo("p-1", [200, 60, 40]), photo("p-2", [40, 200, 60]), photo("p-3", [40, 60, 200])];
  const { page } = await newDevice({ setup: async (p) => void (await serveFiles(p, atts)) });
  await narrow(page);
  const user = page.locator(".row[data-role=user]").filter({ hasText: "files from the phone" });
  const tiles = user.locator("img.bubble-tile");
  await expect(tiles).toHaveCount(3);

  await tiles.nth(1).click();
  await expect(viewer(page)).toBeVisible();
  const shown = viewer(page).locator("img");
  await expect(shown).toHaveAttribute("src", (await tiles.nth(1).getAttribute("src"))!);
  await expect(viewer(page)).toContainText("2 of 3");
  const box = await rectOf(shown);
  const vp = page.viewportSize()!;
  expect(box.width, "bigger than its tile").toBeGreaterThan((await rectOf(tiles.nth(1))).width);
  expect(box.right).toBeLessThanOrEqual(vp.width + 1);
  expect(box.bottom).toBeLessThanOrEqual(vp.height + 1);

  await page.getByRole("button", { name: "Next photo" }).click();
  await expect(shown).toHaveAttribute("src", (await tiles.nth(2).getAttribute("src"))!);
  await expect(viewer(page)).toContainText("3 of 3");
  await expect(page.getByRole("button", { name: "Next photo" })).toBeDisabled();
  await page.keyboard.press("ArrowLeft");
  await expect(viewer(page)).toContainText("2 of 3");

  await page.keyboard.press("Escape");
  await expect(viewer(page)).toHaveCount(0);
});

test("a single photo opens with no counter or arrows, and a tap on it closes the viewer", async ({ newDevice }) => {
  const { page } = await newDevice({ setup: async (p) => void (await serveFiles(p, [photo("p-one", [9, 9, 9])])) });
  await narrow(page);
  const user = page.locator(".row[data-role=user]").filter({ hasText: "files from the phone" });
  await user.locator("img.bubble-image").click();
  await expect(viewer(page)).toBeVisible();
  await expect(viewer(page)).not.toContainText("of 1");
  await expect(page.getByRole("button", { name: "Next photo" })).toHaveCount(0);
  await viewer(page).locator("img").click();
  await expect(viewer(page)).toHaveCount(0);
});

test("Back closes the photo viewer and leaves the app where it was", async ({ newDevice }) => {
  const { page } = await newDevice({ setup: async (p) => void (await serveFiles(p, [photo("p-back", [9, 9, 9])])) });
  await narrow(page);
  const url = page.url();
  const user = page.locator(".row[data-role=user]").filter({ hasText: "files from the phone" });
  await user.locator("img.bubble-image").click();
  await expect(viewer(page)).toBeVisible();
  await page.goBack();
  await expect(viewer(page)).toHaveCount(0);
  expect(page.url()).toBe(url);
  await expect(user).toBeVisible();
  // Closing by Escape takes its history entry with it: a second open and
  // close leaves Back with nothing of the viewer's to undo.
  await user.locator("img.bubble-image").click();
  await page.keyboard.press("Escape");
  await expect(viewer(page)).toHaveCount(0);
  expect(await page.evaluate(() => history.state?.photoViewer ?? null)).toBeNull();
});

test("the ✕ closes the viewer with one step of history, so the app stays put", async ({ newDevice }) => {
  const { page } = await newDevice({ setup: async (p) => void (await serveFiles(p, [photo("p-x", [9, 9, 9])])) });
  await narrow(page);
  const url = page.url();
  const depth = await page.evaluate(() => history.length);
  const user = page.locator(".row[data-role=user]").filter({ hasText: "files from the phone" });
  await user.locator("img.bubble-image").click();
  await expect(page.getByRole("button", { name: "Close" })).toBeFocused();
  await page.getByRole("button", { name: "Close" }).click();
  await expect(viewer(page)).toHaveCount(0);
  await page.waitForTimeout(300); // a second, bubbled history.back() would land by now
  expect(page.url()).toBe(url);
  await expect(user).toBeVisible();
  expect(await page.evaluate(() => history.state?.photoViewer ?? null)).toBeNull();
  expect(await page.evaluate(() => history.length)).toBe(depth + 1); // the popped entry is still forward
});

test("a photo landing while the viewer is open doesn't change the one on screen", async ({ newDevice }) => {
  let release!: () => void;
  const held = new Promise<void>((r) => (release = r));
  const atts = [photo("p-a", [200, 60, 40]), photo("p-late", [40, 200, 60]), photo("p-c", [40, 60, 200])];
  const { page } = await newDevice({
    setup: async (p) => {
      await serveFiles(p, atts);
      await p.route("**/v1/transcript/attachment/p-late", async (route) => {
        await held;
        await route.fulfill({ status: 200, contentType: "image/png", body: pngBuffer(64, 48, [40, 200, 60]) });
      });
    },
  });
  await narrow(page);
  const user = page.locator(".row[data-role=user]").filter({ hasText: "files from the phone" });
  const tiles = user.locator("img.bubble-tile");
  await expect(tiles).toHaveCount(2);
  const third = (await tiles.nth(1).getAttribute("src"))!;
  await tiles.nth(1).click();
  await expect(viewer(page)).toContainText("2 of 2");
  release();
  await expect(tiles).toHaveCount(3);
  await expect(viewer(page)).toContainText("3 of 3");
  await expect(viewer(page).locator("img")).toHaveAttribute("src", third);
});

test("a photo that never arrived stays a grey square that opens nothing", async ({ newDevice }) => {
  const { page } = await newDevice({
    setup: async (p) => {
      await serveFiles(p, [photo("p-ok", [9, 9, 9]), photo("p-404", [9, 9, 9])]);
      // Registered last, so it wins over serveFiles' route for this one id.
      await p.route("**/v1/transcript/attachment/p-404", (route) => route.fulfill({ status: 404, body: "gone" }));
    },
  });
  await narrow(page);
  const user = page.locator(".row[data-role=user]").filter({ hasText: "files from the phone" });
  await expect(user.locator("img.bubble-tile")).toHaveCount(1);
  const grey = user.locator(".bubble-tile.placeholder-image");
  await expect(grey).toHaveCount(1);
  await grey.click({ force: true });
  await expect(viewer(page)).toHaveCount(0);
  // The one that did arrive is the only one the viewer steps through.
  await user.locator("img.bubble-tile").click();
  await expect(viewer(page)).toBeVisible();
  await expect(viewer(page)).not.toContainText("of 2");
});

// --- Android's share target ----------------------------------------------------

/** Writes a share entry the way the service worker does (lib/shareTarget.ts). */
function seedShare(
  page: Page,
  entry: { id: string; title: string; text: string; url: string; files: { name: string; type: string; body: string }[] },
): Promise<void> {
  return page.evaluate(async (e) => {
    const db = await new Promise<IDBDatabase>((resolve, reject) => {
      const req = indexedDB.open("marlow-share", 1);
      req.onupgradeneeded = () => req.result.createObjectStore("shares", { keyPath: "id" });
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error);
    });
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction("shares", "readwrite");
      tx.objectStore("shares").put({
        id: e.id,
        createdAt: Date.now(),
        title: e.title,
        text: e.text,
        url: e.url,
        files: e.files.map((f) => new File([f.body], f.name, { type: f.type })),
      });
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
    });
    db.close();
  }, entry);
}

const shareLeft = (page: Page): Promise<number> =>
  page.evaluate(
    () =>
      new Promise<number>((resolve, reject) => {
        const req = indexedDB.open("marlow-share", 1);
        req.onsuccess = () => {
          const db = req.result;
          const count = db.transaction("shares").objectStore("shares").count();
          count.onsuccess = () => {
            db.close();
            resolve(count.result);
          };
        };
        req.onerror = () => reject(req.error);
      }),
  );

test("Phase 4: /?share=<id> stages the shared files and fills the caption, never sends, and cleans the URL", async ({
  page,
}) => {
  const bodies = recordMessages(page);
  await seedShare(page, {
    id: "share-1",
    title: "A page",
    text: "Worth a look",
    url: "https://example.com/a",
    files: [
      { name: "Plan.pdf", type: "application/pdf", body: "%PDF-1.4" },
      { name: "Budget.numbers", type: "", body: "x" },
    ],
  });
  await page.goto("/?share=share-1");
  await expect(page.getByTestId("file-chip")).toHaveCount(2);
  await expect(page.getByTestId("file-chip").nth(0)).toContainText("Plan.pdf");
  await expect(composerInput(page)).toHaveValue("A page\nWorth a look\nhttps://example.com/a");
  await expect.poll(() => new URL(page.url()).searchParams.has("share")).toBe(false);
  expect(new URL(page.url()).pathname).toBe("/");
  expect(await shareLeft(page), "the entry is deleted once taken").toBe(0);
  expect(bodies, "never auto-sent").toEqual([]);

  // A reload does not stage it again.
  await page.reload();
  await expect(composerInput(page)).toBeVisible();
  await expect(page.getByTestId("file-chip")).toHaveCount(0);
});

test("Phase 4: a share goes through the same limits and notices as a pick", async ({ page }) => {
  await seedShare(page, {
    id: "share-many",
    title: "",
    text: "",
    url: "",
    files: Array.from({ length: 7 }, (_, i) => ({ name: `f${i}.txt`, type: "text/plain", body: "x" })),
  });
  await page.goto("/?share=share-many");
  await expect(page.getByTestId("file-chip")).toHaveCount(6);
  await expect(page.locator(".notice")).toHaveText("Only the first 6 added: 6 items at most.");
});

test("Phase 4: an unknown share id says so and still cleans the URL", async ({ page }) => {
  await page.goto("/?share=gone");
  await expect(page.locator(".notice")).toHaveText("Couldn't find what you shared.");
  await expect.poll(() => new URL(page.url()).searchParams.has("share")).toBe(false);
});

test("Phase 4: the service worker answers the share-target POST with a 303 to the app with the files staged", async ({
  page,
}) => {
  // The real handler, in Chromium: wait for the worker, then submit a form the
  // way the share sheet's POST arrives (multipart, a files field and text).
  await page.evaluate(async () => {
    await navigator.serviceWorker.ready;
  });
  await page.evaluate(() => {
    const form = document.createElement("form");
    form.method = "POST";
    form.action = "/share-target";
    form.enctype = "multipart/form-data";
    form.hidden = true;
    for (const [name, value] of [
      ["title", "Shared title"],
      ["text", "Shared text"],
      ["url", ""],
    ]) {
      const i = document.createElement("input");
      i.name = name;
      i.value = value;
      form.appendChild(i);
    }
    const files = document.createElement("input");
    files.type = "file";
    files.name = "files";
    files.multiple = true;
    const dt = new DataTransfer();
    dt.items.add(new File(["%PDF-1.4"], "Shared.pdf", { type: "application/pdf" }));
    dt.items.add(new File(["x"], "Thing.numbers", { type: "" }));
    files.files = dt.files;
    form.appendChild(files);
    document.body.appendChild(form);
    form.submit();
  });
  await expect(page.getByTestId("file-chip")).toHaveCount(2);
  await expect(composerInput(page)).toHaveValue("Shared title\nShared text");
  expect(new URL(page.url()).searchParams.has("share")).toBe(false);
});

/** Dispatches a drag from another app over `selector`: Playwright's mouse can't carry files. */
async function dragOver(page: Page, selector: string, what: { files?: { name: string; type: string; text: string }[]; text?: string; type?: string }, drop = true) {
  return page.evaluate(
    ([sel, w, doDrop]) => {
      const data = new DataTransfer();
      for (const f of w.files ?? []) data.items.add(new File([f.text], f.name, { type: f.type }));
      if (w.text) data.setData(w.type ?? "text/plain", w.text);
      const el = document.querySelector(sel)!;
      const fire = (type: string) => {
        const e = new DragEvent(type, { bubbles: true, cancelable: true, dataTransfer: data });
        el.dispatchEvent(e);
        return e.defaultPrevented;
      };
      fire("dragenter");
      const over = fire("dragover");
      return { over, dropped: doDrop ? fire("drop") : null };
    },
    [selector, what, drop] as const,
  );
}

const PDF = { name: "Lease.pdf", type: "application/pdf", text: "%PDF-1.7\n" };

test("a file dragged over the chat shows where it will go, and dropping it stages it", async ({ page }) => {
  const cue = page.getByTestId("drop-cue");
  await dragOver(page, ".transcript", { files: [PDF] }, false);
  await expect(cue).toBeVisible();
  const outline = (await cue.boundingBox())!;
  const chat = (await page.locator(".chat").boundingBox())!;
  expect(outline.height).toBeGreaterThan(chat.height - 20);
  await dragOver(page, ".transcript", { files: [PDF, { name: "Budget.numbers", type: "", text: "x" }] });
  await expect(cue).toHaveCount(0);
  await expect(page.getByTestId("file-chip")).toHaveCount(2);
});

test("a link dropped on the chat goes in the message, under what is typed", async ({ page }) => {
  const field = page.getByRole("textbox", { name: "Message" });
  await field.fill("What's this?");
  await dragOver(page, ".transcript", { text: "https://example.com/a" });
  await expect(field).toHaveValue("What's this?\nhttps://example.com/a");
});

// The browser's own answer to a file dropped on a page is to open it in the
// tab, which would lose the chat.
test("a file dropped on Settings is not staged and doesn't replace the page", async ({ page }) => {
  await page.getByRole("button", { name: "Settings" }).click();
  const r = await dragOver(page, ".sheet", { files: [PDF] });
  expect(r).toEqual({ over: true, dropped: true });
  await expect(page.getByTestId("drop-cue")).toHaveCount(0);
  await expect(page.getByTestId("file-chip")).toHaveCount(0);
});

test("a file is still taken after a drag whose source left the page", async ({ page }) => {
  await page.evaluate(() => {
    const words = document.createElement("span");
    document.querySelector(".transcript")!.append(words);
    words.dispatchEvent(new DragEvent("dragstart", { bubbles: true }));
    words.remove(); // a streaming reply finishing: its dragend never reaches the window
  });
  await dragOver(page, ".transcript", { files: [PDF] });
  await expect(page.getByTestId("file-chip")).toHaveCount(1);
});

test("a link dropped where no text can go doesn't replace the page", async ({ page }) => {
  const taken = { over: true, dropped: true };
  const link = { text: "https://example.com/a", type: "text/uri-list" };
  expect(await dragOver(page, ".transcript", link)).toEqual(taken);
  const field = page.getByRole("textbox", { name: "Message" });
  await expect(field, "a link with no plain text beside it").toHaveValue("https://example.com/a");
  // As while dictating.
  await field.evaluate((el: HTMLTextAreaElement) => (el.readOnly = true));
  expect(await dragOver(page, "textarea", link)).toEqual(taken);
});

/** The reading pane (docs/tasks/ipad.md, part 4). */
const reading = (page: Page) => page.getByRole("complementary", { name: "Reading" });

test("in a wide window a photo opens beside the chat, and full screen from there", async ({ page: _, newDevice }) => {
  test.skip(_.viewportSize()!.width < 900, "a phone gets the full-screen viewer");
  const atts = [photo("r-1", [200, 60, 40]), photo("r-2", [40, 200, 60])];
  const { page } = await newDevice({ setup: async (p) => void (await serveFiles(p, atts)) });
  const user = page.locator(".row[data-role=user]").filter({ hasText: "files from the phone" });
  await user.locator("img.bubble-tile").first().click();

  await expect(viewer(page)).toHaveCount(0);
  await expect(reading(page).getByRole("img", { name: "Photo 1 of 2" })).toBeVisible();
  const pane = await rectOf(reading(page));
  const chat = await rectOf(page.locator(".chat"));
  expect(pane.left).toBeGreaterThanOrEqual(chat.right);
  expect(chat.width).toBeGreaterThanOrEqual(520);
  expect(pane.width, "wider than a list").toBeGreaterThan(380);

  await reading(page).getByRole("button", { name: "Next photo" }).click();
  await expect(reading(page).getByRole("img", { name: "Photo 2 of 2" })).toBeVisible();
  await reading(page).getByRole("button", { name: "Full screen" }).click();
  await expect(viewer(page).getByRole("img", { name: "Photo 2 of 2" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(viewer(page)).toHaveCount(0);
  await expect(reading(page), "Escape closed the viewer only").toBeVisible();
  await user.locator("img.bubble-tile").first().click();
  await expect(reading(page).getByRole("img", { name: "Photo 1 of 2" }), "the same photo tapped again").toBeVisible();

  // One at a time with the panels.
  await page.getByRole("button", { name: "Settings" }).click();
  await expect(reading(page)).toHaveCount(0);
});

test("a reply opens beside the chat from its menu, and only where there is room", async ({ page }) => {
  const token = uniq("read");
  await send(page, token, token);
  const reply = page.locator(".bubble-assistant").last();
  await expect(reply).toBeVisible({ timeout: 20_000 });
  const words = (await reply.innerText()).trim();
  await reply.click({ button: "right" });
  const item = page.getByRole("menuitem", { name: "Open beside chat" });
  if (page.viewportSize()!.width < 900) {
    await expect(page.getByRole("menuitem", { name: "Copy" })).toBeVisible();
    await expect(item).toHaveCount(0);
    return;
  }
  await item.click();
  await expect(reading(page)).toContainText(words);
  await reading(page).getByRole("button", { name: "Close" }).click();
  await expect(reading(page)).toHaveCount(0);
});

test("a text file opens beside the chat as text, even one that is a web page", async ({ page: _, newDevice }) => {
  test.skip(_.viewportSize()!.width < 900, "a phone opens it in a tab");
  const { page } = await newDevice({
    setup: async (p) =>
      void (await serveFiles(p, [
        { id: "r-html", mime: "text/plain", name: "page.html", size: SCRIPT.length, serve: { contentType: "text/html", body: SCRIPT } },
      ])),
  });
  await chip(page, "page.html").click();
  await expect(reading(page).locator("pre")).toHaveText(SCRIPT);
  await expect(reading(page).locator("script")).toHaveCount(0);
});
