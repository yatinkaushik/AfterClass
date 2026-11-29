import { expect, test, type Page } from "./fixtures/afterclass";

const shots = "playwright-report/phase-2i";
const sizes = [[360, 800], [390, 844], [430, 932], [1440, 900]];

async function signIn(page: Page, name: RegExp) {
  await page.goto("/");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByRole("button", { name }).click();
  await expect(page.getByRole("heading", { name: "Discover", exact: true })).toBeVisible();
}

test("hosts create and edit hangouts, attendees join and leave, and cancellation stays visible", async ({ page, browser }) => {
  test.setTimeout(60_000);
  const draftTitle = "Pencil and paper club";
  const title = "A little campus drawing break";
  await signIn(page, /Aarav Sharma/);
  await page.getByRole("link", { name: "Campus Hangouts", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Campus Hangouts", exact: true })).toBeVisible();
  const host = page.getByRole("button", { name: "Host a hangout" });
  await host.focus();
  await page.keyboard.press("Enter");
  const form = page.getByRole("dialog", { name: "Host a hangout" });
  await form.getByLabel("Title").fill(draftTitle);
  await form.getByRole("textbox", { name: /what.s the plan/i }).fill("Bring a sketchbook for an hour of campus drawing.");
  await form.getByLabel("Category").selectOption("creative");
  await form.getByLabel("Capacity, including you").fill("2");
  await form.getByRole("button", { name: "Post hangout" }).click();
  await expect(page.getByRole("button", { name: "Hosting", exact: true })).toHaveAttribute("aria-pressed", "true");
  const card = page.getByRole("article").filter({ hasText: draftTitle });
  await expect(card).toBeVisible();
  await card.getByRole("button", { name: "Edit", exact: true }).click();
  const edit = page.getByRole("dialog", { name: "Edit hangout" });
  await edit.getByLabel("Title").fill(title);
  await edit.getByRole("button", { name: "Save changes" }).click();
  const updated = page.getByRole("article").filter({ hasText: title });
  await expect(updated).toBeVisible();

  const second = await browser.newContext();
  try {
    const visitor = await second.newPage();
    await signIn(visitor, /Ananya Iyer/);
    await visitor.goto("/activities");
    await visitor.getByRole("combobox", { name: "Category", exact: true }).selectOption("creative");
    const listing = visitor.getByRole("article").filter({ hasText: title });
    await expect(listing.locator(".hangout-facts dd span").filter({ hasText: "1 spot left" })).toBeVisible();
    await expect(listing.getByText("View group")).toHaveCount(0);
    await listing.getByRole("button", { name: "Join hangout" }).click();
    await expect(listing.getByText("Full", { exact: true })).toBeVisible();
    await listing.getByText("View group").click();
    await expect(listing.getByText("Ananya Iyer", { exact: true })).toBeVisible();
    await visitor.getByRole("button", { name: "Joined", exact: true }).click();
    await listing.getByRole("button", { name: "Leave hangout" }).click();
    await expect(visitor.getByText("You left the hangout.")).toBeVisible();
    await visitor.getByRole("button", { name: "Upcoming", exact: true }).click();
    await listing.getByRole("button", { name: "Join hangout" }).click();

    await page.getByRole("button", { name: "Upcoming", exact: true }).click();
    await expect(updated).toBeVisible();
    for (const [width, height] of sizes) {
      await page.setViewportSize({ width, height });
      for (const theme of ["dark", "light"]) {
        if (theme === "light") await page.getByRole("button", { name: "Switch to light theme" }).click();
        await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
        expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
        await page.evaluate(() => window.scrollTo(0, 0));
        await page.screenshot({ path: `${shots}/hangouts-${width}x${height}-${theme}.png` });
      }
      await page.getByRole("button", { name: "Switch to dark theme" }).click();
    }
    await updated.getByRole("button", { name: "Cancel hangout" }).click();
    await page.getByRole("button", { name: "Confirm cancellation" }).click();
    await page.getByRole("button", { name: "Hosting", exact: true }).click();
    await expect(updated.getByText("Cancelled", { exact: true })).toBeVisible();
    await visitor.reload();
    await visitor.getByRole("button", { name: "Joined", exact: true }).click();
    await expect(listing.getByText("Cancelled", { exact: true })).toBeVisible();
    await expect(listing.getByRole("button", { name: "Join hangout" })).toHaveCount(0);
  } finally {
    await second.close();
  }
});

test("hangouts distinguish loading, error and empty states", async ({ page }) => {
  await signIn(page, /Aarav Sharma/);
  let release!: () => void;
  const gate = new Promise<void>((resolve) => { release = resolve; });
  let error = true;
  await page.route("**/api/v1/activities?*", async (route) => {
    await gate;
    if (error) await route.fulfill({ status: 503, json: { detail: "Offline" } });
    else await route.fulfill({ json: [] });
  });
  await page.getByRole("link", { name: "Campus Hangouts", exact: true }).click();
  await expect(page.getByRole("status").filter({ hasText: /Loading hangouts/ })).toBeVisible();
  release();
  await expect(page.getByRole("alert")).toHaveText(/Couldn.t load hangouts/);
  error = false;
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByRole("heading", { name: "No upcoming hangouts" })).toBeVisible();
});
