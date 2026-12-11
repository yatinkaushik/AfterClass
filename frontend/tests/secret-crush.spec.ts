import { expect, test, type Page } from "./fixtures/afterclass";

test.describe.configure({ mode: "serial" });

async function demoSignIn(page: Page, name: RegExp) {
  await page.goto("/");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByRole("button", { name }).click();
  await expect(page.getByRole("heading", { name: "Discover", exact: true })).toBeVisible();
}

async function openCrush(page: Page) {
  await page.getByRole("link", { name: "Secret Crush", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Secret Crush", exact: true })).toBeVisible();
  await expect(page.getByRole("list", { name: "Five crush slots" }).getByRole("listitem")).toHaveCount(5);
}

test("five crush slots in both themes at all four requested sizes", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => { if (message.type() === "error") errors.push(message.text()); });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await demoSignIn(page, /Ananya Iyer/);
  await openCrush(page);
  await expect(page.getByText("Unmatched crushes stay private.")).toBeVisible();
  await expect(page.getByText("Saved privately")).toBeVisible();

  for (const [width, height] of [[360, 800], [390, 844], [430, 932], [1440, 900]]) {
    await page.setViewportSize({ width, height });
    for (const theme of ["dark", "light"]) {
      if (theme === "light") await page.getByRole("button", { name: "Switch to light theme" }).click();
      await expect(page.getByRole("banner")).toHaveCSS("background-color", theme === "light" ? "rgb(250, 246, 242)" : "rgb(16, 14, 23)");
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
      await page.evaluate(() => window.scrollTo(0, 0));
      await page.screenshot({ path: `playwright-report/phase-2l/crush-${width}x${height}-${theme}.png`, animations: "disabled" });
      const add = page.getByRole("button", { name: "Add a crush to slot 2" });
      await add.focus();
      await page.keyboard.press("Enter");
      const dialog = page.getByRole("dialog", { name: "Add a Secret Crush" });
      await expect(dialog.getByLabel("Campus handle")).toBeFocused();
      const bounds = (await dialog.boundingBox())!;
      expect(bounds.x).toBeGreaterThanOrEqual(0);
      expect(bounds.y).toBeGreaterThanOrEqual(0);
      expect(bounds.x + bounds.width).toBeLessThanOrEqual(width);
      expect(bounds.y + bounds.height).toBeLessThanOrEqual(height);
      await page.keyboard.press("Escape");
      await expect(dialog).toBeHidden();
      await expect(add).toBeFocused();
    }
    await page.getByRole("button", { name: "Switch to dark theme" }).click();
  }
  expect(errors).toEqual([]);
});

test("private additions, mutual reveal, refresh and conversation from independent accounts", async ({ page, browser }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await demoSignIn(page, /Aarav Sharma/);
  await openCrush(page);
  const other = await browser.newContext();
  try {
    const recipient = await other.newPage();
    await demoSignIn(recipient, /Ananya Iyer/);

    async function add(slot: number, handle: string) {
      const dialog = page.getByRole("dialog", { name: "Add a Secret Crush" });
      if (!(await dialog.isVisible())) await page.getByRole("button", { name: `Add a crush to slot ${slot}` }).click();
      await dialog.getByLabel("Campus handle").fill(handle);
      await dialog.getByRole("button", { name: "Add Secret Crush" }).click();
    }

    await add(1, " @AARAV.CSE ");
    await expect(page.getByRole("alert")).toHaveText("You cannot add your own handle.");
    await add(1, "fictional.unknown");
    await expect(page.getByRole("status")).toHaveText("Handle saved privately.");
    await expect(page.getByText("@fictional.unknown", { exact: true })).toBeVisible();
    await add(2, "FICTIONAL.UNKNOWN");
    await expect(page.getByRole("alert")).toHaveText("That handle is already in your private list.");
    await page.keyboard.press("Escape");
    await page.getByRole("button", { name: "Remove @fictional.unknown" }).click();
    await expect(page.getByText("@fictional.unknown", { exact: true })).toHaveCount(0);

    await add(1, "ananya.ece");
    const reveal = page.getByRole("dialog", { name: "It’s mutual." });
    await expect(reveal.getByText(/Ananya Iyer/)).toBeVisible();
    await expect(reveal.locator(".crush-celebrate")).toHaveCSS("animation-name", "crush-arrive");
    await page.emulateMedia({ reducedMotion: "reduce" });
    await expect(reveal.locator(".crush-celebrate")).toHaveCSS("animation-name", "none");
    await page.screenshot({ path: "playwright-report/phase-2l/crush-390x844-reveal-dark.png" });
    await expect(recipient.getByRole("heading", { name: "Discover", exact: true })).toBeVisible();
    await expect(recipient.getByText(/Secret Crush Mutual Reveal!/)).toHaveCount(0);
    await recipient.getByRole("button", { name: "Notifications" }).click();
    await expect(recipient.getByText("A Secret Crush is mutual", { exact: true })).toHaveCount(1);
    await recipient.getByRole("button", { name: "Notifications" }).click();
    await openCrush(recipient);
    await expect(recipient.getByText(/Mutual Reveal! Aarav/)).toBeVisible();
    await expect(recipient.getByRole("dialog")).toBeHidden();

    await page.reload();
    await expect(page.getByText(/Mutual Reveal! Ananya/)).toBeVisible();
    await expect(page.getByRole("dialog")).toBeHidden();
    await page.getByRole("button", { name: "Remove @ananya.ece" }).click();
    await expect(page.getByText(/Mutual Reveal! Ananya/)).toHaveCount(0);
    await add(1, "ananya.ece");
    await expect(page.getByText(/Mutual Reveal! Ananya/)).toBeVisible();
    await expect(page.getByRole("dialog")).toBeHidden();
    await page.getByRole("button", { name: "View reveal" }).click();
    await expect(reveal).toBeVisible();
    await expect(reveal.locator(".crush-celebrate")).toHaveCount(0);
    await page.setViewportSize({ width: 1440, height: 900 });
    // Capture the same persisted reveal in the light theme after its first presentation.
    await page.keyboard.press("Escape");
    await page.getByRole("button", { name: "Switch to light theme" }).click();
    await page.getByRole("button", { name: "View reveal" }).click();
    await expect(reveal).toBeVisible();
    await page.screenshot({ path: "playwright-report/phase-2l/crush-1440x900-reveal-light.png" });
    await reveal.getByRole("button", { name: "Start a conversation" }).click();
    await expect(page).toHaveURL(/\/chat\/\d+$/);
  } finally {
    await other.close();
  }
});
