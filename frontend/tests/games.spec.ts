import { expect, test as base, type Browser, type Page, type WebSocketRoute } from "@playwright/test";
import { startWorker } from "./fixtures/worker.mjs";

const test = base.extend<{ origin: string }>({
  origin: async ({}, use) => {
    const worker = await startWorker();
    try { await use(worker.origin); } finally { await worker.close(); }
  },
});

const shots = "playwright-report/phase-2m5";

async function openChat(browser: Browser, origin: string, handle: string, peer: string,
                        prepare?: (page: Page) => Promise<void>) {
  const page = await browser.newPage({ baseURL: origin, viewport: { width: 390, height: 844 } });
  if (prepare) await prepare(page);
  const response = await page.request.post("/api/v1/auth/login", {
    data: { email: handle + "@demo.afterclass.example", password: "AfterClass@2026" },
  });
  expect(response.ok()).toBeTruthy();
  await page.goto("/chat");
  await page.getByRole("link", { name: new RegExp(peer) }).click();
  await expect(page.getByText("Live updates connected")).toBeVisible();
  return { page, headers: { Authorization: `Bearer ${(await response.json()).access_token}` } };
}

const modal = (page: Page) => page.getByRole("dialog", { name: "Conversation games" });
const button = (page: Page, name: string) => modal(page).getByRole("button", { name, exact: true });

async function invite(page: Page, title: string) {
  await page.getByRole("button", { name: "Open conversation games" }).click();
  await button(page, "Catalogue").click();
  await button(page, "Invite to " + title).click();
  await expect(modal(page).getByText("Invitation sent", { exact: true })).toBeVisible();
}

async function accept(page: Page, title: string) {
  await page.locator(".game-shelf").getByRole("button", { name: new RegExp(title) }).click();
  await button(page, "Accept invitation").click();
  await expect(button(page, "Start game")).toBeEnabled();
  await button(page, "Start game").click();
}

test("Vibe Check resumes after refresh and WebSocket reconnect, then reveals and hides history", async ({ browser, origin }) => {
  test.setTimeout(85_000);
  let socket: WebSocketRoute | undefined;
  let connections = 0;
  const { page: own } = await openChat(browser, origin, "aarav.cse", "Meera Nair", async page => {
    await page.routeWebSocket("**/api/v1/auth/ws", route => {
      connections++;
      socket = route;
      route.connectToServer();
    });
  });
  const { page: peer } = await openChat(browser, origin, "meera.arch", "Aarav Sharma");
  try {
    await invite(own, "Vibe Check");
    await accept(peer, "Vibe Check");
    await expect(modal(own).getByText("Question 1 of 5")).toBeVisible();
    await modal(own).getByRole("group", { name: "Answer choices" }).getByRole("button").first().click();
    await button(own, "Save answer").click();
    await expect(modal(own).getByText("Question 2 of 5")).toBeVisible();
    await expect(modal(peer).getByText("Question 1 of 5")).toBeVisible();
    const previousConnections = connections;
    await socket?.close({ code: 1012, reason: "Simulated interruption" });
    await expect.poll(() => connections).toBeGreaterThan(previousConnections);
    await expect(modal(own).getByText("Question 2 of 5")).toBeVisible();
    await own.reload();
    await own.locator(".game-shelf").getByRole("button", { name: /Vibe Check/ }).click();
    await expect(modal(own).getByText("Question 2 of 5")).toBeVisible();
    await own.screenshot({ path: `${shots}/vibe-question-390-dark.png`, animations: "disabled" });
    for (let question = 2; question <= 5; question++) {
      await expect(modal(own).getByText(`Question ${question} of 5`)).toBeVisible();
      await button(own, "Skip question").click();
    }
    await expect(modal(own).getByText("Your answers are saved.", { exact: false })).toBeVisible();
    await expect(button(own, "Reveal answers")).toHaveCount(0);
    await modal(peer).getByRole("group", { name: "Answer choices" }).getByRole("button").first().click();
    await button(peer, "Save answer").click();
    for (let question = 2; question <= 5; question++) {
      await expect(modal(peer).getByText(`Question ${question} of 5`)).toBeVisible();
      await button(peer, "Skip question").click();
    }
    await expect(button(own, "Reveal answers")).toBeEnabled();
    await button(peer, "Reveal answers").click();
    await expect(modal(own).getByText("You agreed on 1 of 1 questions you both answered.")).toBeVisible();
    await own.screenshot({ path: `${shots}/vibe-result-390-dark.png`, animations: "disabled" });
    await button(own, "Hide from my history").click();
    await button(own, "Confirm hide game").click();
    await button(own, "History").click();
    await expect(modal(own).getByRole("button", { name: "Pass the Aux Completed" })).toBeVisible();
    await expect(modal(own).getByRole("button", { name: "Vibe Check Completed" })).toHaveCount(0);
    await expect(modal(peer).getByTestId("game-reveal")).toBeVisible();
    await button(own, "Close").click();
    await expect(own.getByRole("textbox", { name: "Message" })).toBeVisible();
  } finally {
    await Promise.all([own.close(), peer.close()]);
  }
});

