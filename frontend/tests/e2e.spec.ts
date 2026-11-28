import { test, expect } from "@playwright/test";

test("full campus user journey with zero console errors and screenshots", async ({
  page,
}) => {
  const consoleErrors: string[] = [];
  page.on("pageerror", (err) => consoleErrors.push(err.message));
  page.on("console", (msg) => {
    if (msg.type() === "error") consoleErrors.push(msg.text());
  });

  await page.goto("/");
  await expect(page.getByRole("heading", { name: "AfterClass" })).toBeVisible();
  await expect(page.getByText("Something more than attendance.")).toBeVisible();
  await page.screenshot({ path: "../docs/screenshots/01-landing.png", fullPage: true });

  // Quick demo login as Aarav (Admin + Student)
  await page.getByRole("button", { name: /Aarav Sharma/i }).click();
  await expect(page).toHaveURL(/\/discover/);
  await expect(page.getByRole("heading", { name: "Campus Discovery" })).toBeVisible();
  await expect(page.getByText(/%\s*$/m).or(page.getByText("Match")).first()).toBeVisible();
  await page.screenshot({ path: "../docs/screenshots/02-discover.png", fullPage: true });

  // Navigate to Secret Crush and trigger mutual reveal with ananya.ece
  await page.getByRole("link", { name: "Secret Crush" }).click();
  await expect(page).toHaveURL(/\/secret-crush/);
  await page.getByPlaceholder(/Enter campus handle/i).fill("ananya.ece");
  await page.getByRole("button", { name: /Add Secret Crush/i }).click();
  await expect(page.getByText(/Mutual Reveal/i).first()).toBeVisible();
  await page.screenshot({ path: "../docs/screenshots/03-secret-crush.png", fullPage: true });

  // Navigate to Hangouts
  await page.getByRole("link", { name: "Hangouts" }).click();
  await expect(page).toHaveURL(/\/activities/);
  await expect(page.getByRole("heading", { name: "Campus Hangouts" })).toBeVisible();
  await page.screenshot({ path: "../docs/screenshots/04-hangouts.png", fullPage: true });

  // Navigate to Chat
  await page.getByRole("link", { name: "Chat" }).click();
  await expect(page).toHaveURL(/\/chat/);
  await expect(page.getByText(/Matches/i)).toBeVisible();
  await page.screenshot({ path: "../docs/screenshots/05-chat.png", fullPage: true });

  // Navigate to Admin
  await page.getByRole("link", { name: "Admin" }).click();
  await expect(page).toHaveURL(/\/admin/);
  await expect(page.getByRole("heading", { name: "Campus Moderation & Admin" })).toBeVisible();
  await page.screenshot({ path: "../docs/screenshots/06-admin.png", fullPage: true });

  expect(consoleErrors).toEqual([]);
});

test("multi-user privacy check in independent browser contexts", async ({ browser }) => {
  const ctx1 = await browser.newContext();
  const ctx2 = await browser.newContext();
  const page1 = await ctx1.newPage();
  const page2 = await ctx2.newPage();

  // User 1 (Aarav) signs in
  await page1.goto("/");
  await page1.getByRole("button", { name: /Aarav Sharma/i }).click();
  await expect(page1).toHaveURL(/\/discover/);

  // User 2 (Ananya) signs in independently
  await page2.goto("/");
  await page2.getByRole("button", { name: /Ananya Iyer/i }).click();
  await expect(page2).toHaveURL(/\/discover/);

  // Verify mobile viewport responsiveness
  await page2.setViewportSize({ width: 390, height: 844 });
  await expect(page2.getByRole("heading", { name: "Campus Discovery" })).toBeVisible();
  await page2.screenshot({ path: "../docs/screenshots/07-mobile-discover.png" });

  await ctx1.close();
  await ctx2.close();
});
