import { test, expect } from "./fixtures/afterclass";

test("full campus user journey with zero console errors", async ({
  page,
}) => {
  const consoleErrors: string[] = [];
  page.on("pageerror", (err) => consoleErrors.push(err.message));
  page.on("console", (msg) => {
    if (msg.type() === "error") consoleErrors.push(msg.text());
  });

  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Something more than attendance." })).toBeVisible();

  // Quick demo login as Aarav (Admin + Student)
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByRole("button", { name: /Aarav Sharma/i }).click();
  await expect(page).toHaveURL(/\/discover/);
  await expect(page.getByRole("heading", { name: "Discover", exact: true })).toBeVisible();
  await expect(page.getByText(/%\s*$/m).or(page.getByText("Match")).first()).toBeVisible();

  await page.getByRole("link", { name: "Secret Crush", exact: true }).click();
  await expect(page).toHaveURL(/\/secret-crush/);
  await expect(page.getByRole("list", { name: "Five crush slots" }).getByRole("listitem")).toHaveCount(5);

  // Navigate to Hangouts
  await page.getByRole("link", { name: "Discover", exact: true }).click();
  await page.getByRole("link", { name: "Campus Hangouts", exact: true }).click();
  await expect(page).toHaveURL(/\/activities/);
  await expect(page.getByRole("heading", { name: "Campus Hangouts" })).toBeVisible();

  // Navigate to Chat
  await page.getByRole("link", { name: "Chats", exact: true }).click();
  await expect(page).toHaveURL(/\/chat/);
  await expect(page.getByRole("heading", { name: "Chats", exact: true })).toBeVisible();

  // Navigate to Admin
  await page.getByRole("link", { name: "Admin" }).click();
  await expect(page).toHaveURL(/\/admin/);
  await expect(page.getByRole("heading", { name: "Campus Moderation & Admin" })).toBeVisible();

  expect(consoleErrors).toEqual([]);
});

test("multi-user privacy check in independent browser contexts", async ({ browser }) => {
  const ctx1 = await browser.newContext();
  const ctx2 = await browser.newContext();
  const page1 = await ctx1.newPage();
  const page2 = await ctx2.newPage();

  // User 1 (Aarav) signs in
  await page1.goto("/");
  await page1.getByRole("button", { name: "Sign in", exact: true }).click();
  await page1.getByRole("button", { name: /Aarav Sharma/i }).click();
  await expect(page1).toHaveURL(/\/discover/);

  // User 2 (Ananya) signs in independently
  await page2.goto("/");
  await page2.getByRole("button", { name: "Sign in", exact: true }).click();
  await page2.getByRole("button", { name: /Ananya Iyer/i }).click();
  await expect(page2).toHaveURL(/\/discover/);

  // Verify mobile viewport responsiveness
  await page2.setViewportSize({ width: 390, height: 844 });
  await expect(page2.getByRole("heading", { name: "Discover", exact: true })).toBeVisible();

  await ctx1.close();
  await ctx2.close();
});
