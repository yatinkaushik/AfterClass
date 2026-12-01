import { expect, test, type Page } from "./fixtures/afterclass";

const photos = "test-results/phase-2g";
const peer = "Meera Nair";

async function signIn(page: Page) {
  await page.goto("/");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByRole("button", { name: /Aarav Sharma/ }).click();
  await expect(page).toHaveURL(/\/discover$/);
}

async function openList(page: Page) {
  await page.getByRole("link", { name: "Chats", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Chats", exact: true })).toBeVisible();
}

async function openThread(page: Page, name = peer) {
  const row = page.getByRole("link", { name: new RegExp(name) }).first();
  await row.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name, exact: true })).toBeVisible();
  await expect(page.getByText("Live updates connected")).toBeVisible();
}

test("chat layouts, search and keyboard navigation at all requested sizes", async ({ page }) => {
  await signIn(page);
  await openList(page);
  const search = page.getByRole("searchbox", { name: "Search conversations" });
  await search.fill("unfindable person");
  await expect(page.getByText("No conversations match your search.")).toBeVisible();
  await page.getByRole("button", { name: "Clear search" }).click();

  for (const [width, height] of [[360, 800], [390, 844], [430, 932], [1440, 900]]) {
    await page.setViewportSize({ width, height });
    for (const theme of ["dark", "light"]) {
      if (theme === "light") await page.getByRole("button", { name: "Switch to light theme" }).click();
      await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
      if (width === 390 || width === 1440) await page.screenshot({ path: `${photos}/list-${width}x${height}-${theme}.png` });
      await openThread(page);
      const thread = page.getByRole("region", { name: `Conversation with ${peer}` });
      await expect(thread.getByRole("heading", { name: peer })).toBeFocused();
      await expect(thread.getByRole("textbox", { name: "Message" })).toBeInViewport();
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
      if (width < 768) await expect(page.getByRole("region", { name: "Conversations" })).toBeHidden();
      else await expect(page.getByRole("region", { name: "Conversations" })).toBeVisible();
      if (width === 390 && theme === "dark") {
        const composer = thread.getByRole("textbox", { name: "Message" });
        await composer.focus();
        await page.setViewportSize({ width, height: height - 270 });
        await expect(composer).toBeInViewport();
        await page.setViewportSize({ width, height });
      }
      await page.screenshot({ path: `${photos}/thread-${width}x${height}-${theme}.png` });
      await thread.getByRole("link", { name: "Back to conversations" }).click();
    }
    await page.getByRole("button", { name: "Switch to dark theme" }).click();
  }
});

test("independent accounts exchange messages, see unread counts and retry once after a lost response", async ({ page, browser }) => {
  const socketUrls: string[] = [];
  page.on("websocket", (socket) => {
    if (["/api/v1/auth/ws", "/ws"].includes(new URL(socket.url()).pathname)) socketUrls.push(socket.url());
  });
  await signIn(page);
  await openList(page);
  const second = await browser.newContext();
  try {
    const received = await second.newPage();
    const login = await received.request.post("/api/v1/auth/login", { data: {
      email: "meera.arch@demo.afterclass.example", password: "AfterClass@2026",
    } });
    expect(login.ok()).toBe(true);
    await received.goto("/chat");
    await expect(received.getByRole("heading", { name: "Chats", exact: true })).toBeVisible();
    await openThread(page);
    const senderThread = page.getByRole("region", { name: `Conversation with ${peer}` });
    let attempts = 0;
    const ids: string[] = [];
    await page.route("**/matches/*/messages", async (route) => {
      if (route.request().method() !== "POST") return route.continue();
      attempts++;
      ids.push(route.request().postDataJSON().client_id);
      const response = await route.fetch();
      expect(response.ok()).toBe(true);
      if (attempts === 1) {
        // Save the message upstream and deliberately lose its response downstream.
        await route.fulfill({ status: 503, json: { detail: "Connection interrupted" } });
      } else {
        await route.fulfill({ response });
      }
    });
    await page.getByText("Conversation starters and games").click();
    const starter = "Coffee after lectures?";
    await page.getByRole("button", { name: starter, exact: true }).click();
    const input = page.getByRole("textbox", { name: "Message" });
    await expect(input).toHaveValue(starter);
    expect(attempts).toBe(0);
    // Hold the sender's history on the old page until retry so the lost-ack affordance is visible.
    let allowRefresh = false;
    await page.route("**/matches/*/messages?*", async (route) => {
      if (!allowRefresh) await route.fulfill({ json: [] });
      else await route.continue();
    });
    await input.press("Shift+Enter");
    await input.pressSequentially("After the last lecture.");
    const content = `${starter}\nAfter the last lecture.`;
    await input.press("Enter");
    await expect(page.getByText("Failed: Connection interrupted")).toBeVisible();
    const aarav = received.getByRole("link", { name: /Aarav Sharma/ }).first();
    await expect(aarav.locator(".chat-count")).toHaveText("1");
    allowRefresh = true;
    await page.getByRole("button", { name: "Retry", exact: true }).click();
    await expect.poll(() => attempts).toBe(2);
    expect(ids[0]).toBe(ids[1]);
    await expect(senderThread.getByText(content, { exact: true })).toHaveCount(1);
    await openThread(received, "Aarav Sharma");
    await expect(received.getByRole("region", { name: "Conversation with Aarav Sharma" }).getByText(content, { exact: true })).toBeVisible();
    await received.bringToFront();
    await expect(page.getByText("Read", { exact: true }).last()).toBeAttached();
    await received.getByRole("textbox", { name: "Message" }).fill("See you by the library!");
    await expect(page.getByText("Meera is typing…")).toBeAttached();
    await received.getByRole("button", { name: "Send message" }).click();
    await expect(senderThread.getByText("See you by the library!", { exact: true })).toBeVisible();
    await page.reload();
    await expect(senderThread.getByText("See you by the library!", { exact: true })).toBeVisible();
    await expect(senderThread.getByText(content, { exact: true })).toHaveCount(1);
    expect(socketUrls.length).toBeGreaterThan(0);
    for (const url of socketUrls) {
      const parsed = new URL(url);
      expect(parsed.search).toBe("");
      expect(parsed.pathname).toBe("/api/v1/auth/ws");
    }
  } finally {
    await second.close();
  }
});

test("a dropped connection reconnects and unmatch requires confirmation", async ({ page }) => {
  let attempts = 0;
  await page.routeWebSocket("**/api/v1/auth/ws", (route) => {
    attempts++;
    if (attempts === 1) route.close({ code: 1012, reason: "Test reconnect" });
    else route.connectToServer();
  });
  await signIn(page);
  await openList(page);
  await openThread(page);
  expect(attempts).toBeGreaterThanOrEqual(2);
  await page.getByRole("button", { name: "Unmatch", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: /Unmatch/ });
  await expect(dialog.getByRole("button", { name: "Confirm unmatch" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(page.getByRole("heading", { name: peer })).toBeVisible();
  await page.getByRole("button", { name: "Block or report" }).click();
  await page.getByRole("button", { name: `Block ${peer}`, exact: true }).click();
  await expect(page.getByRole("button", { name: "Confirm block" })).toBeVisible();
  await page.getByRole("button", { name: "Cancel", exact: true }).click();
  await expect(page.getByRole("button", { name: "Submit report" })).toBeDisabled();
});
