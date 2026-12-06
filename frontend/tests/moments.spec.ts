import { expect, test as base, type Browser, type Page } from "@playwright/test";
import { startWorker } from "./fixtures/worker.mjs";

const test = base.extend<{ origin: string }>({
  origin: async ({}, use) => {
    const worker = await startWorker();
    try { await use(worker.origin); } finally { await worker.close(); }
  },
});
const shots = "playwright-report/phase-2m7";

async function session(browser: Browser, origin: string, handle: string, path = "/moments") {
  const page = await browser.newPage({ baseURL: origin, viewport: { width: 390, height: 844 }, reducedMotion: "reduce" });
  const response = await page.request.post("/api/v1/auth/login", {
    data: { email: handle + "@demo.afterclass.example", password: "AfterClass@2026" },
  });
  expect(response.ok()).toBeTruthy();
  await page.goto(path);
  return page;
}

function opened(page: Page) {
  return page.getByRole("dialog", { name: "Campus Moment", exact: true });
}

test("Moment draft, preview, publishing and audience controls work from Discovery", async ({ browser, origin }) => {
  test.setTimeout(65_000);
  const page = await session(browser, origin, "aarav.cse", "/discover");
  try {
    const preview = page.getByRole("region", { name: "Campus Moments preview" });
    await expect(preview).toBeVisible();
    await preview.getByRole("link", { name: /Campus Moments/ }).first().click();
    const create = page.getByRole("button", { name: "Create Moment" });
    await create.click();
    let composer = page.getByRole("dialog", { name: "Create a Moment" });
    await expect(composer.getByRole("radio", { name: /Romantic matches/ })).toBeChecked();
    await composer.getByRole("textbox", { name: /Moment text/ }).fill("Fictional demo: What would you put in a campus reading corner?");
    await composer.getByRole("button", { name: "Save draft & close" }).click();
    await expect(create).toBeFocused();
    await create.click();
    await expect(composer.getByRole("textbox", { name: /Moment text/ })).toHaveValue(/campus reading corner/);
    await composer.getByRole("radio", { name: /Eligible campus students/ }).check();
    await composer.getByRole("button", { name: "Preview", exact: true }).click();
    await expect(composer).toBeVisible();
    await composer.getByRole("checkbox", { name: /share this Moment with the wider audience/ }).check();
    await composer.getByRole("button", { name: "Preview", exact: true }).click();
    const review = page.getByRole("dialog", { name: "Preview your Moment" });
    await expect(review.getByText(/campus reading corner/)).toBeVisible();
    await page.screenshot({ path: shots + "/composer-preview-mobile.png", animations: "disabled" });
    await review.getByRole("button", { name: "Publish Moment" }).click();
    await expect(opened(page).getByText(/campus reading corner/)).toBeVisible();
    await opened(page).getByRole("button", { name: "Change audience" }).click();
    const audience = page.getByRole("dialog", { name: "Change Moment audience" });
    await audience.getByRole("radio", { name: /Selected connections/ }).check();
    await audience.getByRole("checkbox", { name: /Romantic match/ }).first().check();
    await audience.getByRole("button", { name: "Save audience" }).click();
    await expect(opened(page).getByText(/Selected connections/)).toBeVisible();
    await opened(page).getByRole("button", { name: "Delete Moment", exact: true }).click();
    await opened(page).getByRole("button", { name: "Confirm deletion" }).click();
    await expect(opened(page)).toHaveCount(0);
    await expect(page.getByText(/campus reading corner/)).toHaveCount(0);
  } finally { await page.close(); }
});

