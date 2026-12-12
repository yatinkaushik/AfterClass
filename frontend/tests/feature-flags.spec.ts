import { expect, test } from "./fixtures/afterclass";

test("Launch V1 and Full Experience share the same account and respond to live release changes", async ({ page }) => {
  test.setTimeout(90_000);
  const login = await page.request.post("/api/v1/auth/dev-demo/aarav.cse");
  expect(login.ok()).toBe(true);
  const { access_token } = await login.json();
  const headers = { Authorization: "Bearer " + access_token };
  await page.goto("/discover");
  await expect(page.getByRole("link", { name: "Weekly Pick", exact: true })).toBeVisible();
  const socket = page.waitForEvent("websocket");
  await page.goto("/music");
  await socket;
  await expect(page.getByRole("heading", { name: "Music after class", exact: true })).toBeVisible();

  const launch = await page.request.put("/api/v1/admin/features", { headers, data: { scope_id: 0, preset: "Launch V1" } });
  expect(launch.ok()).toBe(true);
  await expect(page).toHaveURL(/\/discover$/);
  await expect(page.getByRole("link", { name: "Weekly Pick", exact: true })).toHaveCount(0);
  await expect(page.getByRole("navigation", { name: "Discovery collections" }).getByRole("button")).toHaveText(["For You", "Most Compatible"]);
  const navLabels = ["Discover", "Likes", "Secret Crush", "Chats", "Profile"];
  const received = await page.request.get("/api/v1/discovery/likes-received", { headers });
  const unseen = (await received.json()).filter((card: {unread: boolean}) => card.unread).length;
  for (const [width, height] of [[320, 568], [360, 800], [390, 844], [430, 932], [768, 1024], [1024, 768], [1440, 900]]) {
    await page.setViewportSize({ width, height });
    for (const theme of ["light", "dark"]) {
      const themeSwitch = page.getByRole("button", { name: "Switch to " + theme + " theme" });
      if (await themeSwitch.isVisible()) await themeSwitch.click();
      await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
      const visible = page.getByRole("navigation", { name: "Main navigation" }).getByRole("link");
      await expect(visible).toHaveCount(navLabels.length);
      for (const [index, label] of navLabels.entries()) {
        await expect(visible.nth(index)).toHaveAccessibleName(label);
      }
      // Check visible labels separately from the live unread counters.
      expect(await visible.evaluateAll(links => links.map(link => {
        const copy = link.cloneNode(true) as HTMLElement;
        copy.querySelector(".ac-tab-badge")?.remove();
        return copy.textContent?.trim();
      }))).toEqual(navLabels);
      if (unseen) await expect(visible.nth(1)).toHaveAttribute("aria-description", unseen + " unread");
      else await expect(visible.nth(1)).not.toHaveAttribute("aria-description", /unread/);
      if (width === 390) await page.screenshot({ path: "playwright-report/round2/launch-" + theme + ".png" });
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
    }
  }
  await page.goto("/moments");
  await expect(page).toHaveURL(/\/discover$/);
  await page.getByRole("link", { name: "Chats", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Chats", exact: true })).toBeVisible();
  await page.getByRole("link", { name: /Meera Nair/ }).click();
  await expect(page.getByRole("button", { name: "Record voice message" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Share music" })).toHaveCount(0);

  await page.goto("/admin");
  await page.getByText("Manage release features", { exact: true }).click();
  await page.getByRole("combobox", { name: "Scope", exact: true }).selectOption("0");
  await page.getByRole("combobox", { name: "Release preset", exact: true }).selectOption("Full Experience");
  await page.getByRole("button", { name: "Apply preset" }).click();
  await expect(page.getByText("Feature settings saved.", { exact: true })).toBeVisible();
  await page.getByRole("link", { name: "Discover", exact: true }).click();
  await expect(page.getByRole("link", { name: "Weekly Pick", exact: true })).toBeVisible();
});