test("Build a Date recovers a failed submission and needs both confirmations before sharing", async ({ browser, origin }) => {
  test.setTimeout(85_000);
  const { page: own } = await openChat(browser, origin, "aarav.cse", "Meera Nair");
  const { page: peer } = await openChat(browser, origin, "meera.arch", "Aarav Sharma");
  try {
    await invite(own, "Build a Date");
    await accept(peer, "Build a Date");
    let failed = false;
    await own.route("**/api/v1/games/**/actions", route => {
      if (!failed && route.request().postDataJSON().action === "submit") {
        failed = true;
        return route.abort("failed");
      }
      return route.continue();
    });
    for (const page of [own, peer]) {
      for (const [label, option] of [
        ["Activity", "Coffee"], ["Food", "Café snacks"], ["Budget per person", "Under ₹200"], ["Setting", "Outdoor"],
        ["Duration", "About an hour"], ["Time of day", "Afternoon"], ["Vibe", "Good conversation"],
      ]) {
        await modal(page).getByRole("combobox", { name: label, exact: true }).selectOption(option);
      }
      await button(page, "Lock in preferences").click();
      if (page === own) {
        await expect(modal(own).getByRole("alert")).toBeVisible();
        await expect(modal(own).getByRole("combobox", { name: "Activity", exact: true })).toHaveValue("Coffee");
        await button(own, "Lock in preferences").click();
        await expect(modal(own).getByText("Your preferences are saved.", { exact: false })).toBeVisible();
      }
    }
    await button(peer, "Reveal answers").click();
    await expect(modal(own).getByRole("heading", { name: "Your game suggestion" })).toBeVisible();
    await button(own, "Confirm this plan").click();
    await expect(modal(own).getByText("You confirmed this suggestion.", { exact: false })).toBeVisible();
    await expect(button(own, "Share plan in chat")).toHaveCount(0);
    await button(peer, "Confirm this plan").click();
    await expect(modal(own).getByRole("heading", { name: "Plan agreed by both" })).toBeVisible();
    await button(own, "Save plan").click();
    await expect(button(own, "Saved to game history")).toBeDisabled();
    await button(own, "Share plan in chat").click();
    await expect(button(own, "Shared in chat")).toBeDisabled();
    await button(peer, "Continue chatting").click();
    await expect(peer.locator(".game-shelf").getByRole("button", { name: /Shared date plan/ })).toBeVisible();
    await expect(peer.getByRole("textbox", { name: "Message" })).toBeFocused();
  } finally {
    await Promise.all([own.close(), peer.close()]);
  }
});

