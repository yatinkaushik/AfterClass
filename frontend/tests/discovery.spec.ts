import { expect, test, type Page } from "./fixtures/afterclass";
import { startWorker } from "./fixtures/worker.mjs";

const viewportSizes = [
  { width: 360, height: 800 },
  { width: 390, height: 844 },
  { width: 430, height: 932 },
  { width: 1440, height: 900 },
];

async function openDiscovery(page: Page, demoUser: RegExp = /Ananya Iyer/i) {
  await page.goto("/");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByRole("button", { name: demoUser }).click();
  await expect(page.getByRole("heading", { name: "Discover", exact: true })).toBeVisible();
  await expect(page.getByTestId("discovery-photo")).toBeVisible();
}

for (const viewport of viewportSizes) {
  const size = `${viewport.width}x${viewport.height}`;
  test(`Discovery layout, themes and navigation at ${size}`, async ({ page }) => {
    await page.setViewportSize(viewport);
    await openDiscovery(page);

    const nav = page.getByRole("navigation", { name: "Main navigation" });
    const discover = nav.getByRole("link", { name: "Discover" });
    await expect(discover).toHaveAttribute("aria-current", "page");
    await expect(nav.getByRole("link")).toHaveCount(viewport.width < 768 ? 5 : 6);
    const defaultColor = await nav.getByRole("link", { name: "Likes" }).evaluate((node) => getComputedStyle(node).color);
    await expect(discover).not.toHaveCSS("color", defaultColor);

    async function verifyActions() {
      const geometry = await nav.boundingBox();
      for (const action of ["Like", "Pass", "Send Note"]) {
        const button = page.getByRole("button", { name: action, exact: true });
        await expect(button).toBeInViewport({ ratio: 1 });
        const box = (await button.boundingBox())!;
        if (viewport.width < 768) expect(box.y + box.height).toBeLessThanOrEqual(geometry!.y);
        expect(await button.evaluate((node) => {
          const rect = node.getBoundingClientRect();
          return node.contains(document.elementFromPoint(rect.x + rect.width / 2, rect.y + rect.height / 2));
        })).toBe(true);
      }
      expect(await page.evaluate(() => window.scrollY)).toBe(0);
    }

    const html = page.locator("html");
    await expect(html).toHaveCSS("background-color", "rgb(16, 14, 23)");
    await verifyActions();

    const image = page.getByTestId("discovery-photo").locator("img");
    await expect.poll(() => image.evaluate((node: HTMLImageElement) => node.naturalWidth)).toBeGreaterThan(0);
    await page.screenshot({ path: `playwright-report/phase-2l/discovery-${size}-dark.png`, animations: "disabled" });

    await page.getByRole("button", { name: "Switch to light theme" }).click();
    await expect(html).toHaveAttribute("data-theme", "light");
    await expect(html).toHaveCSS("background-color", "rgb(250, 246, 242)");
    await expect(page.getByRole("banner")).toHaveCSS("background-color", "rgb(250, 246, 242)");
    await verifyActions();
    await page.screenshot({ path: `playwright-report/phase-2l/discovery-${size}-light.png`, animations: "disabled" });
    await page.reload();
    await expect(html).toHaveAttribute("data-theme", "light");

    await page.getByRole("button", { name: "Filters" }).click();
    const filters = page.getByRole("dialog", { name: "Discovery filters" });
    await expect(filters).toBeVisible();
    const filterBox = (await filters.boundingBox())!;
    expect(filterBox.x).toBeGreaterThanOrEqual(0);
    expect(filterBox.width + filterBox.x).toBeLessThanOrEqual(viewport.width);
    if (viewport.width < 640) {
      expect(filterBox.y + filterBox.height).toBeCloseTo(viewport.height, 0);
    } else {
      expect(filterBox.y + filterBox.height / 2).toBeCloseTo(viewport.height / 2, 0);
    }
    if (viewport.width === 390) {
      await page.screenshot({ path: `playwright-report/phase-2l/discovery-${size}-filters-light.png`, animations: "disabled" });
    }
    await page.keyboard.press("Escape");
    await expect(filters).toBeHidden();

    for (const [label, path] of [
      ["Likes", "/likes"],
      ["Crush", "/secret-crush"],
      ["Chats", "/chat"],
      ["Profile", "/profile"],
      ["Discover", "/discover"],
    ]) {
      const tab = nav.getByRole("link", { name: label, exact: true });
      await tab.click();
      await expect(page).toHaveURL(new RegExp(`${path}$`));
      await expect(tab).toHaveAttribute("aria-current", "page");
      await expect(nav.locator('[aria-current="page"]')).toHaveCount(1);
    }
    await page.getByRole("link", { name: "Campus Hangouts" }).click();
    await expect(page).toHaveURL(/\/activities$/);
  });
}

