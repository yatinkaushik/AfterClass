import { expect, test } from "./fixtures/afterclass";

const sizes = [[320, 568], [360, 800], [390, 844], [430, 932], [768, 1024], [1024, 768], [1440, 900]];
const shots = "playwright-report/phase-2m9/release-matrix";
const routes = [
  ["/discover", "Discover"], ["/likes", "Likes"], ["/secret-crush", "Secret Crush"],
  ["/blind-match", "Blind Match"], ["/chat", "Chats"], ["/activities", "Campus Hangouts"],
  ["/weekly-pick", "Weekly Pick"], ["/daily-question", "Daily Question"], ["/date-ideas", "Campus Date Ideas"],
  ["/notifications", "Notifications"], ["/profile", "Your profile"],
  ["/profile?section=privacy", "Your profile"], ["/admin", "Campus Moderation & Admin"],
  ["/campus", "Campus Hub"], ["/double-dates", "Double Dates"], ["/moments", "Campus Moments"],
  ["/music", "Music after class"], ["/date-experiences", "Date experiences"],
];

test("release screens fit phones, tablet and desktop in both themes", async ({ page }) => {
  test.setTimeout(150_000);

  await page.goto("/");
  const signIn = page.getByRole("button", { name: "Sign in", exact: true });
  await expect(signIn).toBeVisible();
  for (const [width, height] of sizes) {
    await page.setViewportSize({ width, height });
    for (const theme of ["dark", "light"]) {
      if ((await page.locator("html").getAttribute("data-theme")) !== theme) {
        await page.getByRole("button", { name: "Switch to " + theme + " theme" }).click();
      }
      await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
    }
  }
  await page.setViewportSize({ width: 320, height: 568 });
  let releaseAccountForm = () => {};
  const delayedAccountForm = new Promise<void>((resolve) => { releaseAccountForm = resolve; });
  await page.route("**/assets/LandingAuthDialog-*.js", async (route) => {
    await delayedAccountForm;
    await route.continue();
  }, { times: 1 });
  await signIn.focus();
  await page.keyboard.press("Enter");
  try {
    await expect(page.getByRole("status")).toHaveText("Opening account form…");
  } finally {
    releaseAccountForm();
  }
  const auth = page.getByRole("dialog", { name: "Welcome back." });
  await expect(auth).toBeVisible();
  await expect(auth.getByRole("button", { name: "Sign in to AfterClass" })).toBeEnabled();
  expect(await auth.evaluate((element) => element.getBoundingClientRect().height)).toBeLessThan(568);
  await page.keyboard.press("Escape");
  await expect(signIn).toBeFocused();

  expect((await page.request.post("/api/v1/auth/dev-demo/aarav.cse")).status()).toBe(200);
  for (const [route, heading] of routes) {
    await test.step(heading, async () => {
      await page.goto(route);
      await expect(page.getByRole("heading", { name: heading, exact: true })).toBeVisible();
      for (const [width, height] of sizes) {
        await page.setViewportSize({ width, height });
        for (const theme of ["dark", "light"]) {
          if ((await page.locator("html").getAttribute("data-theme")) !== theme) {
            await page.getByRole("button", { name: "Switch to " + theme + " theme" }).click();
          }
          await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
          expect(await page.evaluate(() => document.documentElement.scrollWidth), heading + " at " + width).toBe(width);
          if (route === "/daily-question") {
            const sharing = page.getByRole("checkbox", { name: /Share with eligible students/ });
            expect((await sharing.boundingBox())!.width).toBeLessThan(32);
          }
          if ((width === 390 && theme === "dark") || (width === 1440 && theme === "light")) {
            await page.evaluate(() => window.scrollTo(0, 0));
            const filename = route.includes("section=privacy") ? "/privacy" : route;
            await page.screenshot({ path: shots + filename + "-" + width + "-" + theme + ".png", animations: "disabled" });
          }
        }
      }
    });
  }

  await page.goto("/profile");
  await page.getByRole("button", { name: "Privacy & safety", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Discovery visibility" })).toBeVisible();
  await page.getByRole("link", { name: "Notification preferences" }).click();
  await expect(page.getByRole("heading", { name: "Notifications", exact: true })).toBeVisible();
  await page.goBack();
  await expect(page.getByRole("heading", { name: "Discovery visibility" })).toBeVisible();
  await page.goForward();
  await expect(page.getByRole("heading", { name: "Notifications", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Notifications", exact: true })).toHaveCount(0);
  await page.getByRole("link", { name: "Profile", exact: true }).click();
  const centre = page.getByRole("link", { name: "Open notification centre" });
  await centre.focus();
  await expect(centre).toBeFocused();
  await centre.press("Enter");
  await expect(page.getByRole("heading", { name: "Notifications", exact: true })).toBeVisible();

  await page.goto("/chat");
  await page.getByRole("link", { name: /Meera Nair/ }).click();
  const input = page.getByRole("textbox", { name: "Message", exact: true });
  for (const [width,height] of sizes) {
    await page.setViewportSize({ width, height });
    await expect(input).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
  }
  await page.setViewportSize({ width: 390, height: 530 });
  await input.focus();
  await expect(input).toBeInViewport();
});

test("signed-in navigation preserves keyboard focus and fits tablet shortcuts", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  expect((await page.request.post("/api/v1/auth/dev-demo/aarav.cse")).status()).toBe(200);
  await page.goto("/discover");
  const main = page.getByRole("main");
  await expect(main.getByRole("heading", { name: "Discover", exact: true })).toBeVisible();
  await page.keyboard.press("Tab");
  const skip = page.getByRole("link", { name: "Skip to content" });
  await expect(skip).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(main).toBeFocused();

  const shortcuts = main.getByRole("navigation", { name: "Campus experiences" });
  const extras = shortcuts.getByText("Campus extras", { exact: true });
  await extras.focus();
  await page.keyboard.press("Enter");
  const music = shortcuts.getByRole("link", { name: "Music after class" });
  await expect(music).toBeVisible();
  const menu = shortcuts.locator(".discovery-extras-menu");
  const bounds = (await menu.boundingBox())!;
  expect(bounds.x).toBeGreaterThanOrEqual(0);
  expect(bounds.x + bounds.width).toBeLessThanOrEqual(360);
  await music.focus();
  await page.keyboard.press("Escape");
  await expect(music).toBeHidden();
  await expect(extras).toBeFocused();
  await page.keyboard.press("Enter");
  await music.focus();
  await page.keyboard.press("Enter");
  await expect(main.getByRole("heading", { name: "Music after class" })).toBeVisible();
  await expect(main).toBeFocused();
  await expect(page).toHaveTitle("Music after class · AfterClass");

  await page.setViewportSize({ width: 768, height: 1024 });
  const navigation = page.getByRole("navigation", { name: "Main navigation" });
  await expect(navigation.getByRole("link")).toHaveCount(5);
  const position = (await navigation.boundingBox())!;
  expect(position.y + position.height).toBe(1024);
});
