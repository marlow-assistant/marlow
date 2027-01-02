// Selecting words in a reply and answering just those (docs/tasks/quote-reply.md),
// with a real mouse drag, and a touch on the phone.
import { exchange, expect, test } from "./fixtures";

test("selecting words in a reply, then Reply, quotes them in the next message", async ({ page, isMobile }) => {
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
  await page.screenshot({ path: test.info().outputPath("selected.png") });

  const button = bar.getByRole("button", { name: "Reply" });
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
