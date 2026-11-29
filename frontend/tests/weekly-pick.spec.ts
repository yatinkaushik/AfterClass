import { expect, test } from "./fixtures/afterclass";

const shots = "playwright-report/phase-2i";

test("Weekly Pick stays stable across reloads, supports keyboard profile view and records a pass", async ({ page }) => {
  test.setTimeout(60_000);
  await page.goto("/");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByRole("button", { name: /Aarav Sharma/ }).click();
  await page.getByRole("link", { name: "Weekly Pick", exact: true }).click();
  const card = page.getByRole("article");
  const heading = card.getByRole("heading", { level: 2 });
  await expect(heading).toBeVisible();
  const candidate = await heading.textContent();
  await page.reload();
  await expect(heading).toHaveText(candidate!);
  await expect(page.locator(".weekly-refresh time")).toContainText(/Mon.*IST/i);

  for (const [width, height] of [[360, 800], [390, 844], [430, 932], [1440, 900]]) {
    await page.setViewportSize({ width, height });
    for (const theme of ["dark", "light"]) {
      if (theme === "light") await page.getByRole("button", { name: "Switch to light theme" }).click();
      await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
      await page.evaluate(() => window.scrollTo(0, 0));
      await page.screenshot({ path: `${shots}/weekly-pick-${width}x${height}-${theme}.png` });
      const open = card.getByRole("button", { name: "View profile" });
      await open.focus();
      await page.keyboard.press("Enter");
      const dialog = page.getByRole("dialog", { name: candidate! });
      await expect(dialog.getByRole("heading", { level: 2 })).toBeFocused();
      await page.keyboard.press("Escape");
      await expect(open).toBeFocused();
    }
    await page.getByRole("button", { name: "Switch to dark theme" }).click();
  }
  await card.getByRole("button", { name: "Pass", exact: true }).click();
  await expect(page.getByRole("heading", { name: "You passed on this pick" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { name: "You passed on this pick" })).toBeVisible();
});

test("Weekly Pick handles an unavailable recommendation and recovers from request errors", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByRole("button", { name: /Aarav Sharma/ }).click();
  let retry = false;
  await page.route("**/api/v1/discovery/weekly-pick", (route) => retry
    ? route.fulfill({ json: { card: null, decision: null, reason: null, week_start: "2026-11-23", next_refresh_at: new Date(Date.now() + 86_400_000).toISOString() } })
    : route.fulfill({ status: 503, json: { detail: "Unavailable" } }));
  await page.getByRole("link", { name: "Weekly Pick", exact: true }).click();
  await expect(page.getByRole("alert")).toHaveText(/Couldn.t load your Weekly Pick/);
  retry = true;
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByRole("heading", { name: "No suitable pick right now" })).toBeVisible();
});
