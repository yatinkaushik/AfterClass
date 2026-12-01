import { expect, test } from "./fixtures/afterclass";

const shots = "playwright-report/phase-2h";

test("Blind Match queues independently, stays anonymous, and preserves chat after mutual reveal", async ({ page, browser }) => {
  test.setTimeout(60_000);
  const frames: string[] = [];
  page.on("websocket", (socket) => {
    if (socket.url().endsWith("/api/v1/auth/ws")) socket.on("framereceived", ({ payload }) => {
      if (typeof payload === "string" && payload.includes("blind_match_changed")) frames.push(payload);
    });
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByRole("button", { name: /Aarav Sharma/ }).click();
  await page.getByRole("link", { name: "Blind Match", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Blind Match", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Opt in", exact: true }).click();
  await page.getByRole("button", { name: "Find a Blind Match" }).click();
  await expect(page.getByRole("heading", { name: "Looking for a partner" })).toBeVisible();
  let release!: () => void;
  const gate = new Promise<void>((resolve) => { release = resolve; });
  await page.route("**/api/v1/blind-match/queue", async (route) => {
    try {
      const response = await route.fetch();
      await gate;
      await route.fulfill({ response });
    } catch {
      await route.abort().catch(() => {});
    }
  }, { times: 1 });
  await page.getByRole("button", { name: "Stop looking" }).click();
  const confirmation = page.getByRole("button", { name: "Turn off Blind Match", exact: true });
  try {
    await page.getByRole("button", { name: "Opt out" }).click();
    await expect(confirmation).toBeVisible();
  } finally {
    release();
  }
  await expect(page.getByText("Find someone new", { exact: true })).toBeVisible();
  await expect(confirmation).toBeEnabled();
  await confirmation.click();
  await page.getByRole("button", { name: "Opt in", exact: true }).click();
  await page.getByRole("button", { name: "Find a Blind Match" }).click();
  await expect(page.getByRole("heading", { name: "Looking for a partner" })).toBeVisible();

  const second = await browser.newContext();
  try {
    const peer = await second.newPage();
    const login = await peer.request.post("/api/v1/auth/login", { data: {
      email: "diya.mba@demo.afterclass.example", password: "AfterClass@2026",
    } });
    expect(login.ok()).toBe(true);
    await peer.goto("/blind-match");
    await peer.getByRole("button", { name: "Opt in", exact: true }).click();
    await peer.getByRole("button", { name: "Find a Blind Match" }).click();
    await expect(page.getByRole("heading", { name: "Anonymous chat" })).toBeVisible();
    await expect(peer.getByRole("heading", { name: "Anonymous chat" })).toBeVisible();
    const card = page.getByRole("region", { name: "Anonymous compatibility" });
    await expect(card).not.toContainText(/Diya|diya\.mba/);
    await expect(page.locator(".blind-page img, .blind-page a[href^='/chat/']")).toHaveCount(0);

    for (const [width, height] of [[360, 800], [390, 844], [430, 932], [1440, 900]]) {
      await page.setViewportSize({ width, height });
      for (const theme of ["dark", "light"]) {
        if (theme === "light") await page.getByRole("button", { name: "Switch to light theme" }).click();
        await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
        expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
        await page.evaluate(() => window.scrollTo(0, 0));
        await page.screenshot({ path: `${shots}/blind-${width}x${height}-${theme}.png`, fullPage: true });
      }
      await page.getByRole("button", { name: "Switch to dark theme" }).click();
    }

    await page.getByRole("button", { name: "What's currently on your playlist?" }).click();
    const composer = page.getByRole("textbox", { name: "Message", exact: true });
    await expect(composer).toHaveValue("What's currently on your playlist?");
    await expect(peer.getByText("What's currently on your playlist?", { exact: true })).toHaveCount(1);
    await composer.press("Enter");
    await expect(peer.getByRole("list").filter({ hasText: /currently on your playlist/ })).toBeVisible();
    await peer.getByRole("textbox", { name: "Message", exact: true }).fill("A little jazz for the walk home.");
    await peer.getByRole("button", { name: "Send message" }).click();
    await expect(page.getByText("A little jazz for the walk home.")).toBeVisible();

    await page.getByRole("button", { name: "Report", exact: true }).click();
    await page.getByLabel("What happened?").fill("A test report from a fictional account.");
    await page.getByRole("button", { name: "Submit report" }).click();
    await expect(page.getByText("Report sent to campus moderation.")).toBeVisible();
    await page.getByRole("button", { name: "Block partner" }).click();
    const blockDialog = page.getByRole("dialog", { name: "Block this partner?" });
    await expect(blockDialog.getByRole("button", { name: "Confirm block" })).toBeVisible();
    await expect(blockDialog.getByRole("button", { name: "Close" })).toBeEnabled();
    await page.keyboard.press("Escape");
    await expect(blockDialog).toBeHidden();

    const consent = async (student: typeof page) => {
      await student.getByRole("button", { name: "Reveal My Identity" }).click();
      await student.getByRole("button", { name: "Confirm reveal" }).click();
    };
    await consent(page);
    await expect(peer.getByText("Your partner is ready to reveal. The choice is yours.")).toBeVisible();
    await expect(peer.locator(".blind-page img")).toHaveCount(0);
    await page.getByRole("button", { name: "Withdraw reveal consent" }).click();
    await expect(peer.getByText("Your partner is ready to reveal. The choice is yours.")).toHaveCount(0);
    await consent(peer);
    await expect(page.locator(".blind-page img")).toHaveCount(0);
    await consent(page);

    const chatLink = page.getByRole("link", { name: "Continue conversation" });
    await expect(page.getByRole("heading", { name: /^Meet Diya/ })).toBeVisible();
    await expect(peer.getByRole("heading", { name: "Meet Aarav Sharma" })).toBeVisible();
    const href = await chatLink.getAttribute("href");
    await expect(peer.getByRole("link", { name: "Continue conversation" })).toHaveAttribute("href", href!);
    await page.setViewportSize({ width: 390, height: 844 });
    await page.emulateMedia({ reducedMotion: "reduce" });
    await expect(page.locator(".blind-reveal .chat-avatar")).toHaveCSS("animation-name", "none");
    await page.screenshot({ path: `${shots}/reveal-390x844-dark.png` });
    await chatLink.click();
    await expect(page).toHaveURL(new RegExp(`${href}$`));
    await expect(page.getByText("A little jazz for the walk home.", { exact: true }).last()).toBeVisible();
    expect(frames.length).toBeGreaterThan(0);
    expect(frames.every((frame) => JSON.parse(frame).type === "blind_match_changed" &&
      Object.keys(JSON.parse(frame).payload).length === 0)).toBe(true);
  } finally {
    await second.close();
  }
});
