import { expect, test, type Page } from "./fixtures/afterclass";

const layouts = [
  { width: 360, height: 800 },
  { width: 390, height: 844 },
  { width: 430, height: 932 },
  { width: 1440, height: 900 },
];

for (const viewport of layouts) {
  const size = `${viewport.width}x${viewport.height}`;
  test(`Landing and account form at ${size} in both themes`, async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (error) => errors.push(error.message));
    page.on("console", (message) => {
      if (message.type() === "error") errors.push(message.text());
    });
    await page.setViewportSize(viewport);
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto("/");
    await expect(page).toHaveTitle(/AfterClass.*Something more than attendance/);
    await expect(page.locator('head meta[name="description"]')).toHaveAttribute("content", /18 and above/);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await expect(page.locator(".landing-preview-stage")).toHaveCSS("animation-name", "none");
    await expect.poll(() => page.locator(".landing-preview img").evaluateAll((images) =>
      images.every((image) => (image as HTMLImageElement).naturalWidth > 0)
    )).toBe(true);
    const cta = page.getByRole("button", { name: "Create an account", exact: true });
    await expect(cta).toBeInViewport({ ratio: 1 });
    await expect(page.getByRole("button", { name: "Sign in", exact: true })).toBeInViewport({ ratio: 1 });

    for (const theme of ["dark", "light"]) {
      const light = theme === "light";
      if (light) await page.getByRole("button", { name: "Switch to light theme" }).click();
      await expect(page.locator(".landing")).toHaveCSS("background-color", light ? "rgb(250, 246, 242)" : "rgb(16, 14, 23)");
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(viewport.width);
      await page.screenshot({ path: `playwright-report/phase-2l/landing-${size}-${theme}.png`, animations: "disabled" });

      if (size === "1440x900" && !light) {
        await page.screenshot({ path: "playwright-report/phase-2l/landing-desktop-full-dark.png", fullPage: true, animations: "disabled" });
      }
      await cta.focus();
      await page.keyboard.press("Enter");
      const dialog = page.getByRole("dialog", { name: "Join AfterClass." });
      await expect(dialog).toBeVisible();
      await expect(dialog.getByText(/current university students aged 18/i)).toBeVisible();
      await expect(dialog.getByRole("checkbox")).not.toBeChecked();
      const bounds = (await dialog.boundingBox())!;
      expect(bounds.x).toBeGreaterThanOrEqual(0);
      expect(bounds.x + bounds.width).toBeLessThanOrEqual(viewport.width);
      expect(bounds.y + bounds.height).toBeLessThanOrEqual(viewport.height);
      await dialog.getByRole("button", { name: "Continue to verification" }).scrollIntoViewIfNeeded();
      await expect(dialog.getByRole("button", { name: "Continue to verification" })).toBeInViewport();
      if (size === "390x844" && light) {
        await dialog.evaluate((element) => { element.scrollTop = 0; });
        await page.screenshot({ path: "playwright-report/phase-2l/landing-390x844-registration-light.png" });
      }
      await page.keyboard.press("Escape");
      await expect(dialog).toBeHidden();
      await expect(cta).toBeFocused();
    }

    await page.reload();
    await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
    const policyNav = page.getByRole("navigation", { name: "Privacy and community" });
    for (const [link, hash] of [["Privacy", "privacy"], ["Safety", "safety"], ["Community guidelines", "community"]]) {
      await policyNav.getByRole("link", { name: link, exact: true }).click();
      await expect(page).toHaveURL(new RegExp(`#${hash}$`));
      await expect(page.locator(`#${hash}`)).toBeInViewport();
    }
    expect(errors).toEqual([]);
  });
}

async function openLogin(page: Page) {
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  return page.getByRole("dialog", { name: "Welcome back." });
}

