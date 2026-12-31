// The chat's chrome matches the iOS app (PresenceHeader, Settings, the Marlow
// sheet). Geometry, not screenshots; runs on desktop and Pixel 7.
import { closeOf, ensureOverflow, panelOf, setScrollTop, composerInput, expect, frames, pairingInvite, rectOf, send, test, waitDone, replyOf, uniq } from "./fixtures";

test("the header: avatar centred, lightbulb left, gear right on one row, both 44x44", async ({ page }) => {
  const header = page.locator("header.presence");
  const avatar = page.getByRole("button", { name: "Recent activity" });
  const bulb = page.getByRole("button", { name: "Ideas" });
  const gear = page.getByRole("button", { name: "Settings" });
  await expect(bulb).toBeVisible();
  const [h, a, c, g] = await Promise.all([rectOf(header), rectOf(avatar), rectOf(bulb), rectOf(gear)]);

  expect(Math.abs((a.left + a.right) / 2 - (h.left + h.right) / 2), "avatar centred in the header").toBeLessThanOrEqual(2);
  expect(a.width).toBeCloseTo(52, 0);
  expect(c.right, "lightbulb is left of the avatar").toBeLessThanOrEqual(a.left);
  expect(g.left, "gear is right of the avatar").toBeGreaterThanOrEqual(a.right);
  expect(Math.abs((c.top + c.bottom) / 2 - (g.top + g.bottom) / 2), "lightbulb and gear share a row").toBeLessThanOrEqual(2);
  expect(g.width).toBeCloseTo(44, 0);
  expect(g.height).toBeCloseTo(44, 0);
  expect(c.width).toBeCloseTo(44, 0);
  expect(c.height).toBeCloseTo(44, 0);
  expect(Math.abs((c.left - h.left) - (h.right - g.right)), "bulb and gear sit the same distance from their edges").toBeLessThanOrEqual(2);

  // Not floating: the transcript starts under the header, and nothing scrolls it away.
  const t = await rectOf(page.getByTestId("transcript"));
  expect(t.top).toBeGreaterThanOrEqual(h.bottom - 1);
  // Compact: well under a third of a phone screen.
  expect(h.height).toBeLessThan(130);

  await expect(page.getByTestId("presence")).toHaveText("Marlow");
  await expect(page.getByRole("button", { name: "Menu" })).toHaveCount(0);
  await expect(page.locator("select")).toHaveCount(0);
  // The model chip was removed (2026-10-12); model and effort are in Settings.
  await expect(page.getByTestId("model-chip")).toHaveCount(0);
});

test("the avatar opens the Marlow sheet with five panels; Done closes it", async ({ page }) => {
  await page.getByRole("button", { name: "Recent activity" }).click();
  const sheet = panelOf(page, "Marlow");
  await expect(sheet).toBeVisible();
  for (const name of ["Activity", "Schedule", "Memory", "You", "Soul"]) {
    await expect(sheet.getByRole("button", { name, exact: true })).toBeVisible();
  }
  await expect(sheet.getByRole("button", { name: "Activity", exact: true })).toHaveAttribute("aria-pressed", "true");
  await sheet.getByRole("button", { name: "Memory", exact: true }).click();
  await expect(sheet.getByRole("button", { name: "Memory", exact: true })).toHaveAttribute("aria-pressed", "true");
  await closeOf(sheet).click();
  await expect(sheet).toHaveCount(0);
});

test("the gear opens Settings; the effort control is bound and persists", async ({ page }) => {
  await page.getByRole("button", { name: "Settings" }).click();
  const settings = panelOf(page, "Settings");
  await expect(settings).toBeVisible();
  await settings.getByRole("button", { name: "Server connection" }).click();
  await expect(settings.getByRole("region", { name: "Server connection" })).toContainText(new URL(page.url()).host);
  await settings.getByRole("button", { name: "Back" }).click();
  await settings.getByRole("button", { name: "About" }).click();
  await expect(settings.getByRole("region", { name: "Build" })).toContainText("App");
  await settings.getByRole("button", { name: "Back" }).click();
  await settings.getByRole("radio", { name: "Thorough" }).click();
  await expect(settings.getByRole("radio", { name: "Thorough" })).toHaveAttribute("aria-checked", "true");
  await closeOf(settings).click();

  // Still Thorough on reopening; then put it back so later tests run at the default.
  await page.getByRole("button", { name: "Settings" }).click();
  await expect(page.getByRole("radio", { name: "Thorough" })).toHaveAttribute("aria-checked", "true");
  await page.getByRole("radio", { name: "Quick" }).click();
  await expect(page.getByRole("radio", { name: "Quick" })).toHaveAttribute("aria-checked", "true");
  await closeOf(panelOf(page, "Settings")).click();
});

test("the ring is present only while a turn is in flight", async ({ page }) => {
  const ring = page.getByTestId("avatar-ring");
  await expect(ring).toHaveCount(0);
  const token = uniq("ring");
  const user = await send(page, `#tool ${token}`, token);
  await expect(ring).toHaveCount(1);
  // The ring clears the avatar: it extends past the 52px face on every side.
  const [r, a] = await Promise.all([rectOf(ring), rectOf(page.getByRole("button", { name: "Recent activity" }))]);
  expect(r.width).toBeGreaterThan(a.width);
  await waitDone(replyOf(user));
  await expect(ring).toHaveCount(0);
  await frames(page);
  await expect(composerInput(page)).toBeVisible();
});

