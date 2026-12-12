import { expect, test, type Page } from "./fixtures/afterclass";

const shots = "playwright-report/phase-2j";
const sizes = [[360, 800], [390, 844], [430, 932], [1440, 900]];
test.use({ actionTimeout: 8000 });

async function login(page: Page, handle: string) {
  const response = await page.request.post("/api/v1/auth/login", {
    data: { email: handle + "@demo.afterclass.example", password: "AfterClass@2026" },
  });
  expect(response.status()).toBe(200);
}

test("profile editing, photo controls, private preview and privacy settings persist", async ({ page, browser }) => {
  test.setTimeout(60_000);
  await login(page, "rohan.ai");
  await page.goto("/profile");
  await expect(page.getByRole("heading", { name: "Your profile" })).toBeVisible();
  const photo = page.getByRole("img", { name: "Profile photo 1", exact: true });
  await expect.poll(() => photo.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(0);
  const sample = await photo.screenshot();
  const upload = { name: "local-test.png", mimeType: "image/png", buffer: sample };
  await page.getByLabel("Add photo", { exact: true }).setInputFiles(upload);
  await expect(page.getByRole("status").filter({ hasText: "Photo added." })).toBeVisible();
  const second = page.getByRole("img", { name: "Profile photo 2", exact: true });
  const oldUrl = (await second.getAttribute("src"))!;
  await page.getByLabel("Replace photo", { exact: true }).setInputFiles(upload);
  await expect(page.getByRole("status").filter({ hasText: "Photo replaced." })).toBeVisible();
  const url = (await second.getAttribute("src"))!;
  expect(url).not.toBe(oldUrl);
  expect((await page.request.get(oldUrl)).status()).toBe(404);
  await page.getByRole("button", { name: "Move earlier" }).click();
  await expect(photo).toHaveAttribute("src", url);
  await page.getByRole("button", { name: "Remove photo" }).click();
  await page.getByRole("button", { name: "Confirm photo removal" }).click();
  await expect(page.getByText("Photo removed.", { exact: true })).toBeVisible();
  expect((await page.request.get(url)).status()).toBe(404);

  await page.getByRole("button", { name: "Edit profile" }).click();
  const editor = page.getByRole("dialog", { name: "Edit profile" });
  await editor.getByRole("textbox", { name: "Bio", exact: true }).fill("Finding the best chai and live music on campus.");
  await editor.getByRole("button", { name: "Save profile" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Profile saved." })).toBeVisible();
  await page.reload();
  await expect(page.getByText("Finding the best chai and live music on campus.")).toBeVisible();
  const coverUrl = (await photo.getAttribute("src"))!;
  const preview = page.getByRole("button", { name: "Preview", exact: true });
  await preview.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("dialog", { name: "Public profile preview" })).toBeVisible();
  await expect(page.getByRole("dialog").getByText(/@srmist\.edu\.in/)).toHaveCount(0);
  await page.keyboard.press("Escape");
  await expect(preview).toBeFocused();

  for (const [width, height] of sizes) {
    await page.setViewportSize({ width, height });
    for (const theme of ["dark", "light"]) {
      if (theme === "light") await page.getByRole("button", { name: "Switch to light theme" }).click();
      await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
      for (const view of ["Profile", "Privacy & safety"]) {
        await page.getByRole("button", { name: view, exact: true }).click();
        expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
        await page.evaluate(() => window.scrollTo(0, 0));
        await page.screenshot({ path: shots + "/" + (view === "Profile" ? "profile" : "privacy") + "-" + width + "x" + height + "-" + theme + ".png" });
      }
    }
    await page.getByRole("button", { name: "Switch to dark theme" }).click();
  }

  const pause = page.getByRole("checkbox", { name: /^Pause Discovery/ });
  await pause.click();
  await expect(page.getByText("Privacy preference saved.", { exact: true })).toBeVisible();
  await expect(pause).toBeChecked();
  await page.reload();
  await page.getByRole("button", { name: "Privacy & safety", exact: true }).click();
  await expect(pause).toBeChecked();
  const peer = await browser.newContext();
  try {
    const viewer = await peer.newPage();
    expect((await viewer.request.get(coverUrl)).status()).toBe(401);
    await login(viewer, "ananya.ece");
    expect((await viewer.request.get(coverUrl)).status()).toBe(404);
    await pause.click();
    await expect(page.getByText("Privacy preference saved.", { exact: true })).toBeVisible();
    await expect(pause).not.toBeChecked();
    expect((await viewer.request.get(coverUrl)).status()).toBe(200);
  } finally {
    await peer.close();
  }

  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download profile data" }).click();
  expect((await download).suggestedFilename()).toBe("afterclass-profile-export.json");
  await page.getByRole("button", { name: "Delete account", exact: true }).click();
  await expect(page.getByRole("dialog", { name: "Delete your account?" })).toBeVisible();
  await page.keyboard.press("Escape");

  await page.getByRole("button", { name: "Profile", exact: true }).click();
  await page.getByLabel("Verification photo", { exact: true }).setInputFiles(upload);
  await expect(page.getByText("Pending review", { exact: true })).toBeVisible();
  const evidence = page.getByRole("img", { name: "Your pending verification photo" });
  await expect.poll(() => evidence.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(0);
  const evidenceUrl = (await evidence.getAttribute("src"))!;
  const moderation = await browser.newContext();
  try {
    const moderator = await moderation.newPage();
    await login(moderator, "aarav.cse");
    await moderator.goto("/admin");
    const queue = moderator.getByRole("heading", { name: "Photo verification queue" }).locator("..");
    await expect(queue.getByText("Private pose photo")).toBeVisible();
    await queue.getByRole("combobox", { name: "Decision" }).selectOption("approved");
    await queue.getByRole("button", { name: "Save decision" }).click();
    await expect(queue.getByText("Review saved.")).toBeVisible();
    expect((await moderator.request.get(evidenceUrl)).status()).toBe(404);
  } finally {
    await moderation.close();
  }
  await page.reload();
  await expect(page.getByText("Photo checked by campus moderation")).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("button", { name: "Privacy & safety", exact: true }).click();
  await page.getByRole("button", { name: "Sign out", exact: true }).click();
  const signout = page.getByRole("dialog", { name: "Sign out?" });
  await expect(signout.getByText("You will need to sign in again to use AfterClass.")).toBeVisible();
  await signout.getByRole("button", { name: "Stay signed in" }).click();
  await expect(signout).toBeHidden();
  await page.getByRole("button", { name: "Sign out", exact: true }).click();
  await page.getByRole("dialog", { name: "Sign out?" }).getByRole("button", { name: "Sign out", exact: true }).click();
  await expect(page.getByRole("button", { name: "Sign in", exact: true })).toBeVisible();
  const session = await page.request.get("/api/v1/auth/session");
  expect((await session.json()).access_token).toBeNull();
  expect((await page.request.get(coverUrl)).status()).toBe(401);
});

test("a transient API interruption retains the authenticated account and recovers on retry", async ({ page }) => {
  await login(page, "rohan.ai");
  await page.goto("/profile");
  await expect(page.getByRole("heading", { name: "Your profile", exact: true })).toBeVisible();
  await page.route("**/api/v1/profile/me", async (route) => {
    if (route.request().method() === "PUT") await route.abort("failed");
    else await route.continue();
  });
  await page.getByRole("button", { name: "Privacy & safety", exact: true }).click();
  await page.getByLabel("Pause Discovery").click();
  await expect(page.getByRole("status").filter({ hasText: /session has not been cleared/i })).toBeVisible();
  await expect(page).toHaveURL(/\/profile\?section=privacy$/);
  await page.unroute("**/api/v1/profile/me");
  await page.getByRole("status").filter({ hasText: /session has not been cleared/i })
    .getByRole("button", { name: "Retry" }).click();
  await expect(page.getByRole("heading", { name: "Your profile", exact: true })).toBeVisible();
  await expect(page.getByRole("status").filter({ hasText: /session has not been cleared/i })).toHaveCount(0);
});