test("Private poll, reactions, saves and a revoked reply stay synchronized", async ({ browser, origin }) => {
  test.setTimeout(80_000);
  const mate = await session(browser, origin, "aarav.cse");
  const author = await session(browser, origin, "meera.arch");
  try {
    await mate.getByRole("button", { name: /Open .* poll Moment/ }).click();
    const viewer = opened(mate);
    await expect(viewer.getByRole("progressbar")).toHaveCount(0);
    await viewer.getByRole("button", { name: "Dosa", exact: true }).click();
    await expect(viewer.getByRole("button", { name: "Dosa", exact: true })).toHaveAttribute("aria-pressed", "true");
    await expect(viewer.getByText(/at least 3 eligible votes/)).toBeVisible();
    await mate.screenshot({ path: shots + "/poll-mobile.png", animations: "disabled" });
    await viewer.getByRole("button", { name: "Save", exact: true }).click();
    await expect(viewer.getByRole("button", { name: "Saved", exact: true })).toBeVisible();
    await viewer.getByRole("button", { name: "Close", exact: true }).click();
    await mate.getByRole("button", { name: "Saved", exact: true }).click();
    await expect(mate.getByText(/What should the next snack run be/)).toBeVisible();
    await mate.getByRole("button", { name: "Recent", exact: true }).click();
    await mate.getByRole("button", { name: /Open .* text Moment/ }).click();
    await viewer.getByRole("button", { name: "Heart reaction" }).click();
    await expect(viewer.getByRole("button", { name: "Heart reaction" })).toHaveAttribute("aria-pressed", "true");
    await viewer.getByRole("button", { name: "Reply", exact: true }).click();
    await viewer.getByRole("button", { name: "Use a conversation starter" }).click();
    await viewer.getByRole("textbox", { name: "Reply", exact: true }).fill("I’d start a fictional film club.");
    await viewer.getByRole("button", { name: "Send reply" }).click();
    await viewer.getByRole("link", { name: "Open conversation" }).click();
    const chat = mate.getByRole("region", { name: /Conversation with/ });
    await expect(chat.getByText("I’d start a fictional film club.", { exact: true })).toBeVisible();
    await expect(mate.getByRole("link", { name: "View Campus Moment" })).toBeVisible();
    await author.getByRole("button", { name: "My Moments" }).click();
    await author.getByRole("button", { name: /Open .* text Moment/ }).click();
    await opened(author).getByRole("button", { name: "Delete Moment", exact: true }).click();
    await opened(author).getByRole("button", { name: "Confirm deletion" }).click();
    await expect(mate.getByText("Moment unavailable", { exact: true })).toBeVisible();
    await expect(chat.getByText("I’d start a fictional film club.", { exact: true })).toBeVisible();
  } finally { await Promise.all([mate.close(), author.close()]); }
});

test("Moments feed and protected photo viewer fit five viewports in both themes", async ({ browser, origin }) => {
  test.setTimeout(110_000);
  const page = await session(browser, origin, "aarav.cse");
  try {
    for (const [width, height] of [[360, 800], [390, 844], [430, 932], [768, 1024], [1440, 900]]) {
      for (const theme of ["dark", "light"]) {
        await page.setViewportSize({ width, height });
        await page.evaluate(value => localStorage.setItem("afterclass-auth", JSON.stringify({ state: { theme: value }, version: 1 })), theme);
        await page.goto("/moments");
        await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
        await expect(page.getByRole("heading", { name: "Campus Moments", exact: true })).toBeVisible();
        const photo = page.getByRole("button", { name: /Open .* photo Moment/ });
        await expect(photo).toBeVisible();
        const feedPhoto = page.getByRole("img", { name: "Photo shared in this Moment" });
        await feedPhoto.scrollIntoViewIfNeeded();
        await expect.poll(() => feedPhoto.evaluate(element => (element as HTMLImageElement).naturalWidth)).toBeGreaterThan(0);
        await page.evaluate(() => window.scrollTo(0, 0));
        expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
        await page.screenshot({ path: shots + "/feed-" + width + "x" + height + "-" + theme + ".png", animations: "disabled" });
        await photo.focus();
        await page.keyboard.press("Enter");
        const dialog = opened(page);
        const image = dialog.getByRole("img", { name: "Photo shared in this Moment" });
        await expect(image).toBeVisible();
        await expect.poll(() => image.evaluate(element => (element as HTMLImageElement).naturalWidth)).toBeGreaterThan(0);
        expect(await dialog.evaluate(element => element.scrollWidth <= element.clientWidth + 1)).toBeTruthy();
        await page.screenshot({ path: shots + "/viewer-" + width + "x" + height + "-" + theme + ".png", animations: "disabled" });
        await page.keyboard.press("Escape");
        await expect(dialog).toHaveCount(0);
        await expect(photo).toBeFocused();
      }
    }
  } finally { await page.close(); }
});
