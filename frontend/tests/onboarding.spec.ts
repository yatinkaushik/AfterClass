import { expect, test, type Page } from "./fixtures/afterclass";

const titles = [
  "Welcome, Casey Student.",
  "Start with you.",
  "Who would you like to meet?",
  "Put a face to the name.",
  "Give them something to ask about.",
  "Make yourself comfortable.",
  "Here’s how you’ll show up.",
];

async function registerStudent(page: Page, verifyAge = false) {
  const handle = `onboard.${crypto.randomUUID().replaceAll("-", "").slice(0, 10)}`;
  const email = `${handle}@srmist.edu.in`;
  const password = crypto.randomUUID();
  await page.goto("/");
  await page.getByRole("button", { name: "Create an account", exact: true }).click();
  const form = page.getByRole("dialog", { name: "Join AfterClass." });
  await form.getByLabel("Campus", { exact: true }).selectOption("srm-ktr");
  await form.getByLabel("Institutional email").fill(email);
  await form.getByLabel("Display name").fill("Casey Student");
  await expect(form.getByLabel(/handle|username/i)).toHaveCount(0);
  await form.getByLabel("Department").fill("Computer Science");
  await form.getByLabel("Graduation year").fill("2027");
  await form.getByLabel("Date of birth").fill(verifyAge ? new Date().toISOString().slice(0, 10) : "2004-04-22");
  await form.getByLabel("Gender").selectOption("man");
  await form.getByLabel("Password (8+ characters)").fill(password);
  await form.getByRole("checkbox").check();
  await form.getByRole("button", { name: "Continue to verification" }).click();
  if (verifyAge) {
    await expect(form.getByRole("alert")).toHaveText("You must be at least 18 years old to join AfterClass.");
    await form.getByLabel("Date of birth").fill("2004-04-22");
    await form.getByRole("button", { name: "Continue to verification" }).click();
  }
  const code = page.getByRole("dialog", { name: "Verify your campus email." });
  await code.getByRole("button", { name: "Open local outbox" }).click();
  await code.getByRole("button", { name: "Use this code" }).click();
  await code.getByRole("button", { name: "Verify and enter AfterClass" }).click();
  await expect(page).toHaveURL(/\/onboarding$/);
  await expectStep(page, 1);
  const token = (await (await page.request.get("/api/v1/auth/session")).json()).access_token;
  const me = await page.request.get("/api/v1/profile/me", { headers: { Authorization: "Bearer " + token } });
  expect((await me.json()).handle).toBeUndefined();
  return { id: (await me.json()).user_id, email, password };
}

async function expectStep(page: Page, step: number) {
  await expect(page.getByRole("heading", { level: 1, name: titles[step - 1] })).toBeVisible();
  await expect(page.getByRole("progressbar", { name: new RegExp(`^Step ${step} of 7`) })).toBeVisible();
}

async function advance(page: Page, step: number) {
  await page.getByRole("button", { name: "Continue", exact: true }).click();
  await expectStep(page, step);
}

