import { expect, test, type Page } from "./fixtures/afterclass";

async function login(page: Page, handle: string, path = "/profile") {
  const response = await page.request.post("/api/v1/auth/login", {
    data: { email: handle + "@demo.afterclass.example", password: "AfterClass@2026" },
  });
  expect(response.ok()).toBeTruthy();
  await page.goto(path);
}

const shots = "playwright-report/phase-2m";
for (const [width, height] of [[360, 800], [390, 844], [430, 932], [768, 1024], [1440, 900]]) {
  test(`rich Discovery profile at ${width}x${height} in both themes`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await login(page, "ananya.ece", "/discover");
    const details = page.getByText("Profile details", { exact: true });
    await details.click();
    const poll = page.locator(".rich-poll");
    await expect(poll).toBeVisible();
    await poll.getByRole("radio").first().check();
    await expect(page.getByRole("button", { name: "Like poll response" })).toBeVisible();
    for (const theme of ["dark", "light"]) {
      if (theme === "light") await page.getByRole("button", { name: "Switch to light theme" }).click();
      await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
      await expect(page.getByRole("button", { name: "Like", exact: true })).toBeInViewport({ ratio: 1 });
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
      await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
      await page.screenshot({ path: `${shots}/discovery-${width}x${height}-${theme}.png`, animations: "disabled" });
      if (width === 390 || width === 1440) {
        await poll.evaluate(element => element.scrollIntoView({ block: "center", behavior: "instant" }));
        await page.screenshot({ path: `${shots}/poll-${width}x${height}-${theme}.png`, animations: "disabled" });
      }
    }
  });
}

test("profile editor saves ordered prompts, captions and a poll", async ({ page }) => {
  await login(page, "diya.mba");
  await page.getByLabel("Photo caption").fill("After the campus film screening");
  await page.getByRole("button", { name: "Save photo story" }).click();
  await expect(page.getByText("Photo story saved.")).toBeVisible();

  await page.getByRole("button", { name: "Edit profile" }).click();
  const editor = page.getByRole("dialog");
  await editor.getByText("Personality prompts", { exact: true }).click();
  const selects = editor.getByRole("combobox", { name: "Question", exact: true });
  await selects.first().selectOption("My ideal Sunday…");
  await editor.getByRole("textbox", { name: "Answer", exact: true }).first().fill("Read one chapter outdoors, then play badminton.");
  await editor.getByRole("button", { name: "Move prompt 1 later", exact: true }).click();
  await editor.getByRole("button", { name: "Save profile", exact: true }).click();
  await expect(editor).toBeHidden();

  await page.getByRole("button", { name: "Edit poll" }).click();
  await page.getByLabel("Poll question").fill("Pick a campus plan");
  await page.getByLabel("Answer 1").fill("Walk around the lawn");
  await page.getByLabel("Answer 2").fill("Try a new café");
  await page.getByLabel("Answer 3").fill("Board games");
  await page.getByRole("button", { name: "Save poll" }).click();
  await expect(page.getByRole("heading", { name: "Pick a campus plan" })).toBeVisible();
  await page.getByRole("button", { name: "Preview", exact: true }).click();
  const preview = page.getByRole("dialog");
  await expect(preview.getByText("After the campus film screening")).toBeVisible();
  await expect(preview.getByRole("radio", { name: "Try a new café" })).toBeVisible();
  await expect(preview.locator(".rich-story--written").nth(1).getByText("My ideal Sunday…")).toBeVisible();
});

test("denied and unsupported microphone paths keep profile editing available", async ({ page }) => {
  await page.addInitScript(() => {
    navigator.mediaDevices.getUserMedia = async () => { throw new DOMException("Denied", "NotAllowedError"); };
  });
  await login(page, "rohan.ai");
  await page.getByRole("button", { name: "Record voice prompt" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Microphone permission was denied" })).toBeVisible();
  await page.addInitScript(() => Object.defineProperty(window, "AudioWorkletNode", { value: undefined }));
  await page.reload();
  await expect(page.getByText("Microphone recording is unavailable in this browser.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Edit profile" })).toBeEnabled();
});

test.describe("simulated microphone", () => {
  test("records, previews, publishes, restores from media error, adjusts playback and deletes", async ({ page }) => {
    await page.addInitScript(() => {
      navigator.mediaDevices.getUserMedia = async () => {
        const context = new AudioContext();
        const destination = context.createMediaStreamDestination();
        const oscillator = context.createOscillator();
        oscillator.connect(destination);
        oscillator.start();
        await context.resume();
        return destination.stream;
      };
    });
    await login(page, "kabir.biotech");
    await page.getByRole("button", { name: "Record voice prompt" }).click();
    await expect(page.getByRole("status").filter({ hasText: "AfterClass stops automatically" })).toBeVisible();
    await page.getByRole("button", { name: "Stop recording" }).click();
    const preview = page.locator('audio[aria-label="Recording preview"]');
    await expect(preview).toBeVisible();
    await expect.poll(() => preview.evaluate((audio: HTMLAudioElement) => audio.duration)).toBeGreaterThan(0);
    await page.getByRole("button", { name: "Publish recording" }).click();
    await expect(page.getByText("Voice prompt published.")).toBeVisible();

    let requests = 0;
    await page.route("**/uploads/voice/*", route => {
      requests++;
      return requests === 1 ? route.abort() : route.continue();
    });
    expect(requests).toBe(0);
    await page.getByRole("button", { name: "Load voice prompt" }).click();
    await expect(page.getByText("Audio could not load.", { exact: false })).toBeVisible();
    await page.getByRole("button", { name: "Retry audio" }).click();
    const player = page.locator('audio[aria-label="Voice prompt"]');
    await expect.poll(() => player.evaluate((audio: HTMLAudioElement) => audio.readyState)).toBeGreaterThan(0);
    expect(await player.evaluate((audio: HTMLAudioElement) => audio.paused && !audio.autoplay)).toBeTruthy();
    await page.getByLabel("Playback speed").selectOption("1.5");
    await expect.poll(() => player.evaluate((audio: HTMLAudioElement) => audio.playbackRate)).toBe(1.5);
    await page.getByRole("button", { name: "Delete voice prompt" }).click();
    await expect(page.getByText("Voice prompt removed.")).toBeVisible();
    await expect(player).toHaveCount(0);
  });
});
