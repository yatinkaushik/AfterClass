import { expect, test, type Page } from "./fixtures/afterclass";
import { startWorker } from "./fixtures/worker.mjs";

// Other files intentionally consume both incoming likes. This journey needs
// the original two likes and a separate unread state for every test.
test.use({
  baseURL: async ({}, use) => {
    const isolated = await startWorker();
    try { await use(isolated.origin); } finally { await isolated.close(); }
  },
});

async function enter(page: Page, name: string, path: string) {
  const response = await page.request.post("/api/v1/auth/login", {
    data: { email: name + "@demo.afterclass.example", password: "AfterClass@2026" },
  });
  expect(response.ok()).toBeTruthy();
  await page.goto(path);
  return { Authorization: "Bearer " + (await response.json()).access_token };
}

test("history opens without a socket or list and recovers a missed event on resume", async ({ page, browser }) => {
  test.setTimeout(60000);
  await page.setViewportSize({ width: 390, height: 844 });
  const peer = await browser.newContext();
  try {
    const sender = await peer.newPage();
    const headers = await enter(sender, "meera.arch", "/chat");
    const href = await sender.getByRole("link", {name: /Aarav Sharma/}).first().getAttribute("href");
    const path = "/api/v1/matches/" + href!.split("/").pop() + "/messages";
    let sockets = 0;
    await page.routeWebSocket("**/api/v1/auth/ws", route => {
      if (++sockets > 1) route.connectToServer();
    });
    await page.route("**/api/v1/matches?*", route => route.abort());
    await enter(page, "aarav.cse", href!);
    await expect(page.getByRole("textbox", { name: "Message", exact: true })).toBeVisible();
    await expect(page.getByText("Loading messages…")).toBeHidden();
    const message = "Missed during sleep";
    const sent = await sender.request.post(path, { headers, data: { content: message, client_id: crypto.randomUUID() } });
    expect(sent.ok()).toBeTruthy();
    await page.evaluate(() => document.dispatchEvent(new Event("visibilitychange")));
    await expect.poll(() => sockets).toBeGreaterThan(1);
    await expect(page.locator(".chat-message-body").getByText(message, { exact: true })).toHaveCount(1);
    await page.evaluate(() => window.dispatchEvent(new Event("online")));
    await expect.poll(() => sockets).toBeGreaterThan(2);
    await expect(page.locator(".chat-message-body").getByText(message, { exact: true })).toHaveCount(1);
  } finally { await peer.close(); }
});

test("footer shows real likes and unread messages and synchronizes across sessions", async ({ page, browser }) => {
  test.setTimeout(50000);
  await page.setViewportSize({width:390,height:844});
  await enter(page, "aarav.cse", "/discover");
  const likes = page.getByRole("link", { name: "Likes", exact: true });
  const chats = page.getByRole("link", { name: "Chats", exact: true });
  await expect(likes).toHaveAttribute("aria-description", "2 unread");
  await expect(page.getByRole("button", { name: "Notifications" })).toHaveCount(0);
  await expect(page.getByRole("navigation", { name: "Main navigation" }).getByRole("link")).toHaveCount(5);
  const second = await browser.newContext();
  const other = await browser.newContext();
  try {
    const reader = await second.newPage();
    const sender = await other.newPage();
    const mine = await enter(reader, "aarav.cse", "/likes");
    const peer = await enter(sender, "meera.arch", "/chat");
    const incoming = await reader.request.get("/api/v1/discovery/likes-received", {headers: mine});
    const id = (await incoming.json())[0].user_id;
    expect((await reader.request.post("/api/v1/discovery/likes-received/" + id + "/seen", { headers: mine })).ok()).toBeTruthy();
    await expect(likes).toHaveAttribute("aria-description", "1 unread");
    const href = await sender.getByRole("link", {name: /Aarav Sharma/}).first().getAttribute("href");
    const path = "/api/v1/matches/" + href!.split("/").pop();
    const message = await sender.request.post(path + "/messages", { headers: peer, data: {
      content: "Across devices", client_id: crypto.randomUUID(),
    }});
    expect(message.ok()).toBeTruthy();
    await expect(chats).toHaveAttribute("aria-description", "1 unread");
    await page.screenshot({path:"playwright-report/round2/footer.png"});
    expect((await reader.request.post(path + "/read/" + (await message.json()).id, {headers:mine})).ok()).toBeTruthy();
    await expect(chats).not.toHaveAttribute("aria-description", /unread/);
    await expect(likes).toHaveAttribute("aria-description", "1 unread");
  } finally { await second.close(); await other.close(); }
});
