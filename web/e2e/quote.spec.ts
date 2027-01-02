// Selecting words in a reply and answering just those (docs/tasks/quote-reply.md),
// with a real mouse drag, and a touch on the phone.
import type { Locator, Page } from "@playwright/test";
import { exchange, expect, test } from "./fixtures";

test("selecting words in a reply, then Quote, quotes them in the next message", async ({ page, isMobile }) => {
  const { reply } = await exchange(page);
  const bubble = reply.locator(".bubble");
  const line = bubble.locator("p").first();
  const box = (await line.boundingBox())!;
  if (isMobile) {
    // Desktop Chromium never selects on a long touch, whatever it emulates, so
    // this is a real touch and then the selection Android would make of it.
    // The hold itself is a [device] check.
    const cdp = await page.context().newCDPSession(page);
    const at = { x: box.x + 20, y: box.y + 10 };
    await cdp.send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [at] });
    await page.waitForTimeout(700);
    await line.evaluate((el) => {
      const text = document.createTreeWalker(el, NodeFilter.SHOW_TEXT).nextNode()!;
      getSelection()!.setBaseAndExtent(text, 0, text, 5);
    });
    await cdp.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
  } else {
    await page.mouse.move(box.x + 2, box.y + 10);
    await page.mouse.down();
    await page.mouse.move(box.x + 90, box.y + 10, { steps: 6 });
    await expect(page.getByTestId("selection-bar")).toHaveCount(0);
    await page.mouse.up();
  }
  const words = (await page.evaluate(() => getSelection()!.toString())).trim();
  expect(words.length).toBeGreaterThan(0);
  await expect(page.getByTestId("copy-menu")).toHaveCount(0);

  const bar = page.getByTestId("selection-bar");
  await expect(bar).toBeVisible();
  const b = (await bar.boundingBox())!;
  const vp = page.viewportSize()!;
  expect(b.x).toBeGreaterThanOrEqual(0);
  expect(b.x + b.width).toBeLessThanOrEqual(vp.width);
  if (isMobile) {
    // Holding a word in a Chrome tab on Android slides its search panel over
    // the bottom of the page, about 95px of it with the navigation bar.
    expect(b.y + b.height).toBeLessThan(vp.height - 110);
    expect(b.y + b.height).toBeLessThan((await page.locator(".transcript").boundingBox())!.y + 1);
  }
  await page.screenshot({ path: test.info().outputPath("selected.png") });

  const button = bar.getByRole("button", { name: "Quote" });
  await (isMobile ? button.tap() : button.click());
  await expect(page.getByTestId("staged-quote")).toContainText(words);
  await expect(page.locator("textarea")).toBeFocused();
  await expect(bar).toHaveCount(0);

  const text = `about that ${Date.now()}`;
  const posted = page.waitForRequest((r) => r.method() === "POST" && r.url().endsWith("/v1/message"));
  await page.locator("textarea").fill(text);
  await page.screenshot({ path: test.info().outputPath("staged.png") });
  await page.getByRole("button", { name: "Send" }).click();
  expect((await posted).postDataJSON()).toMatchObject({ text, quoted_text: words });
  const sent = page.locator(".bubble-user", { hasText: text });
  await expect(sent.getByTestId("user-quote")).toHaveText(words);
  await expect(page.getByTestId("staged-quote")).toHaveCount(0);

  // The box kept it: a reload draws it from the server's row.
  await page.reload();
  await expect(page.locator(".bubble-user", { hasText: text }).getByTestId("user-quote")).toHaveText(words);
});

/** Selects the first words of `p`, with a real drag. */
async function drag(page: Page, p: Locator) {
  const box = (await p.boundingBox())!;
  await page.mouse.move(box.x + 2, box.y + 10);
  await page.mouse.down();
  await page.mouse.move(box.x + 90, box.y + 10, { steps: 6 });
  await page.mouse.up();
}

test("the button goes when the words are scrolled away, and comes back with them", async ({ page, isMobile }) => {
  test.skip(isMobile, "on a touch screen the bar is docked");
  const { reply } = await exchange(page, "#long");
  const line = reply.locator(".bubble p").last();
  await line.scrollIntoViewIfNeeded();
  await drag(page, line);
  const bar = page.getByTestId("selection-bar");
  await expect(bar).toBeVisible();
  const scroller = page.locator(".transcript");
  const top = await scroller.evaluate((el) => el.scrollTop);
  await scroller.evaluate((el) => (el.scrollTop = 0));
  await expect(bar).toHaveCount(0);
  await scroller.evaluate((el, to) => (el.scrollTop = to), top);
  await expect(bar).toBeVisible();
});

test("an approval card is not covered by it", async ({ page, isMobile }) => {
  test.skip(isMobile, "the selection is made with a mouse");
  const { reply } = await exchange(page);
  // The card waits until the words are selected.
  let show = () => {};
  const selected = new Promise<void>((done) => (show = done));
  await page.route("**/v1/**", async (route) => {
    if (route.request().method() === "GET") await selected;
    await route.continue();
  });
  await page.locator("textarea").fill("#approve please");
  await page.getByRole("button", { name: "Send" }).click();
  await drag(page, reply.locator(".bubble p").first());
  await expect(page.getByTestId("selection-bar")).toBeVisible();
  show();
  const card = page.getByTestId("permission");
  await expect(card).toBeVisible();
  await expect(page.getByTestId("selection-bar")).toHaveCount(0);
  await card.getByRole("button", { name: "Deny", exact: true }).click();
});

test("from a reply that covers the chat, Quote goes back to the chat", async ({ page, isMobile }) => {
  test.skip(isMobile, "a phone is never wide enough to open one");
  const { reply } = await exchange(page);
  await reply.locator(".bubble").click({ button: "right" });
  await page.getByRole("menuitem", { name: "Open beside chat" }).click();
  const pane = page.locator(".reading-reply");
  await expect(pane).toBeVisible();
  await page.setViewportSize({ width: 600, height: 800 });
  await expect(page.getByRole("dialog", { name: "Reading" })).toBeVisible();
  await drag(page, pane.locator("p").first());
  await page.getByTestId("selection-bar").getByRole("button", { name: "Quote" }).click();
  await expect(pane).toHaveCount(0);
  await expect(page.getByTestId("staged-quote")).toBeVisible();
  await expect(page.locator("textarea")).toBeFocused();
});