async function signOut(page: Page) {
  await page.getByRole("button", { name: "Save and sign out", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(/Something more/);
}

test("register, verify, sign in and recover a password against the local API", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  const account = `landing.${crypto.randomUUID().replaceAll("-", "").slice(0, 10)}`;
  const email = `${account}@srmist.edu.in`;
  const password = crypto.randomUUID();
  const newPassword = crypto.randomUUID();
  await page.goto("/");
  await page.getByRole("button", { name: "Create an account", exact: true }).click();
  const registration = page.getByRole("dialog", { name: "Join AfterClass." });
  await registration.getByLabel("Campus", { exact: true }).selectOption("srm-ktr");
  await registration.getByLabel("Institutional email").fill(email);
  await registration.getByLabel("Display name").fill("Fictional Landing Tester");
  await expect(registration.getByLabel(/handle|username/i)).toHaveCount(0);
  await registration.getByLabel("Department").fill("Computer Science");
  await registration.getByLabel("Graduation year").fill("2027");
  await registration.getByLabel("Date of birth").fill("2003-01-10");
  await registration.getByLabel("Password (8+ characters)", { exact: true }).fill(password);
  await registration.getByRole("button", { name: "Continue to verification" }).click();
  await expect(registration.getByText("Confirm that you are 18 or older and a current student.")).toBeVisible();
  await registration.getByRole("checkbox").check();
  await registration.getByRole("button", { name: "Continue to verification" }).click();

  const verification = page.getByRole("dialog", { name: "Verify your campus email." });
  await expect(verification.getByText(/No email is sent/)).toBeVisible();
  await verification.getByRole("button", { name: "Open local outbox" }).click();
  await verification.getByRole("button", { name: "Use this code" }).click();
  await expect(verification.getByLabel("Six-digit code")).toHaveValue(/^\d{6}$/);
  await verification.getByRole("button", { name: "Verify and enter AfterClass" }).click();
  await expect(page).toHaveURL(/\/onboarding$/);

  await page.setViewportSize({ width: 1440, height: 900 });
  await signOut(page);
  let login = await openLogin(page);
  await login.getByLabel("Institutional email").fill(email);
  await login.getByLabel("Password", { exact: true }).fill(password);
  await login.getByRole("button", { name: "Sign in to AfterClass" }).click();
  await expect(page).toHaveURL(/\/onboarding$/);

  await signOut(page);
  login = await openLogin(page);
  await login.getByLabel("Institutional email").fill(email);
  await login.getByRole("button", { name: "Forgot password?" }).click();
  await page.getByRole("button", { name: "Request reset code" }).click();
  const reset = page.getByRole("dialog", { name: "Reset your password." });
  await reset.getByRole("button", { name: "Open local outbox" }).click();
  await reset.getByRole("button", { name: "Use this code" }).click();
  await reset.getByLabel("New password").fill(newPassword);
  await reset.getByRole("button", { name: "Save new password" }).click();
  await expect(page.getByRole("status")).toHaveText("Password updated. Sign in with your new password.");
  await page.getByLabel("Password", { exact: true }).fill(newPassword);
  await page.getByRole("button", { name: "Sign in to AfterClass" }).click();
  await expect(page).toHaveURL(/\/onboarding$/);

  // Complete the new-account path, visit the core mobile destinations, and
  // prove the same verified credentials work after a real sign-out.
  await page.setViewportSize({ width: 390, height: 844 });
  for (let step = 1; step <= 6; step++) {
    if (step === 1) await page.getByLabel("I am 18 or older and a current student.").check();
    const action = step === 5 ? "Add these later" : "Continue";
    await page.getByRole("button", { name: action, exact: true }).click();
    await expect(page.getByText(`Step ${step + 1} of 7`)).toBeVisible();
  }
  await page.getByRole("button", { name: "Enter Discovery", exact: true }).click();
  await expect(page).toHaveURL(/\/discover$/);
  await expect(page.getByRole("heading", { name: "Discover", exact: true })).toBeVisible();

  const mobileNavigation = page.locator(".ac-bottom-nav");
  await mobileNavigation.getByRole("link", { name: "Profile", exact: true }).click();
  await expect(page).toHaveURL(/\/profile$/);
  await expect(page.getByRole("heading", { name: "Your profile", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Edit profile", exact: true }).click();
  await page.getByLabel("Bio", { exact: true }).fill("A fictional mobile onboarding regression profile.");
  await page.getByRole("button", { name: "Save profile", exact: true }).click();
  await expect(page.locator("p").getByText("A fictional mobile onboarding regression profile.")).toBeVisible();

  await page.reload();
  await expect(page).toHaveURL(/\/profile$/);
  await expect(page.getByRole("heading", { name: "Your profile", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Privacy & safety", exact: true }).click();
  await page.getByRole("button", { name: "Sign out", exact: true }).click();
  await page.getByRole("dialog", { name: "Sign out?" }).getByRole("button", { name: "Sign out", exact: true }).click();
  await expect(page).toHaveURL(/\/$/);

  login = await openLogin(page);
  await login.getByLabel("Institutional email").fill(email);
  await login.getByLabel("Password", { exact: true }).fill(newPassword);
  await login.getByRole("button", { name: "Sign in to AfterClass" }).click();
  await expect(page).toHaveURL(/\/discover$/);
  await page.reload();
  await expect(page).toHaveURL(/\/discover$/);
  await expect(page.getByRole("heading", { name: "Discover", exact: true })).toBeVisible();
});