test("Study Buddy games use consent and the non-romantic catalogue", async ({ browser, origin }) => {
  test.setTimeout(70_000);
  const path = "/api/v1/campus-hub";
  const first = await browser.newPage({ baseURL: origin });
  const second = await browser.newPage({ baseURL: origin, viewport: { width: 390, height: 844 } });
  try {
    const auth = async (page: Page, handle: string) => {
      const response = await page.request.post("/api/v1/auth/login", {
        data: { email: handle + "@demo.afterclass.example", password: "AfterClass@2026" },
      });
      expect(response.ok()).toBeTruthy();
      return { Authorization: `Bearer ${(await response.json()).access_token}` };
    };
    const owner = await auth(first, "rohan.ai");
    const peer = await auth(second, "kabir.biotech");
    for (const [page, headers] of [[first, owner], [second, peer]] as const) {
      expect((await page.request.put(path + "/listings/study", {
        headers, data: { topic: "dsa", cadence: "recurring", subjects: "Data structures" },
      })).ok()).toBeTruthy();
    }
    const profile = await second.request.get("/api/v1/profile/me", { headers: peer });
    const req = await first.request.post(path + "/requests", {
      headers: owner, data: { kind: "study", intention: "friendship", target_user_id: (await profile.json()).user_id },
    });
    expect(req.ok()).toBeTruthy();
    await second.goto("/campus?view=requests");
    await expect(second.getByRole("button", { name: "Open conversation" })).toHaveCount(0);
    await second.getByRole("button", { name: "Accept invitation" }).click();
    await second.getByRole("button", { name: "Open conversation" }).click();
    await second.getByRole("button", { name: "Conversation games", exact: true }).click();
    await expect(modal(second).getByRole("heading", { name: "Rapid Fire" })).toBeVisible();
    await expect(modal(second).getByRole("heading", { name: "Would You Rather" })).toBeVisible();
    await expect(modal(second).getByRole("heading", { name: "Build a Date" })).toHaveCount(0);
    await button(second, "Mute game notifications").click();
    await expect(button(second, "Mute game notifications")).toHaveAttribute("aria-pressed", "true");
    await second.screenshot({ path: `${shots}/study-games-390-dark.png`, animations: "disabled" });
    await button(second, "Close").click();
    await expect(second.getByRole("dialog", { name: /Campus conversation/ })).toBeVisible();
    await expect(second.getByRole("button", { name: "Conversation games", exact: true })).toBeFocused();
  } finally {
    await Promise.all([first.close(), second.close()]);
  }
});

test("game catalogue and saved plan fit both themes on phone, tablet and desktop", async ({ browser, origin }) => {
  test.setTimeout(90_000);
  const { page } = await openChat(browser, origin, "vikram.mech", "Kabir Verma");
  try {
    for (const [width, height] of [[360, 800], [390, 844], [430, 932], [768, 1024], [1440, 900]]) {
      for (const theme of ["dark", "light"]) {
        await page.setViewportSize({ width, height });
        await page.evaluate(value => {
          localStorage.setItem("afterclass-auth", JSON.stringify({ state: { theme: value }, version: 1 }));
        }, theme);
        await page.reload();
        await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
        await page.getByRole("button", { name: "Open conversation games" }).focus();
        await page.keyboard.press("Enter");
        await button(page, "Catalogue").click();
        await expect(modal(page).getByRole("heading", { name: "Vibe Check" })).toBeVisible();
        await expect(button(page, "Invite to Guess My Favourite")).toBeEnabled();
        const rect = await modal(page).boundingBox();
        expect(rect && rect.width <= width && rect.height <= height).toBeTruthy();
        expect(await modal(page).evaluate(element => element.scrollWidth <= element.clientWidth + 1)).toBeTruthy();
        await page.screenshot({ path: `${shots}/catalogue-${width}x${height}-${theme}.png`, animations: "disabled" });
        await page.keyboard.press("Escape");
        await expect(modal(page)).toBeHidden();
        await expect(page.getByRole("button", { name: "Open conversation games" })).toBeFocused();
      }
    }
    await page.locator(".game-shelf").getByRole("button", { name: /Shared date plan/ }).click();
    await expect(modal(page).getByRole("heading", { name: "Plan agreed by both" })).toBeVisible();
    await page.screenshot({ path: `${shots}/saved-date-desktop-light.png`, animations: "disabled" });
  } finally {
    await page.close();
  }
});
