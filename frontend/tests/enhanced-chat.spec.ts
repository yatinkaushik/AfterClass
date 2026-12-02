import { expect, test as base, type Browser, type Page } from "@playwright/test";
import { startWorker } from "./fixtures/worker.mjs";

const test = base.extend<{ origin: string }>({
  origin: async ({}, use) => {
    const worker = await startWorker();
    try { await use(worker.origin); } finally { await worker.close(); }
  },
});

async function open(browser: Browser, origin: string, handle: string, peer: string) {
  const page = await browser.newPage({ baseURL: origin, viewport: { width: 390, height: 844 } });
  const login = await page.request.post("/api/v1/auth/login", {
    data: { email: handle + "@demo.afterclass.example", password: "AfterClass@2026" },
  });
  expect(login.ok()).toBeTruthy();
  await page.goto("/chat");
  await page.getByRole("link", { name: new RegExp(peer) }).click();
  await expect(page.getByRole("heading", { name: peer, exact: true })).toBeVisible();
  await expect(page.getByText("Live updates connected")).toBeVisible();
  return page;
}

async function message(page: Page, content: string) {
  await page.getByRole("textbox", { name: "Message" }).fill(content);
  await page.getByRole("button", { name: "Send message", exact: true }).click();
}

async function options(page: Page, text: string) {
  await page.locator(".chat-message").filter({ has: page.getByText(text, { exact: true }) })
    .getByRole("button", { name: "Message actions" }).click();
}

test("Opening Moves, replies, reactions, editing and withdrawal synchronize between browsers", async ({ browser, origin }) => {
  test.setTimeout(90_000);
  const page = await open(browser, origin, "aarav.cse", "Meera Nair");
  const peer = await open(browser, origin, "meera.arch", "Aarav Sharma");
  const ownThread = page.getByRole("region", { name: "Conversation with Meera Nair" });
  const peerThread = peer.getByRole("region", { name: "Conversation with Aarav Sharma" });
  try {
    await ownThread.getByText("Opening Moves and Match Note", { exact: true }).click();
    await expect(page.getByText("I may reply after studio", { exact: false })).toBeVisible();
    await page.getByRole("button", { name: "What's a song you never skip?", exact: true }).click();
    const original = "Fictional soundcheck at the campus amphitheatre";
    const updated = "Fictional playlist from the courtyard concert";
    await message(page, original);
    await expect(peerThread.getByText(original, { exact: true })).toBeVisible();
    await expect(peer.locator(".chat-message").filter({ hasText: original }).getByText("Opening Move")).toBeVisible();
    await options(peer, original);
    await peer.getByRole("button", { name: "Heart reaction" }).click();
    await expect(page.getByLabel("Heart 1", { exact: true })).toBeVisible();
    await options(peer, original);
    await peer.getByRole("button", { name: "Reply", exact: true }).click();
    await message(peer, "Tell me what you added to the playlist.");
    await expect(ownThread.getByText("Tell me what you added to the playlist.", { exact: true })).toBeVisible();
    await page.getByRole("button", { name: new RegExp(original) }).click();
    await expect(page.locator(".chat-message-body:focus")).toContainText(original);

    await options(page, original);
    await page.getByRole("button", { name: "Edit message", exact: true }).click();
    await message(page, updated);
    await expect(peerThread.getByText(updated, { exact: true })).toBeVisible();
    await expect(peer.locator(".chat-message").filter({ hasText: updated }).first()).toContainText("Edited");
    await peer.getByRole("button", { name: "Conversation options" }).click();
    await peer.getByRole("button", { name: "Search this conversation" }).click();
    await peer.getByRole("searchbox", { name: "Message text" }).fill("courtyard");
    await peer.getByRole("button", { name: "Search", exact: true }).click();
    await expect(peer.getByRole("dialog").getByText(updated)).toBeVisible();

    await options(page, updated);
    await page.getByRole("button", { name: "Delete for everyone", exact: true }).click();
    await page.getByRole("button", { name: "Confirm delete" }).click();
    await expect(peer.getByText(updated, { exact: true })).toHaveCount(0);
    await expect(peer.getByText("No visible messages match your search.")).toBeVisible();
    await peer.getByRole("button", { name: "Close", exact: true }).click();
    await expect(peer.getByText("Message removed", { exact: true })).toBeVisible();
    await expect(peer.getByText("Original message unavailable", { exact: true })).toBeVisible();
  } finally {
    await page.context().close();
    await peer.context().close();
  }
});

