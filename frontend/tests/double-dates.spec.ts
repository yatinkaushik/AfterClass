import { expect, test as base, type Browser, type Page } from "@playwright/test";
import { startWorker } from "./fixtures/worker.mjs";

const test = base.extend<{ origin: string }>({
  origin: async ({}, use) => {
    const worker = await startWorker();
    try { await use(worker.origin); } finally { await worker.close(); }
  },
});

const api = "/api/v1/double-dates";
const shots = "playwright-report/phase-2m6";

async function login(browser: Browser, origin: string, handle: string, url = "/double-dates") {
  const page = await browser.newPage({ baseURL: origin, viewport: { width: 390, height: 844 } });
  const resp = await page.request.post("/api/v1/auth/login", {
    data: { email: handle + "@demo.afterclass.example", password: "AfterClass@2026" },
  });
  expect(resp.ok()).toBeTruthy();
  const headers = { Authorization: `Bearer ${(await resp.json()).access_token}` };
  await page.goto(url);
  return { page, headers };
}

async function openGroup(page: Page, status: "active" | "pending") {
  await page.getByRole("button", { name: "Groups & plans", exact: true }).click();
  await page.locator(".dd-group-card").filter({ hasText: status === "active" ? /Private group chat|Unread messages/ : "Review proposed group" }).click();
  const id = new URL(page.url()).searchParams.get("room");
  expect(id).toMatch(/^[a-f0-9]{32}$/);
  return id!;
}

test("private friend code and exact shared-profile review work from Discovery", async ({ browser, origin }) => {
  test.setTimeout(85_000);
  const { page: first } = await login(browser, origin, "aarav.cse", "/discover");
  const { page: second } = await login(browser, origin, "meera.arch");
  try {
    await first.getByRole("link", { name: "Double Dates", exact: true }).click();
    await expect(first.getByRole("heading", { name: "Double Dates", exact: true })).toBeVisible();
    await first.getByRole("button", { name: "Create invitation", exact: true }).click();
    const code = await first.getByRole("textbox", { name: "Invitation code", exact: true }).inputValue();
    expect(code).toHaveLength(43);
    await second.getByRole("textbox", { name: "Friend’s invitation code" }).fill(code);
    await second.getByRole("button", { name: "Review invitation" }).click();
    await second.getByRole("button", { name: "Accept invitation" }).click();
    await expect(first.getByRole("heading", { name: "Your pair", exact: true })).toBeVisible();
    await first.getByRole("button", { name: "Create pair profile" }).click();
    const editor = first.getByRole("dialog", { name: "Edit pair profile" });
    await editor.getByRole("textbox", { name: "Pair name" }).fill("The Evening Boardgamers");
    await editor.getByRole("textbox", { name: "Introduction" }).fill("We like coffee and a game with short rules.");
    await editor.getByRole("textbox", { name: "Shared interests, separated by commas" }).fill("Coffee, Board games");
    await editor.getByRole("checkbox", { name: "Board games", exact: true }).check();
    await editor.getByRole("checkbox", { name: "Weekends", exact: true }).check();
    await editor.getByRole("button", { name: "Send draft for review" }).click();
    await expect(second.getByRole("heading", { name: "The Evening Boardgamers" })).toBeVisible();
    await first.getByRole("button", { name: "Approve this profile" }).click();
    await expect(first.getByText("You approved this draft.", { exact: false })).toBeVisible();
    await expect(second.getByText("Private draft", { exact: true })).toBeVisible();
    await second.getByRole("button", { name: "Approve this profile" }).click();
    await expect(first.getByText("Published", { exact: true })).toBeVisible();
    await expect(first.getByRole("heading", { name: "The Evening Boardgamers" })).toBeVisible();
    await first.screenshot({ path: `${shots}/pair-profile-mobile.png`, animations: "disabled" });
    await second.getByRole("button", { name: "Pause pair discovery" }).click();
    await expect(first.getByText("Discovery paused", { exact: true })).toBeVisible();
  } finally {
    await Promise.all([first.close(), second.close()]);
  }
});