test("registration, draft resume, photos, optional fields and Discovery eligibility", async ({ page, browser }) => {
  test.setTimeout(60_000);
  await page.setViewportSize({ width: 390, height: 844 });
  const account = await registerStudent(page, true);
  await page.screenshot({ path: "playwright-report/round2/onboarding.png" });

  const observer = await browser.newContext();
  try {
    const auth = await observer.request.post("/api/v1/auth/dev-demo/ananya.ece");
    expect(auth.ok()).toBe(true);
    const observerHeaders = { Authorization: `Bearer ${(await auth.json()).access_token}` };
    async function observerFeed() {
      const response = await observer.request.get("/api/v1/discovery/feed?limit=50", { headers: observerHeaders });
      expect(response.ok()).toBe(true);
      return response.json();
    }
    expect(await observerFeed()).not.toEqual(expect.arrayContaining([expect.objectContaining({ user_id: account.id })]));
    const lookup = await observer.request.get(`/api/v1/profile/card/${account.id}`, { headers: observerHeaders });
    expect(lookup.status()).toBe(404);

    await page.goto("/discover");
    await expect(page).toHaveURL(/\/onboarding$/);
    await page.getByRole("button", { name: "Continue", exact: true }).click();
    await expect(page.getByRole("alert")).toHaveText("Confirm you are 18 or older and a current student.");
    await expect(page.getByRole("checkbox")).toBeFocused();
    await page.getByRole("checkbox").check();
    await advance(page, 2);
    await expect(page.getByLabel("Date of birth")).toHaveValue("2004-04-22");
    await expect(page.getByLabel("Date of birth")).toHaveAttribute("readonly", "");
    await expect(page.getByLabel("Campus", { exact: true })).toHaveValue("SRM KTR");
    await page.getByLabel("Display name").fill(" ");
    await page.getByRole("button", { name: "Continue", exact: true }).click();
    await expect(page.getByLabel("Display name")).toHaveAccessibleDescription("Enter at least two characters.");
    await page.getByLabel("Display name").fill("Casey A.");
    await page.getByLabel("Department").fill("Design");
    await advance(page, 3);
    await page.reload();
    await expectStep(page, 3);
    expect(await page.evaluate(() => JSON.parse(localStorage.getItem("afterclass-auth")!).state)).toEqual({ theme: "dark" });
    const session = (await page.context().cookies()).find(({ name }) => name === "afterclass_session");
    expect(session).toMatchObject({ httpOnly: true, sameSite: "Strict" });
    await page.getByRole("button", { name: "Back", exact: true }).click();
    await expect(page.getByLabel("Display name")).toHaveValue("Casey A.");
    await expect(page.getByLabel("Department")).toHaveValue("Design");
    await advance(page, 3);
    await page.getByLabel("Minimum age").fill("17");
    await page.getByRole("button", { name: "Continue", exact: true }).click();
    await expect(page.getByLabel("Minimum age")).toHaveAccessibleDescription("Enter an age from 18 to 99.");
    await page.getByLabel("Minimum age").fill("21");
    await page.getByLabel("Maximum age").fill("25");
    await page.getByRole("radio", { name: /^Dating/ }).check();
    await page.getByRole("button", { name: "Save and sign out" }).click();
    await expect(page).toHaveURL(/\/$/);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(/Something more/);
    expect((await page.context().cookies()).some(({ name }) => name === "afterclass_session")).toBe(false);

    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    const login = page.getByRole("dialog", { name: "Welcome back." });
    await login.getByLabel("Institutional email").fill(account.email);
    await login.getByLabel("Password", { exact: true }).fill(account.password);
    await login.getByRole("button", { name: "Sign in to AfterClass" }).click();
    await expectStep(page, 3);
    await expect(page.getByLabel("Minimum age")).toHaveValue("21");
    await expect(page.getByLabel("Maximum age")).toHaveValue("25");
    await expect(page.getByRole("radio", { name: /^Dating/ })).toBeChecked();
    await advance(page, 4);

    const file = page.getByLabel("Choose a profile photo");
    const photos = page.getByRole("list", { name: "Profile photos" });
    const images = photos.getByRole("img", { name: /^Profile photo/ });
    await file.setInputFiles("public/manifest.webmanifest");
    await expect(page.getByRole("alert")).toContainText("Choose a valid still JPEG, PNG, or WebP image");
    await file.setInputFiles("public/portraits/aarav.webp");
    await expect(images).toHaveCount(1);
    const initialCover = await images.first().getAttribute("src");
    await file.setInputFiles("public/portraits/ananya.webp");
    await expect(images).toHaveCount(2);
    const secondPhoto = await images.last().getAttribute("src");
    await page.getByRole("button", { name: "Move photo 2 earlier" }).click();
    await expect(images.first()).toHaveAttribute("src", secondPhoto!);
    await page.screenshot({ path: "playwright-report/phase-2l/onboarding-390x844-photos-dark.png", fullPage: true, animations: "disabled" });
    await page.reload();
    await expectStep(page, 4);
    await expect(images.first()).toHaveAttribute("src", secondPhoto!);
    await page.getByRole("button", { name: "Remove photo 2" }).click();
    await expect(images).toHaveCount(1);
    await expect(photos.locator(`img[src="${initialCover}"]`)).toHaveCount(0);

    await advance(page, 5);
    const optionalMusic = page.getByText("Music preferences (optional)", { exact: true });
    await expect(page.getByLabel("Favourite artists")).toBeHidden();
    await optionalMusic.focus();
    await page.keyboard.press("Enter");
    await expect(page.getByLabel("Favourite artists")).toBeVisible();
    await page.keyboard.press("Enter");
    await advance(page, 6);
    await page.getByRole("checkbox", { name: /^Show my department/ }).uncheck();
    await page.getByRole("checkbox", { name: /^Show my graduation year/ }).uncheck();
    await advance(page, 7);
    const preview = page.getByRole("article", { name: "Discovery profile preview" });
    await expect(preview.getByRole("heading")).toHaveText(/^Casey A\., \d+/);
    await expect(preview).not.toContainText(/Design|2027/);
    await expect(page.getByRole("progressbar", { name: "Profile completeness" })).toHaveAttribute("value", "50");
    await page.screenshot({ path: "playwright-report/phase-2l/onboarding-390x844-preview-dark.png", fullPage: true, animations: "disabled" });
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.getByRole("button", { name: "Switch to light theme" }).click();
    await page.screenshot({ path: "playwright-report/phase-2l/onboarding-1440x900-preview-light.png", fullPage: true, animations: "disabled" });
    await page.getByRole("button", { name: "Edit privacy" }).click();
    await expectStep(page, 6);
    await advance(page, 7);
    await page.getByRole("button", { name: "Enter Discovery" }).click();
    await expect(page).toHaveURL(/\/discover$/);
    await expect(page.getByRole("heading", { name: "Discover", exact: true })).toBeVisible();
    const feed = await observerFeed();
    expect(feed).toEqual(expect.arrayContaining([expect.objectContaining({
      user_id: account.id, display_name: "Casey A.", department: null, graduation_year: null, bio: "",
    })]));
    const access = await page.request.get("/api/v1/auth/session");
    const ownFeed = await page.request.get("/api/v1/discovery/feed", {
      headers: { Authorization: `Bearer ${(await access.json()).access_token}` },
    });
    expect(ownFeed.ok()).toBe(true);
    const cards = await ownFeed.json();
    expect(cards.length).toBeGreaterThan(0);
    expect(cards.every((card: { age: number }) => card.age >= 21 && card.age <= 25)).toBe(true);
    await page.goto("/onboarding");
    await expect(page).toHaveURL(/\/discover$/);
    await page.getByRole("button", { name: "Sign out", exact: true }).click();
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await login.getByLabel("Institutional email").fill(account.email);
    await login.getByLabel("Password", { exact: true }).fill(account.password);
    await login.getByRole("button", { name: "Sign in to AfterClass" }).click();
    await expect(page.getByRole("heading", { name: "Discover", exact: true })).toBeVisible();

    await page.goto("/profile?section=privacy");
    const exported = page.waitForEvent("download");
    await page.getByRole("button", { name: "Download profile data" }).click();
    expect((await exported).suggestedFilename()).toBe("afterclass-profile-export.json");
    await page.getByRole("button", { name: "Delete account", exact: true }).click();
    await page.getByRole("dialog", { name: "Delete your account?" })
      .getByRole("button", { name: "Permanently delete account" }).click();
    await expect(page.getByRole("button", { name: "Sign in", exact: true })).toBeVisible();
    expect(await observerFeed()).not.toEqual(expect.arrayContaining([expect.objectContaining({ user_id: account.id })]));
  } finally {
    await observer.close();
  }
});

test("welcome uses both themes at every target viewport and respects reduced motion", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => { if (message.type() === "error") errors.push(message.text()); });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await registerStudent(page);
  for (const [width, height] of [[320, 568], [360, 800], [390, 844], [430, 932], [768, 1024], [1024, 768], [1440, 900]]) {
    await page.setViewportSize({ width, height });
    for (const theme of ["dark", "light"]) {
      if (theme === "light") await page.getByRole("button", { name: "Switch to light theme" }).click();
      await expect(page.locator(".onboarding")).toHaveCSS("background-color", theme === "light" ? "rgb(250, 246, 242)" : "rgb(16, 14, 23)");
      await expect(page.locator(".onboarding-step")).toHaveCSS("animation-name", "none");
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
      const next = page.getByRole("button", { name: "Continue", exact: true });
      await next.scrollIntoViewIfNeeded();
      await expect(next).toBeInViewport({ ratio: 1 });
      await page.screenshot({ path: `playwright-report/phase-2l/onboarding-${width}x${height}-${theme}.png`, animations: "disabled" });
    }
    await page.getByRole("button", { name: "Switch to dark theme" }).click();
  }
  expect(errors).toEqual([]);
});