// FaceImage zooms its portrait with a transform and relies on its parent to
// clip it round. The What's new sheet once had no such parent, so the face drew
// over "Marlow was updated" (Android emulator, 2026-10-24).
test("the What's new sheet: the face is clipped to a 44px circle beside the title", async ({ newDevice }) => {
  const { page } = await newDevice({ pair: false });
  const invite = await pairingInvite();
  await page.goto(`/#pair=${invite}`);
  await page.getByRole("button", { name: "Pair", exact: true }).click();
  const card = page.getByRole("dialog", { name: "Marlow was updated" });
  await expect(card).toBeVisible();

  const clip = await card.locator(".whats-new-header img").evaluate((img) => {
    const p = img.parentElement!;
    const r = p.getBoundingClientRect();
    return { width: r.width, height: r.height, right: r.right, overflow: getComputedStyle(p).overflow, radius: getComputedStyle(p).borderRadius };
  });
  expect(clip.width).toBeCloseTo(44, 0);
  expect(clip.height).toBeCloseTo(44, 0);
  expect(clip.overflow).toBe("hidden");
  expect(clip.radius).toBe("50%");
  const title = await rectOf(card.getByRole("heading", { name: "Marlow was updated" }));
  expect(title.left, "the title starts after the face").toBeGreaterThanOrEqual(clip.right);
});

// Chrome reads overscroll-behavior for the page from html, not body. On body
// alone, a pull at the top of a sheet in an Android tab was pull-to-refresh: the
// page reloaded and the sheet was gone (seen on an emulator, 2026-11-06). The
// gesture needs a real touch screen, so this pins the style that stops it.
test("a pull can't refresh the page: html turns overscroll off", async ({ page }) => {
  const y = await page.evaluate(() => getComputedStyle(document.documentElement).overscrollBehaviorY);
  expect(y).toBe("none");
});

test("a panel opens beside the chat in a wide window, and the approval card covers both", async ({ page }) => {
  test.skip(page.viewportSize()!.width < 900, "a phone gets a sheet");
  const chat = page.locator(".chat");
  await page.getByRole("button", { name: /^To-dos/ }).click();
  const todos = await rectOf(panelOf(page, "To-dos"));
  let c = await rectOf(chat);
  expect(todos.left).toBe(0);
  expect(todos.right, "beside, not over").toBeLessThanOrEqual(c.left);
  expect(c.width).toBeGreaterThanOrEqual(520);

  await page.getByRole("button", { name: "Settings" }).click();
  const settings = await rectOf(panelOf(page, "Settings"));
  c = await rectOf(chat);
  expect(settings.right).toBe(page.viewportSize()!.width);
  expect(settings.left).toBeGreaterThanOrEqual(c.right);

  // A question Settings has already put up must not cover the card either.
  await panelOf(page, "Settings").getByRole("button", { name: "Server connection" }).click();
  const token = uniq("approve");
  await send(page, `#approve ${token}`, token);
  const card = page.getByTestId("permission");
  await expect(card).toBeVisible({ timeout: 40_000 });
  // Dispatched, since the card's backdrop takes real clicks by now.
  await panelOf(page, "Settings").getByRole("button", { name: "Unpair" }).dispatchEvent("click");
  const onTop = await page.evaluate(
    ([x, y]) => !!document.elementFromPoint(x, y)?.closest(".modal-backdrop")?.querySelector("[data-testid=permission]"),
    [settings.left + 40, settings.top + 120],
  );
  expect(onTop, "the card's backdrop is over the panel").toBe(true);
  await card.getByRole("button", { name: "Deny" }).click();
  await expect(card).toHaveCount(0);
  await expect(panelOf(page, "Settings")).toBeVisible();
});

test("a docked panel stays docked when a keyboard shortens the window, and the end of the chat stays in view", async ({ page }) => {
  test.skip(page.viewportSize()!.width < 900, "a phone gets a sheet");
  await page.setViewportSize({ width: 940, height: 720 });
  await ensureOverflow(page);
  await setScrollTop(page, "bottom");
  await page.getByRole("button", { name: /^To-dos/ }).click();
  await expect(panelOf(page, "To-dos")).toHaveAttribute("data-dock", "left");
  const fromEnd = () => page.getByTestId("transcript").evaluate((s) => s.scrollHeight - s.scrollTop - s.clientHeight);
  await expect.poll(fromEnd).toBeLessThanOrEqual(1);
  // A keyboard shortens the window and not the screen; setViewportSize would
  // shorten both.
  const cdp = await page.context().newCDPSession(page);
  await cdp.send("Emulation.setDeviceMetricsOverride", {
    width: 940, height: 400, screenWidth: 940, screenHeight: 720, deviceScaleFactor: 1, mobile: false,
  });
  await expect.poll(() => page.evaluate(() => [window.innerHeight, screen.height])).toEqual([400, 720]);
  await frames(page);
  await expect(panelOf(page, "To-dos")).toHaveAttribute("data-dock", "left");
});

test("Settings: every choice has room inside its segment, Approximate too", async ({ page }) => {
  await page.getByRole("button", { name: "Settings" }).click();
  const room = await panelOf(page, "Settings").locator(".segment").evaluateAll((all) =>
    all.map((b) => {
      const text = document.createRange();
      text.selectNodeContents(b);
      return [b.textContent, (b.getBoundingClientRect().width - text.getBoundingClientRect().width) / 2] as const;
    }),
  );
  expect(room.map(([label]) => label)).toContain("Approximate");
  for (const [label, side] of room) expect(side, `${label}: space each side`).toBeGreaterThanOrEqual(10);
});