test("proposed group stays private until the final independent confirmation", async ({ browser, origin }) => {
  test.setTimeout(85_000);
  const { page, headers } = await login(browser, origin, "arjun.cs");
  const peers = await Promise.all(["nikhil.it", "shruti.ai", "ishita.biotech"].map(handle => login(browser, origin, handle)));
  try {
    const room = await openGroup(page, "pending");
    const detail = page.getByRole("region", { name: "Review Double Date group" });
    await expect(detail.getByRole("heading", { name: "The Weekend Plot Twist" })).toBeVisible();
    await page.screenshot({ path: `${shots}/four-person-review-mobile.png`, animations: "disabled" });
    const response = await page.request.get(api + `/groups/${room}`, { headers });
    const version = (await response.json()).revision;
    await detail.getByRole("button", { name: "Confirm my place" }).click();
    await expect(detail.getByText("You confirmed your place.", { exact: false })).toBeVisible();
    await detail.getByRole("button", { name: "Withdraw confirmation" }).click();
    await expect(detail.getByRole("button", { name: "Confirm my place" })).toBeVisible();
    for (const peer of peers) {
      const response = await peer.page.request.post(api + `/groups/${room}/consent`, {
        headers: peer.headers, data: { action: "confirm", revision: version },
      });
      expect(response.ok()).toBeTruthy();
      expect((await response.json()).status).toBe("pending");
    }
    expect((await page.request.get(api + `/groups/${room}/messages`, { headers })).status()).toBe(404);
    await detail.getByRole("button", { name: "Confirm my place" }).click();
    const group = page.getByRole("region", { name: "Double Date conversation" });
    await expect(group.getByText("Private group of four")).toBeVisible();
    await expect(group.getByRole("textbox", { name: "Message" })).toBeEnabled();
  } finally {
    await Promise.all([page.close(), ...peers.map(peer => peer.page.close())]);
  }
});

