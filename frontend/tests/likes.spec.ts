import { expect, test, type Page } from "./fixtures/afterclass";

async function openLikes(page: Page) {
  await page.goto("/");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByRole("button", { name: /Aarav Sharma/ }).click();
  await page.getByRole("link", { name: "Likes", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Likes", exact: true })).toBeVisible();
}

const tara = "View Tara Krishnan's profile";
const shots = "test-results/phase-2f";

test("likes, keyboard profile details and both themes at all four sizes", async ({ page }) => {
  const errors: Error[] = [];
  page.on("pageerror", (error) => errors.push(error));
  await openLikes(page);
  const profile = page.getByRole("button", { name: tara });

  for (const [width, height] of [[360, 800], [390, 844], [430, 932], [1440, 900]]) {
    await page.setViewportSize({ width, height });
    for (const theme of ["dark", "light"]) {
      if (theme === "light") await page.getByRole("button", { name: "Switch to light theme" }).click();
      await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
      await page.evaluate(() => window.scrollTo(0, 0));
      await expect(profile).toBeVisible();
      await page.locator(".like-portrait img").first().evaluate((image: HTMLImageElement) => image.decode());
      await page.screenshot({ path: `${shots}/likes-${width}x${height}-${theme}.png` });

      await profile.focus();
      await page.keyboard.press("Enter");
      const dialog = page.getByRole("dialog", { name: /Tara Krishnan/ });
      await expect(dialog.getByRole("heading", { level: 2 })).toBeFocused();
      await expect(dialog.getByRole("img", { name: /Tara Krishnan, photo 1/ })).toBeVisible();
      await expect(dialog.getByRole("heading", { name: "What you have in common" })).toBeAttached();
      await expect(dialog.getByRole("img", { name: "Liked photo", exact: true })).toBeAttached();
      const bounds = (await dialog.boundingBox())!;
      expect(bounds.x).toBeGreaterThanOrEqual(0);
      expect(bounds.x + bounds.width).toBeLessThanOrEqual(width);
      expect(bounds.y + bounds.height).toBeLessThanOrEqual(height);
      if (width === 390 || width === 1440) {
        await page.screenshot({ path: `${shots}/profile-${width}x${height}-${theme}.png` });
      }
      await page.keyboard.press("Escape");
      await expect(dialog).toBeHidden();
      await expect(profile).toBeFocused();
    }
    await page.getByRole("button", { name: "Switch to dark theme" }).click();
  }
  expect(errors).toEqual([]);
});

test("loading, empty and failed requests have distinct states with retry", async ({ page }) => {
  let release!: () => void;
  const gate = new Promise<void>((resolve) => { release = resolve; });
  await page.route("**/discovery/likes-received", async (route) => {
    await gate;
    await route.fulfill({ json: [] });
  });
  await page.route("**/discovery/likes-sent", (route) => route.fulfill({ status: 503, json: { detail: "Unavailable" } }));
  await openLikes(page);
  await expect(page.getByRole("status").filter({ hasText: /Loading incoming/ })).toBeVisible();
  release();
  await expect(page.getByRole("heading", { name: "No incoming likes yet" })).toBeVisible();
  await page.getByRole("button", { name: "Outgoing" }).click();
  await expect(page.getByRole("alert")).toHaveText("Couldn't load outgoing.");
  await page.unroute("**/discovery/likes-sent");
  await page.route("**/discovery/likes-sent", (route) => route.fulfill({ json: [] }));
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByRole("heading", { name: "No outgoing likes" })).toBeVisible();
});

test("a mutual like reveals both people once and opens its exact conversation", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await openLikes(page);
  const card = page.getByRole("article").filter({ has: page.getByRole("button", { name: tara }) });
  const response = page.waitForResponse((entry) => entry.url().endsWith("/discovery/swipe"));
  await card.getByRole("button", { name: "Like back" }).click();
  const result = await (await response).json();
  expect(result.new_match).toBe(true);
  const reveal = page.getByRole("dialog", { name: "It's a match!" });
  await expect(reveal.getByText("Aarav Sharma", { exact: true })).toBeVisible();
  await expect(reveal.getByText("Tara Krishnan", { exact: true }).first()).toBeVisible();
  await expect(reveal.locator("img")).toHaveCount(2);
  await expect(reveal.locator(".match-heart")).toHaveCSS("animation-name", "interaction-heart");
  await page.emulateMedia({ reducedMotion: "reduce" });
  await expect(reveal.locator(".match-heart")).toHaveCSS("animation-name", "none");
  await page.screenshot({ path: `${shots}/match-390x844-dark.png` });
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.screenshot({ path: `${shots}/match-1440x900-dark.png` });
  await reveal.getByRole("link", { name: "Start Conversation" }).click();
  await expect(page).toHaveURL(new RegExp(`/chat/${result.match_id}$`));
  await expect(page.getByRole("heading", { name: "Tara Krishnan", exact: true })).toBeVisible();
  await page.getByRole("link", { name: "Likes", exact: true }).click();
  await page.getByRole("button", { name: "Matches", exact: true }).click();
  const match = page.getByRole("article").filter({ has: page.getByRole("button", { name: tara }) });
  await expect(match.getByRole("link", { name: "Open conversation" })).toHaveAttribute("href", `/chat/${result.match_id}`);
  await expect(page.getByRole("dialog")).toHaveCount(0);
});

test("a contextual prompt compliment is carried into the new conversation", async ({ page }) => {
  await openLikes(page);
  const incoming = page.getByRole("article").filter({ hasText: "Ananya" });
  await expect(incoming).toBeVisible();
  const response = page.waitForResponse((entry) => entry.url().endsWith("/discovery/swipe"));
  await incoming.getByRole("button", { name: "Like back", exact: true }).click();
  const result = await (await response).json();
  expect(result.new_match).toBe(true);
  await page.goto(`/chat/${result.match_id}`);
  const conversation = page.getByRole("region", { name: /Conversation with Ananya/ });
  await expect(conversation.getByText(/Saw your Java Green prompt/)).toBeVisible();
  await expect(conversation.getByText("Comment on prompt", { exact: true })).toBeVisible();
  await expect(conversation.getByText("My ideal AfterClass evening on campus", { exact: true })).toBeVisible();
});
