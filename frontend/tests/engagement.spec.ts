import { expect, test, type Page } from "./fixtures/afterclass";

test.use({ actionTimeout: 8000 });
const sizes = [[360, 800], [390, 844], [430, 932], [1440, 900]];
const shots = "playwright-report/phase-2k";

async function login(page: Page, handle: string) {
  const response = await page.request.post("/api/v1/auth/login", {
    data: { email: handle + "@demo.afterclass.example", password: "AfterClass@2026" },
  });
  expect(response.status()).toBe(200);
  await page.goto("/discover");
  await expect(page.getByRole("heading", { name: "Discover", exact: true })).toBeVisible();
}

test("campus extras preserve answers, authorize chat drafts and save inbox preferences", async ({ page, browser }) => {
  test.setTimeout(65_000);
  await login(page, "aarav.cse");
  const author = await browser.newContext();
  try {
    const peer = await author.newPage();
    await login(peer, "meera.arch");
    await peer.goto("/daily-question");
    await peer.getByRole("textbox", { name: "Your answer" }).fill("My campus pick is the architecture courtyard.");
    await peer.getByRole("button", { name: "Save answer" }).click();
    await expect(peer.getByText("Private answer saved.")).toBeVisible();

    await page.getByText("Campus extras", { exact: true }).click();
    await page.getByRole("link", { name: "Daily Question", exact: true }).click();
    await expect(page.getByText("My campus pick is the architecture courtyard.")).toHaveCount(0);
    await peer.getByRole("checkbox", { name: /Share with eligible/ }).check();
    await peer.getByRole("button", { name: "Update answer" }).click();
    await expect(peer.getByText("Answer shared.")).toBeVisible();
    await page.reload();
    await expect(page.getByText("My campus pick is the architecture courtyard.")).toBeVisible();
    await page.getByRole("link", { name: "Use as a conversation starter" }).click();
    await expect(page.getByRole("textbox", { name: "Message", exact: true })).toHaveValue(/I saw your answer to the campus question/);

    for (const [width, height] of sizes) {
      await page.setViewportSize({ width, height });
      for (const theme of ["dark", "light"]) {
        if (theme === "light") await page.getByRole("button", { name: "Switch to light theme" }).click();
        for (const [route, feature, title] of [
          ["/daily-question", "daily", "Daily Question"], ["/date-ideas", "ideas", "Campus Date Ideas"],
        ]) {
          await page.goto(route);
          await expect(page.getByRole("heading", { name: title, exact: true })).toBeVisible();
          await expect(page.getByRole("article").first()).toBeVisible();
          await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
          expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
          await page.screenshot({ path: shots + "/" + feature + "-" + width + "x" + height + "-" + theme + ".png" });
        }
      }
      await page.getByRole("button", { name: "Switch to dark theme" }).click();
    }

    const idea = page.getByRole("article").filter({ hasText: "Coffee and a campus catch-up" });
    await idea.getByRole("button", { name: "Bookmark", exact: true }).click();
    await expect(idea.getByRole("button", { name: "Remove bookmark" })).toBeVisible();
    await page.reload();
    await page.getByRole("button", { name: "Bookmarked ideas" }).click();
    await expect(page.getByRole("article")).toHaveCount(1);
    await idea.getByRole("link", { name: "Plan a Hangout" }).click();
    const hangout = page.getByRole("dialog", { name: "Host a hangout" });
    await expect(hangout.getByRole("textbox", { name: "Title" })).toHaveValue("Coffee and a campus catch-up");
    await page.goBack();
    await idea.getByRole("button", { name: "Share in Chats" }).click();
    await page.getByRole("dialog", { name: "Share into a chat" }).getByRole("link", { name: "Meera Nair" }).click();
    await expect(page.getByRole("textbox", { name: "Message", exact: true })).toHaveValue(/^Coffee and a campus catch-up/);
    await expect(page.getByRole("listitem").filter({ hasText: /Coffee and a campus catch-up/ })).toHaveCount(0);

    await page.getByRole("button", { name: "Notifications", exact: true }).click();
    await page.getByRole("link", { name: "Open notification centre" }).click();
    const messages = page.getByRole("checkbox", { name: "Messages", exact: true });
    await expect(messages).toBeChecked();
    await messages.click();
    await expect(messages).not.toBeChecked();
    await page.reload();
    await expect(messages).not.toBeChecked();
    await page.screenshot({ path: shots + "/notifications-1440x900-dark.png" });
    await messages.click();
    await expect(messages).toBeChecked();
    const mark = page.getByRole("button", { name: "Mark read", exact: true }).first();
    if (await mark.count()) await mark.click();
  } finally {
    await author.close();
  }
});
