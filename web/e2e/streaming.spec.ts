// Section 3 (streaming text and the activity line) and the two-device flow.
import {
  expect,
  nudgeSync,
  readSamples,
  replyOf,
  send,
  startSampler,
  stopSampler,
  test,
  uniq,
  waitDone,
} from "./fixtures";

test("STR-8 / STR-11: no bubble until there is text; a status shows on every frame of the turn", async ({
  page,
}) => {
  const token = uniq("tool");
  await startSampler(page, token);
  // #long, not #tool alone: `#tool`'s own reply streams for about 0.25s, shorter
  // than the 500ms burst poll, so most turns go from no text straight to `done`
  // and the client never holds any text mid-turn. Measured 2026-11-06: 4 of 16
  // turns had a poll land in that window, and those 4 were exactly the ones with
  // text on screen, which is why `typing` below failed about 3 runs in 4.
  const user = await send(page, `#tool #long ${token}`, token);
  const reply = replyOf(user);
  await waitDone(reply, 30_000);
  await stopSampler(page);
  const samples = await readSamples(page);
  const running = samples.filter((s) => s.status === "sending" || s.status === "running");
  expect(running.length).toBeGreaterThan(20);

  // STR-8: while there is no text, the row is just a status line (a label), never a bubble.
  const noText = running.filter((s) => s.bubbles === 0);
  expect(noText.length, "frames before the first text").toBeGreaterThan(10);
  expect(noText.every((s) => !!s.label), "a status line on every frame without a bubble").toBe(true);

  // STR-11: the tool labels were visible before any text, in order.
  const labels = noText.map((s) => s.label);
  const read = labels.indexOf("Reading a file…");
  const search = labels.indexOf("Searching…");
  expect(read, "Reading a file… shown before text").toBeGreaterThanOrEqual(0);
  expect(search, "Searching… shown before text").toBeGreaterThan(read);

  // STR-11: the status stays once text is on screen.
  const typing = running.filter((s) => s.bubbles > 0);
  expect(typing.length).toBeGreaterThan(0);
  expect(typing.every((s) => !!s.label), "a status on every frame while it types").toBe(true);

  // Settled: a bubble with the reply, no indicator.
  await expect(reply.locator(".bubble")).toHaveCount(1);
  await expect(reply.locator(".working")).toHaveCount(0);
});

test("STA-1: with a second message sent mid-turn there is one status, always below it", async ({ page }) => {
  const token = uniq("first");
  const second = uniq("second");
  await send(page, `#tool #long ${token}`, token);
  const user2 = await send(page, `one more thing ${second}`, second);
  // Every frame until the first turn is over: how many statuses, and where.
  const seen = await page.evaluate(async (tok) => {
    const rows = [...document.querySelectorAll<HTMLElement>("[data-testid=transcript] > .row-user")];
    const u2 = rows.find((r) => r.textContent?.includes(tok))!;
    const reply1 = u2.previousElementSibling as HTMLElement;
    const out: Array<{ count: number; below: boolean; label: string | null }> = [];
    while (reply1.dataset.status === "sending" || reply1.dataset.status === "running") {
      const all = [...document.querySelectorAll<HTMLElement>("[data-testid=transcript] .working")];
      out.push({
        count: all.length,
        below: all.every((el) => el.getBoundingClientRect().top >= u2.getBoundingClientRect().bottom - 1),
        label: all.at(-1)?.textContent ?? null,
      });
      await new Promise(requestAnimationFrame);
    }
    return out;
  }, second);
  expect(seen.length).toBeGreaterThan(20);
  expect(seen.filter((s) => s.count !== 1 || !s.below)).toEqual([]);
  expect(seen.some((s) => s.label === "Searching…"), "the older turn's tool is what it says").toBe(true);
  await waitDone(replyOf(user2), 40_000);
  await expect(page.locator(".working")).toHaveCount(0);
});

test("STR-8: a failed turn's reason sits beneath the user bubble, not in a bubble", async ({ page }) => {
  const token = uniq("fail");
  const user = await send(page, `#fail ${token}`, token);
  const reply = replyOf(user);
  await expect(reply).toHaveAttribute("data-status", "error", { timeout: 30_000 });
  const caption = user.locator(".failed-caption");
  await expect(caption).toBeVisible();
  expect((await caption.locator(".error-text").textContent())?.trim().length).toBeGreaterThan(5);
  expect(await caption.evaluate((el) => el.closest(".bubble") === null), "the reason is not inside a bubble").toBe(true);
  await expect(reply.locator(".bubble")).toHaveCount(0);
  await expect(user.locator(".bubble")).toHaveCount(1); // a user message always has its bubble
});

test("two devices: a reply started on device B appears on device A and streams there", async ({
  page: a,
  newDevice,
  isMobile,
}) => {
  test.skip(isMobile, "desktop only (runtime budget): not viewport-dependent");
  const b = (await newDevice()).page;
  const token = uniq("stream");
  const bUser = await send(b, `#long ${token}`, token);

  const aUser = a.locator(".row[data-role=user]").filter({ hasText: token });
  await expect
    .poll(async () => {
      await nudgeSync(a);
      return aUser.count();
    }, { timeout: 20_000 })
    .toBe(1);
  const aReply = replyOf(aUser);
  const len = () => aReply.locator(".bubble").evaluate((el) => el.textContent?.length ?? 0).catch(() => 0);

  // A shows the placeholder running, with text that is still growing.
  await expect(aReply).toHaveAttribute("data-status", "running");
  await expect.poll(len, { timeout: 15_000 }).toBeGreaterThan(20);
  const first = await len();
  await expect.poll(len, { timeout: 15_000 }).toBeGreaterThan(first + 100);
  await expect(aReply, "still streaming while it grew").toHaveAttribute("data-status", "running");

  await waitDone(replyOf(bUser), 40_000);
  await expect(aReply).toHaveAttribute("data-status", "done", { timeout: 25_000 });
  expect(await len()).toBeGreaterThan(2_000);
});