test("group chat sync, reactions, Vibe Check and a four-person plan use private live state", async ({ browser, origin }) => {
  test.setTimeout(95_000);
  const { page, headers } = await login(browser, origin, "arjun.cs");
  const peers = await Promise.all(["nikhil.it", "tanya.cse", "aanya.arch"].map(handle => login(browser, origin, handle)));
  const first = peers[0].page;
  try {
    const id = await openGroup(page, "active");
    await first.goto(`/double-dates?tab=groups&room=${id}`);
    const chat = page.getByRole("region", { name: "Double Date conversation" });
    const otherChat = first.getByRole("region", { name: "Double Date conversation" });
    const text = "Would the group try a campus trivia night?";
    await chat.getByRole("textbox", { name: "Message" }).fill(text);
    await chat.getByRole("button", { name: "Send message" }).click();
    const incoming = otherChat.locator(".chat-message").filter({ hasText: text });
    await expect(incoming).toBeVisible();
    await incoming.getByRole("button", { name: "Message actions" }).click();
    await first.getByRole("dialog", { name: "Message actions" }).getByRole("button", { name: "Heart reaction" }).click();
    await expect(chat.locator(".chat-message").filter({ hasText: text }).getByLabel("Heart 1", { exact: true })).toBeVisible();
    await chat.getByRole("button", { name: "Vibe Check", exact: true }).click();
    const room = api + `/groups/${id}`;
    const data = await page.request.get(room + "/activities", { headers });
    const { vibe, plan } = await data.json();
    const activities = page.getByRole("dialog", { name: "In this group" });
    expect(vibe.status).toBe("open");
    const fields = activities.locator("fieldset");
    for (let index = 0; index < 5; index++) await fields.nth(index).getByRole("radio", { name: "Skip", exact: true }).check();
    await activities.getByRole("button", { name: "Send choices", exact: true }).click();
    await expect(activities.getByText("Your choices are saved.", { exact: false })).toBeVisible();
    await expect(activities.getByTestId("dd-vibe-reveal")).toHaveCount(0);
    for (const peer of peers.slice(1)) {
      const answered = await peer.page.request.put(room + "/vibes/" + vibe.id,
        { headers: peer.headers, data: { answers: [0, 1, null, 0, 1] } });
      expect(answered.ok()).toBeTruthy();
    }
    await expect(activities.getByTestId("dd-vibe-reveal")).toBeVisible();
    await page.screenshot({ path: `${shots}/group-vibe-mobile.png`, animations: "disabled" });
    await activities.getByRole("button", { name: "Date plans", exact: true }).click();
    await activities.getByRole("button", { name: "Approve this plan", exact: true }).click();
    await expect(activities.getByText("You approved this revision.", { exact: false })).toBeVisible();
    for (const peer of peers) {
      const response = await peer.page.request.post(room + `/plans/${plan.id}/actions`, {
        headers: peer.headers, data: { version: plan.version, action: "approve" },
      });
      expect(response.ok()).toBeTruthy();
    }
    await expect(activities.getByRole("heading", { name: "Agreed plan", exact: true })).toBeVisible();
    await activities.getByRole("button", { name: "Share in chat", exact: true }).click();
    await expect(activities.getByRole("button", { name: "Shared in chat", exact: true })).toBeDisabled();
    await page.screenshot({ path: `${shots}/group-plan-mobile.png`, animations: "disabled" });
    await activities.getByRole("button", { name: "Close", exact: true }).click();
    await expect(chat.getByRole("button", { name: /Shared group date plan/ })).toHaveCount(2);
  } finally {
    await Promise.all([page.close(), ...peers.map(peer => peer.page.close())]);
  }
});

test("Double Dates stays within the viewport in both themes on mobile, tablet and desktop", async ({ browser, origin }) => {
  test.setTimeout(95_000);
  const { page } = await login(browser, origin, "arjun.cs");
  try {
    const id = await openGroup(page, "active");
    for (const [width, height] of [[360, 800], [390, 844], [430, 932], [768, 1024], [1440, 900]]) {
      for (const theme of ["dark", "light"]) {
        await page.setViewportSize({ width, height });
        await page.evaluate(value => localStorage.setItem("afterclass-auth", JSON.stringify({ state: { theme: value }, version: 1 })), theme);
        await page.goto("/double-dates?tab=discover");
        await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
        await expect(page.getByRole("heading", { name: "The Café Regulars", exact: true })).toBeVisible();
        expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
        await page.screenshot({ path: `${shots}/discover-${width}x${height}-${theme}.png`, animations: "disabled" });
        await page.goto(`/double-dates?tab=groups&room=${id}`);
        const chat = page.getByRole("region", { name: "Double Date conversation" });
        const composer = chat.getByRole("textbox", { name: "Message" });
        await expect(composer).toBeVisible();
        const rect = await chat.boundingBox();
        expect(rect && rect.width <= width && rect.height <= height).toBeTruthy();
        await expect(composer).toBeInViewport();
        expect(await chat.evaluate(element => element.scrollWidth <= element.clientWidth + 1)).toBeTruthy();
        await page.screenshot({ path: `${shots}/chat-${width}x${height}-${theme}.png`, animations: "disabled" });
        const datePlans = chat.getByRole("button", { name: "Date plans", exact: true });
        await expect(datePlans).toBeEnabled();
        await datePlans.focus();
        await expect(datePlans).toBeFocused();
        await page.keyboard.press("Enter");
        await expect(page.getByRole("dialog", { name: "In this group" })).toBeVisible();
        await page.keyboard.press("Escape");
        await expect(datePlans).toBeFocused();
      }
    }
  } finally {
    await page.close();
  }
});
