import { expect, test, type Page } from "./fixtures/afterclass";

const root = "/api/v1/campus-hub";
const shots = "playwright-report/phase-2m3";

async function login(page: Page, handle = "ananya.ece", view = "") {
  const result = await page.request.post("/api/v1/auth/login", {
    data: { email: handle + "@demo.afterclass.example", password: "AfterClass@2026" },
  });
  expect(result.ok()).toBeTruthy();
  const headers = { Authorization: `Bearer ${(await result.json()).access_token}` };
  await page.goto("/campus" + view);
  await expect(page.getByRole("heading", { name: "Campus Hub", exact: true })).toBeVisible();
  return headers;
}

for (const [width, height] of [[360, 800], [390, 844], [430, 932], [768, 1024], [1440, 900]]) {
  test(`Campus Hub fits both themes at ${width}x${height}`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await login(page);
    const nav = page.getByRole("navigation", { name: "Campus Hub sections" });
    const events = nav.getByRole("button", { name: "Campus Events", exact: true });
    await expect(nav.getByRole("button")).toHaveCount(4);
    await events.click();
    await expect(page.getByRole("heading", { name: "Fictional campus music evening" })).toBeVisible();
    for (const theme of ["dark", "light"]) {
      if (theme === "light") await page.getByRole("button", { name: "Switch to light theme" }).click();
      await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
      await expect(events).toHaveAttribute("aria-pressed", "true");
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
      await page.evaluate(() => window.scrollTo(0, 0));
      await page.screenshot({ path: `${shots}/events-${width}x${height}-${theme}.png`, animations: "disabled" });
    }
  });
}

test("publishes, pauses and removes an opted-in availability listing", async ({ page }) => {
  await login(page, "meera.arch");
  const editor = page.locator("section").filter({ has: page.getByRole("heading", { name: "Share availability" }) });
  await editor.getByText("Edit or renew listing", { exact: true }).click();
  await editor.getByRole("checkbox", { name: "Coffee", exact: true }).check();
  await editor.getByLabel("Availability window").selectOption("now");
  await editor.getByLabel("Description (optional)").fill("A coffee and a short walk.");
  await editor.getByRole("button", { name: "Publish availability" }).click();
  await expect(editor.getByText("Shared", { exact: true })).toBeVisible();
  await editor.getByRole("button", { name: "Pause", exact: true }).click();
  await expect(editor.getByText("Paused", { exact: true })).toBeVisible();
  await editor.getByRole("button", { name: "Resume", exact: true }).click();
  await expect(editor.getByText("Shared", { exact: true })).toBeVisible();
  await editor.getByRole("button", { name: "Remove listing", exact: true }).click();
  await expect(editor.getByRole("button", { name: "Publish availability" })).toBeVisible();
});

test("explicit academic acceptance opens a scoped conversation and either student can end it", async ({ page, browser }) => {
  const study = { topic: "dsa", cadence: "recurring", subjects: "Data structures" };
  const own = await login(page, "rohan.ai", "?view=study");
  const second = await browser.newContext();
  try {
    const peer = await second.newPage();
    const target = await login(peer, "kabir.biotech", "?view=study");
    for (const [session, headers] of [[page, own], [peer, target]] as const) {
      const published = await session.request.put(root + "/listings/study", { headers, data: study });
      expect(published.ok()).toBeTruthy();
    }
    const profile = await peer.request.get("/api/v1/profile/me", { headers: target });
    const name = (await profile.json()).display_name;
    await page.reload();
    await page.getByRole("button", { name: `Invite ${name}`, exact: true }).click();
    const invite = page.getByRole("dialog", { name: `Invite ${name}` });
    await invite.getByLabel("Introduction (optional)").fill("Shall we review recursion?");
    await invite.getByRole("button", { name: "Send invitation", exact: true }).click();
    await expect(invite).toBeHidden();
    await peer.getByRole("button", { name: "Invitations", exact: true }).click();
    await expect(peer.getByText("Shall we review recursion?")).toBeVisible();
    await expect(peer.getByRole("button", { name: "Open conversation" })).toHaveCount(0);
    await peer.getByRole("button", { name: "Accept invitation" }).click();
    await peer.getByRole("button", { name: "Open conversation" }).click();
    const chat = peer.getByRole("dialog", { name: /Campus conversation with/ });
    await chat.getByRole("textbox", { name: "Message" }).fill("Let’s start with a tree traversal.");
    await chat.getByRole("button", { name: "Send message" }).click();
    await expect(chat.getByText("Let’s start with a tree traversal.")).toBeVisible();
    await chat.getByRole("button", { name: "Close", exact: true }).click();
    await peer.getByRole("button", { name: "End connection", exact: true }).click();
    await peer.getByRole("button", { name: "Confirm end connection" }).click();
    await expect(peer.getByText("ended", { exact: true })).toBeVisible();
    await expect(peer.getByRole("button", { name: "Open conversation" })).toHaveCount(0);
  } finally { await second.close(); }
});

test("event interest is private by default and can be shared or withdrawn", async ({ page }) => {
  await login(page, "diya.mba", "?view=events");
  const event = page.getByRole("article").filter({ has: page.getByRole("heading", { name: "Fictional design club workshop" }) });
  await event.getByText("Save attendance interest", { exact: true }).click();
  const consent = event.getByRole("checkbox", { name: "Opt in to event partner discovery" });
  await expect(consent).not.toBeChecked();
  await event.getByRole("button", { name: "Save interest", exact: true }).click();
  await expect(event.getByText("Interest saved privately")).toBeVisible();
  await consent.check();
  await event.getByRole("button", { name: "Save interest", exact: true }).click();
  await event.getByRole("button", { name: "Find a partner", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Find an event partner" });
  await expect(dialog.getByText("No eligible students have opted in to meet a partner for this event.")).toBeVisible();
  await dialog.getByRole("button", { name: "Close", exact: true }).click();
  await event.getByRole("button", { name: "Withdraw interest", exact: true }).click();
  await expect(event.getByText("Save attendance interest", { exact: true })).toBeVisible();
});