test("filter drafts apply and clear, and note input isolates arrow keys", async ({ page }) => {
  await openDiscovery(page, /Aarav Sharma/i);
  const filterButton = page.getByRole("button", { name: /^Filters/ });
  const dialog = page.getByRole("dialog");
  let swipeRequests = 0;
  page.on("request", (request) => {
    if (request.url().endsWith("/discovery/swipe")) swipeRequests += 1;
  });
  await filterButton.click();
  await dialog.getByLabel("Discovery intent").selectOption("dating");
  await dialog.getByLabel("Department").fill(" CSE ");
  await dialog.getByLabel("Department").press("ArrowLeft");
  const filtered = page.waitForResponse((response) => response.url().includes("intent=dating&department=CSE") && response.ok());
  await dialog.getByRole("button", { name: "Apply filters" }).click();
  await filtered;
  await expect(filterButton).toHaveText("Filters (active)");

  await filterButton.click();
  await expect(dialog.getByLabel("Department")).toHaveValue("CSE");
  await dialog.getByRole("button", { name: "Clear filters" }).click();
  await dialog.getByRole("button", { name: "Apply filters" }).click();
  await expect(filterButton).toHaveText("Filters");

  await page.getByRole("button", { name: "Send Note", exact: true }).click();
  const note = page.getByPlaceholder("Loved your prompt about Java Green...");
  await note.fill("See you at Java Green");
  await note.press("ArrowRight");
  await expect(note).toHaveValue("See you at Java Green");
  await page.getByRole("button", { name: "Cancel", exact: true }).click();
  expect(swipeRequests).toBe(0);
});

test("touch, keyboard and item likes send the expected actions", async ({ browser }) => {
  const worker = await startWorker();
  const context = await browser.newContext({
    baseURL: worker.origin,
    viewport: { width: 390, height: 844 },
    isMobile: true,
    hasTouch: true,
  });
  try {
    const page = await context.newPage();
    const cdp = await context.newCDPSession(page);
    // Use a demo account without seeded incoming likes, so contextual likes
    // remain in Outgoing regardless of the day's recommendation order.
    const login = await context.request.post("/api/v1/auth/login", { data: {
      email: "rohan.ai@demo.afterclass.example", password: "AfterClass@2026",
    } });
    expect(login.ok()).toBeTruthy();
    await page.goto("/discover");
    await expect(page.getByTestId("discovery-photo")).toBeVisible();
    // Virtual skips keep the gesture assertions separate from backend writes.
    const requestBodies: Record<string, string>[] = [];
    await page.route("**/api/v1/discovery/swipe", async (route) => {
      const body = route.request().postDataJSON();
      requestBodies.push(body);
      if (body.liked_item_type) {
        const response = await route.fetch();
        await route.fulfill({ response });
      } else {
        await route.fulfill({ json: { matched: false, match_id: null, compatibility_score: null } });
      }
    });

    const photo = page.getByTestId("discovery-photo");
    async function expectAction(action: string, trigger: () => Promise<unknown>) {
      const initialCount = requestBodies.length;
      const priorCard = await photo.getByRole("heading").textContent();
      await trigger();
      await expect.poll(() => requestBodies.length).toBe(initialCount + 1);
      expect(requestBodies.at(-1)?.action).toBe(action);
      await expect(photo.getByRole("heading")).not.toHaveText(priorCard!);
    }

    async function swipe(distance: number) {
      const { x, y, width, height } = (await photo.boundingBox())!;
      const start = x + width / 2;
      const at = (offset: number) => ({ x: start + offset, y: y + height / 2 });
      await cdp.send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [at(0)] });
      for (const step of [0.25, 0.5, 0.75, 1]) {
        await cdp.send("Input.dispatchTouchEvent", { type: "touchMove", touchPoints: [at(step * distance)] });
      }
      await cdp.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
    }

    await expectAction("pass", () => swipe(-115));
    await expectAction("like", () => swipe(115));
    await expectAction("pass", () => page.keyboard.press("ArrowLeft"));
    await expectAction("like", () => page.keyboard.press("ArrowRight"));
    async function verifyItemLike(type: string, reference: string | undefined, trigger: () => Promise<unknown>) {
      const responsePromise = page.waitForResponse((response) =>
        response.url().endsWith("/discovery/swipe") && response.request().postDataJSON().liked_item_type === type
      );
      await expectAction("like", trigger);
      const response = await responsePromise;
      expect(response.ok()).toBe(true);
      const body = requestBodies.at(-1)!;
      expect(body).toMatchObject({
        liked_item_type: type,
        liked_item_ref: reference ?? expect.any(String),
      });

      const headers = await response.request().allHeaders();
      const sent = await page.request.get("/api/v1/discovery/likes-sent", {
        headers: { Authorization: headers.authorization },
      });
      expect(sent.ok()).toBe(true);
      expect(await sent.json()).toEqual(expect.arrayContaining([expect.objectContaining({
        user_id: body.target_user_id,
        liked_item_type: type,
        liked_item_ref: body.liked_item_ref,
      })]));
      if ((await response.json()).new_match) {
        await page.getByRole("link", { name: "Continue Discovering" }).click();
      }
    }

    await verifyItemLike("photo", undefined, () => page.getByRole("button", { name: "Like this photo" }).click());
    await page.getByText("Profile details", { exact: true }).click();
    const prompt = page.getByRole("button", { name: /^Like prompt:/ }).first();
    const label = await prompt.getAttribute("aria-label");
    await verifyItemLike("prompt", label?.replace("Like prompt: ", ""), () => prompt.click());
  } finally {
    await context.close();
    await worker.close();
  }
});
