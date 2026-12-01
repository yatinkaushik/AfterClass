import { expect, test, type Page } from "./fixtures/afterclass";

async function login(page: Page, handle = "ananya.ece", path = "/discover") {
  const response = await page.request.post("/api/v1/auth/login", { data: {
    email: handle + "@demo.afterclass.example", password: "AfterClass@2026",
  } });
  expect(response.ok()).toBeTruthy();
  await page.goto(path);
  return (await response.json()).access_token as string;
}

const screenshots = "playwright-report/phase-2m2";
for (const [width, height] of [[360, 800], [390, 844], [430, 932], [768, 1024], [1440, 900]]) {
  test(`collections and persistent actions at ${width}x${height} in both themes`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await login(page);
    const nav = page.getByRole("navigation", { name: "Discovery collections" });
    await expect(nav.getByRole("button")).toHaveCount(7);
    await expect(nav.getByRole("button", { name: "For You" })).toHaveAttribute("aria-pressed", "true");
    await nav.getByRole("button", { name: "Most Compatible" }).click();
    await expect(page.getByRole("heading", { name: "Most Compatible", exact: true })).toBeVisible();
    await expect(page.getByTestId("discovery-photo")).toBeVisible();
    for (const theme of ["dark", "light"]) {
      if (theme === "light") await page.getByRole("button", { name: "Switch to light theme" }).click();
      await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
      await expect(page.getByRole("button", { name: "Like", exact: true })).toBeInViewport({ ratio: 1 });
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
      await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
      await page.screenshot({ path: `${screenshots}/most-compatible-${width}x${height}-${theme}.png`, animations: "disabled" });
    }
  });
}

test("a daily recommendation survives reload and a pass can be reconsidered", async ({ page }) => {
  await login(page, "meera.arch");
  const nav = page.getByRole("navigation", { name: "Discovery collections" });
  const mostCompatible = nav.getByRole("button", { name: "Most Compatible" });
  const photo = page.getByTestId("discovery-photo").locator("img");
  await mostCompatible.click();
  await expect(photo).toBeVisible();
  const initial = await photo.getAttribute("src");
  await page.reload();
  await mostCompatible.click();
  await expect(photo).toHaveAttribute("src", initial!);
  await page.getByRole("button", { name: "Pass", exact: true }).click();
  await expect(page.getByRole("heading", { name: "No recommendation available today" })).toBeVisible();
  await nav.getByRole("button", { name: "Second Chance" }).click();
  await expect(photo).toHaveAttribute("src", initial!);
  await page.getByRole("button", { name: "Comment on photo", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Send a comment" });
  await dialog.getByRole("textbox").fill("This photo has a great campus story.");
  const sent = page.waitForResponse(response => response.url().endsWith("/discovery/swipe"));
  await dialog.getByRole("button", { name: "Like with Note" }).click();
  const response = await sent;
  expect(response.ok()).toBeTruthy();
  expect(response.request().postDataJSON()).toMatchObject({
    collection: "second-chance", action: "super_note", liked_item_type: "photo",
  });
});

test("matching preferences save independently of disclosure and reduce the pool when strict", async ({ page }) => {
  const token = await login(page, "kabir.biotech", "/profile?section=privacy");
  const form = page.locator("form").filter({ has: page.getByRole("button", { name: "Save matching preferences", exact: true }) });
  await form.getByText("Food preferences", { exact: true }).click();
  const field = form.locator("details").filter({ has: page.getByText("Food preferences", { exact: true }) });
  await field.getByRole("textbox", { name: "Your answer" }).fill("Vegetarian");
  await field.getByRole("checkbox", { name: "Show on my profile" }).uncheck();
  await field.getByRole("combobox", { name: "Matching preference" }).selectOption("dealbreaker");
  await field.getByRole("textbox", { name: "Looking for" }).fill("Fictional rare food preference");
  await form.getByRole("button", { name: "Save matching preferences", exact: true }).click();
  await expect(page.getByText("Matching preferences saved.")).toBeVisible();
  const response = await page.request.get("/api/v1/profile/me", { headers: { Authorization: `Bearer ${token}` } });
  expect((await response.json()).discovery_preferences).toMatchObject({
    attributes: { food: { visible: false, values: ["Vegetarian"] } },
    matching: { food: { mode: "dealbreaker", values: ["Fictional rare food preference"] } },
  });
  await page.getByRole("navigation", { name: "Main navigation" }).getByRole("link", { name: "Discover" }).click();
  await expect(page.getByText("Your dealbreakers can reduce the number of profiles available.")).toBeVisible();
  await expect(page.getByRole("heading", { name: "You’re all caught up" })).toBeVisible();
});

test("a failed collection can be retried", async ({ page }) => {
  await login(page);
  await page.route("**/api/v1/discovery/collection/same-frequency?*", route =>
    route.fulfill({ status: 500, json: { detail: "fixture" } }));
  await page.getByRole("button", { name: "Same Frequency", exact: true }).click();
  await expect(page.getByRole("alert")).toHaveText("Couldn’t load this collection.");
  await page.unroute("**/api/v1/discovery/collection/same-frequency?*");
  await page.getByRole("button", { name: "Try again", exact: true }).click();
  await expect(page.getByRole("alert")).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Same Frequency", exact: true })).toBeVisible();
});