test("voice upload retries one send, plays on demand, and disappears when withdrawn", async ({ browser, origin }) => {
  test.setTimeout(90_000);
  const page = await open(browser, origin, "aarav.cse", "Meera Nair");
  const peer = await open(browser, origin, "meera.arch", "Aarav Sharma");
  try {
    await page.evaluate(() => {
      navigator.mediaDevices.getUserMedia = async () => {
        const audio = new AudioContext();
        const stream = audio.createMediaStreamDestination();
        const tone = audio.createOscillator();
        tone.connect(stream);
        tone.start();
        await audio.resume();
        return stream.stream;
      };
    });
    await page.getByRole("button", { name: "Record voice message" }).click();
    await page.getByRole("button", { name: "Start recording", exact: true }).click();
    await expect(page.getByText("AfterClass stops automatically at 60 seconds", { exact: false })).toBeVisible();
    await expect(page.getByRole("meter", { name: "Microphone level" })).toBeVisible();
    await page.getByRole("button", { name: "Stop recording" }).click();
    const preview = page.locator('audio[aria-label="Recording preview"]');
    await expect(preview).toBeVisible();
    await expect.poll(() => preview.evaluate((audio: HTMLAudioElement) => audio.duration)).toBeGreaterThan(0);
    const attempts: (string | null)[] = [];
    await page.route("**/api/v1/matches/*/voice?*", (route) => {
      attempts.push(new URL(route.request().url()).searchParams.get("client_id"));
      return attempts.length === 1
        ? route.fulfill({ status: 503, json: { detail: "Test upload retry." } }) : route.continue();
    });
    await page.getByRole("button", { name: "Send voice message" }).click();
    await expect(page.getByText("Test upload retry.")).toBeVisible();
    await page.getByRole("button", { name: "Retry voice message" }).click();
    await expect(peer.getByRole("button", { name: "Load voice message" })).toHaveCount(1);
    expect(attempts).toEqual([attempts[0], attempts[0]]);
    await peer.getByRole("button", { name: "Load voice message" }).click();
    const playback = peer.locator('audio[aria-label="Voice message"]');
    await expect.poll(() => playback.evaluate((audio: HTMLAudioElement) => audio.readyState)).toBeGreaterThan(0);
    expect(await playback.evaluate((audio: HTMLAudioElement) => audio.paused && !audio.autoplay)).toBeTruthy();
    await peer.getByLabel("Playback speed").selectOption("2");
    await expect.poll(() => playback.evaluate((audio: HTMLAudioElement) => audio.playbackRate)).toBe(2);
    await page.locator(".chat-message").filter({ has: page.getByRole("button", { name: "Load voice message" }) })
      .getByRole("button", { name: "Message actions" }).click();
    await page.getByRole("button", { name: "Delete for everyone" }).click();
    await page.getByRole("button", { name: "Confirm delete" }).click();
    await expect(playback).toHaveCount(0);
  } finally {
    await page.context().close();
    await peer.context().close();
  }
});

test("responsive chat, permission denial and unsupported recording leave text usable", async ({ browser, origin }) => {
  test.setTimeout(90_000);
  const page = await open(browser, origin, "aarav.cse", "Meera Nair");
  try {
    await page.evaluate(() => {
      navigator.mediaDevices.getUserMedia = async () => { throw new DOMException("Denied", "NotAllowedError"); };
    });
    await page.getByRole("button", { name: "Record voice message" }).click();
    await page.getByRole("button", { name: "Start recording" }).click();
    await expect(page.getByText("Microphone permission was denied", { exact: false })).toBeVisible();
    await page.getByRole("button", { name: "Close voice recorder" }).click();
    await page.evaluate(() => Object.defineProperty(window, "AudioWorkletNode", { value: undefined }));
    await page.getByRole("button", { name: "Record voice message" }).click();
    await expect(page.getByText("Microphone recording is unavailable in this browser", { exact: false })).toBeVisible();
    await page.getByRole("button", { name: "Close voice recorder" }).click();

    for (const [width, height] of [[360, 800], [390, 844], [430, 932], [768, 1024], [1440, 900]]) {
      await page.setViewportSize({ width, height });
      for (const theme of ["dark", "light"]) {
        if (theme === "light") {
          const themeToggle = page.getByRole("button", { name: "Switch to light theme" });
          if (width < 768) {
            await page.getByRole("link", { name: "Back to conversations" }).click();
            await themeToggle.click();
            await page.getByRole("link", { name: /Meera Nair/ }).click();
          } else {
            await themeToggle.click();
          }
        }
        await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
        await expect(page.getByRole("textbox", { name: "Message" })).toBeInViewport();
        expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
        await page.screenshot({ path: "playwright-report/phase-2m4/chat-" + width + "x" + height + "-" + theme + ".png", animations: "disabled" });
      }
      if (width < 768) {
        await page.getByRole("link", { name: "Back to conversations" }).click();
        await page.getByRole("button", { name: "Switch to dark theme" }).click();
        await page.getByRole("link", { name: /Meera Nair/ }).click();
      } else {
        await page.getByRole("button", { name: "Switch to dark theme" }).click();
      }
    }
    await message(page, "Fictional message after microphone denial");
    await expect(page.getByText("Fictional message after microphone denial", { exact: true })).toBeVisible();
  } finally {
    await page.context().close();
  }
});
