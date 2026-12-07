import { expect, test as base, type Browser, type Locator, type Page } from "@playwright/test";
import { startWorker } from "./fixtures/worker.mjs";

const test = base.extend<{ origin: string }>({
  origin: async ({}, use) => {
    const worker = await startWorker();
    try { await use(worker.origin); } finally { await worker.close(); }
  },
});
const shots = "playwright-report/phase-2m8";
const layouts = [[360, 800], [390, 844], [430, 932], [768, 1024], [1440, 900]];
const phone = { width: 390, height: 844 };
const tokens = new WeakMap<Page, string>();

async function signIn(browser: Browser, origin: string, handle: string) {
  const page = await browser.newPage({ baseURL: origin, viewport: phone, reducedMotion: "reduce" });
  const login = await page.request.post("/api/v1/auth/login", {
    data: { email: handle + "@demo.afterclass.example", password: "AfterClass@2026" },
  });
  expect(login.ok()).toBeTruthy();
  tokens.set(page, (await login.json()).access_token);
  return page;
}

async function matchId(page: Page, other: string) {
  const response = await page.request.get("/api/v1/matches", { headers: { Authorization: "Bearer " + tokens.get(page) } });
  expect(response.ok()).toBeTruthy();
  const matches: Array<{ id: number; other_user: { display_name: string } }> = await response.json();
  const match = matches.find(item => item.other_user.display_name.includes(other));
  expect(match).toBeTruthy();
  return match!.id;
}

async function addSong(dialog: Locator, track: string) {
  await dialog.getByRole("button", { name: "Add a track", exact: true }).click();
  await dialog.getByRole("textbox", { name: "Track title" }).fill(track);
  await dialog.getByRole("textbox", { name: "Artist", exact: true }).fill("The Fictional Bookmarks");
  await dialog.getByRole("button", { name: "Add to this playlist" }).click();
  await expect(dialog.getByText(track, { exact: true })).toBeVisible();
}

test("A shared playlist updates both participants and a revoked chat reference becomes unavailable", async ({ browser, origin }) => {
  test.setTimeout(70_000);
  const first = await signIn(browser, origin, "aarav.cse");
  const second = await signIn(browser, origin, "meera.arch");
  try {
    const match = await matchId(first, "Meera");
    const music = "/music?match=" + match;
    await Promise.all([first.goto(music), second.goto(music)]);
    const create = first.getByRole("button", { name: "New playlist" });
    await create.focus();
    await first.keyboard.press("Enter");
    const init = first.getByRole("dialog", { name: "Create playlist" });
    await expect(init.getByRole("heading")).toBeFocused();
    await first.keyboard.press("Escape");
    await expect(create).toBeFocused();
    await create.click();
    const title = "The reading room mixtape";
    await init.getByRole("textbox", { name: "Playlist title" }).fill(title);
    await init.getByRole("button", { name: "Create shared playlist" }).click();
    const own = first.getByRole("dialog", { name: title });
    await addSong(own, "A light between pages");
    await second.getByRole("button", { name: new RegExp(title) }).click();
    const peer = second.getByRole("dialog", { name: title });
    await addSong(peer, "The longest footnote");
    await expect(own.getByText("The longest footnote", { exact: true })).toBeVisible();
    await own.getByRole("button", { name: "Move The longest footnote up" }).click();
    await expect(peer.getByRole("list", { name: "Playlist tracks" }).getByRole("listitem").first())
      .toContainText("The longest footnote");
    await own.getByRole("listitem").filter({ hasText: "The longest footnote" }).getByRole("button", { name: "On repeat" }).click();
    await expect(peer.getByText(/reacted: On repeat/)).toBeVisible();
    await first.screenshot({ path: shots + "/collaborative-playlist-mobile.png", animations: "disabled" });
    await own.getByRole("button", { name: "Share playlist in chat" }).click();
    await expect(own.getByRole("button", { name: "Shared in chat" })).toBeVisible();
    await second.goto("/chat/" + match);
    await expect(second.getByRole("link", { name: title })).toBeVisible();
    await own.getByRole("button", { name: "Leave playlist" }).click();
    await own.getByRole("button", { name: "Confirm leave" }).click();
    await expect(second.getByText("Music unavailable", { exact: true })).toBeVisible();
  } finally { await Promise.all([first.close(), second.close()]); }
});

test("Pass the Aux keeps a track private until both participants submit and reveal", async ({ browser, origin }) => {
  test.setTimeout(70_000);
  const first = await signIn(browser, origin, "aarav.cse");
  const second = await signIn(browser, origin, "meera.arch");
  try {
    const match = await matchId(first, "Meera");
    await Promise.all([first.goto("/music?match=" + match), second.goto("/music?match=" + match)]);
    await first.getByRole("button", { name: "Open Pass the Aux" }).click();
    const own = first.getByRole("dialog", { name: "Pass the Aux" });
    await own.getByRole("button", { name: "Invite to Pass the Aux" }).click();
    await expect(own.getByRole("button", { name: "Withdraw invitation" })).toBeVisible();
    await second.getByRole("button", { name: "Open Pass the Aux" }).click();
    const peer = second.getByRole("dialog", { name: "Pass the Aux" });
    await peer.getByRole("button", { name: /Pass the Aux.*Waiting for your acceptance/i }).click();
    await peer.getByRole("button", { name: "Accept invitation" }).click();
    await own.getByRole("button", { name: "Start game" }).click();
    await own.getByRole("textbox", { name: "Track title" }).fill("The quiet turn of a page");
    await own.getByRole("textbox", { name: "Artist", exact: true }).fill("The Fictional Bookmarks");
    await own.getByRole("button", { name: "Submit my track" }).click();
    await expect(own.getByText("Your choice is saved privately until the reveal.")).toBeVisible();
    await expect(peer.getByText("The quiet turn of a page", { exact: true })).toHaveCount(0);
    await peer.getByRole("button", { name: "Skip theme" }).click();
    await expect(peer.getByText("The quiet turn of a page", { exact: true })).toHaveCount(0);
    await peer.getByRole("button", { name: "Reveal tracks" }).click();
    await expect(peer.getByText("The quiet turn of a page", { exact: true })).toBeVisible();
    await peer.screenshot({ path: shots + "/aux-reveal-mobile.png", animations: "disabled" });
  } finally { await Promise.all([first.close(), second.close()]); }
});

test("A date proposal resets approvals after a revision and reflections stay private", async ({ browser, origin }) => {
  test.setTimeout(75_000);
  const first = await signIn(browser, origin, "aarav.cse");
  const second = await signIn(browser, origin, "meera.arch");
  try {
    const match = await matchId(first, "Meera");
    const dates = "/date-experiences?match=" + match;
    await Promise.all([first.goto(dates), second.goto(dates)]);
    for (const page of [first, second]) {
      const idea = page.getByRole("article").filter({ has: page.getByRole("heading", { name: "Campus photography walk" }) });
      await idea.getByRole("button", { name: "Review plan" }).click();
    }
    const own = first.getByRole("dialog", { name: "Date Roulette" });
    const peer = second.getByRole("dialog", { name: "Date Roulette" });
    await own.getByRole("button", { name: "Confirm this plan" }).click();
    await expect(own.getByRole("button", { name: "Withdraw confirmation" })).toBeVisible();
    await peer.getByRole("button", { name: "Change time window" }).click();
    await peer.getByLabel("General time window").selectOption("Evening");
    await peer.getByRole("button", { name: "Update time window" }).click();
    await expect(own.getByRole("button", { name: "Confirm this plan" })).toBeEnabled();
    await expect(own.getByText("Evening", { exact: true })).toBeVisible();
    await own.getByRole("button", { name: "Confirm this plan" }).click();
    await peer.getByRole("button", { name: "Confirm this plan" }).click();
    await expect(own.getByText("Plan agreed by both", { exact: true })).toBeVisible();
    for (const parent of [own, peer]) await parent.getByRole("button", { name: "Private reflection" }).click();
    const firstReflection = first.getByRole("dialog", { name: "After the date" });
    const secondReflection = second.getByRole("dialog", { name: "After the date" });
    for (const review of [firstReflection, secondReflection]) {
      await review.getByLabel("Did the activity take place?").selectOption("true");
      await review.getByLabel("Would you like to meet again?").selectOption("true");
      await review.getByRole("checkbox", { name: /Share my interest/ }).check();
    }
    const privateNote = "Fictional note from my own account";
    await firstReflection.getByRole("textbox", { name: "Private notes" }).fill(privateNote);
    await firstReflection.getByRole("button", { name: "Save private reflection" }).click();
    await expect(firstReflection.getByText("Reflection saved.")).toBeVisible();
    await expect(secondReflection.getByRole("textbox", { name: "Private notes" })).toHaveValue("");
    await expect(secondReflection.getByText(/both shared interest/)).toHaveCount(0);
    await secondReflection.getByRole("button", { name: "Save private reflection" }).click();
    await expect(firstReflection.getByText(/both shared interest/)).toBeVisible();
    await expect(secondReflection.getByRole("textbox", { name: "Private notes" })).toHaveValue("");
    await second.screenshot({ path: shots + "/mutual-interest-mobile.png", animations: "disabled" });
  } finally { await Promise.all([first.close(), second.close()]); }
});

test("The music editor saves ordered entries and can hide the shared overlap", async ({ browser, origin }) => {
  const first = await signIn(browser, origin, "aarav.cse");
  const second = await signIn(browser, origin, "meera.arch");
  try {
    const match = await matchId(first, "Meera");
    await Promise.all([first.goto("/music?match=" + match), second.goto("/music?match=" + match)]);
    const shared = second.locator("section").filter({ has: second.getByRole("heading", { name: "Shared music", exact: true }) });
    await expect(shared.getByText("The Courtyard Fiction", { exact: true })).toBeVisible();
    await first.getByRole("button", { name: "Edit music preferences" }).click();
    const editor = first.getByRole("dialog", { name: "My music preferences" });
    await editor.getByRole("button", { name: "Add favourite artist" }).click();
    const artists = editor.getByRole("group", { name: "Favourite artists" });
    const fields = artists.getByRole("textbox");
    const last = await fields.count();
    const value = "The Fictional Bookmarks";
    await fields.last().fill(value);
    await artists.getByRole("button", { name: "Move Favourite artists " + last + " up", exact: true }).click();
    await expect(fields.nth(last - 2)).toHaveValue(value);
    await editor.getByRole("checkbox", { name: /Share my music preferences/ }).uncheck();
    await editor.getByRole("button", { name: "Save music preferences" }).click();
    await expect(editor).toHaveCount(0);
    await expect(first.getByText("Your music preferences are private.")).toBeVisible();
    await expect(shared.getByText("The Courtyard Fiction", { exact: true })).toHaveCount(0);
    await expect(shared.getByRole("link", { name: "Use a music conversation starter" })).toBeVisible();
  } finally { await Promise.all([first.close(), second.close()]); }
});

test("Date Roulette explains incompatible firm choices and can reroll after a voluntary change", async ({ browser, origin }) => {
  test.setTimeout(75_000);
  const first = await signIn(browser, origin, "aarav.cse");
  const second = await signIn(browser, origin, "meera.arch");
  try {
    const match = await matchId(first, "Meera");
    const dates = "/date-experiences?match=" + match;
    await Promise.all([first.goto(dates), second.goto(dates)]);
    const own = first.getByRole("dialog", { name: "Date Roulette" });
    const peer = second.getByRole("dialog", { name: "Date Roulette" });
    await first.getByRole("button", { name: "Review plan", exact: true }).click();
    await own.getByRole("button", { name: "Cancel date plan" }).click();
    await own.getByRole("button", { name: "Confirm cancellation" }).click();
    await expect(own.getByText("This date plan was cancelled.")).toBeVisible();
    await own.getByRole("button", { name: "Close", exact: true }).click();
    await first.getByRole("button", { name: "Open Date Roulette" }).click();
    await own.getByRole("button", { name: "Invite to Date Roulette" }).click();
    await expect(own.getByRole("button", { name: "Withdraw invitation" })).toBeVisible();
    await second.getByRole("button", { name: "Open Date Roulette" }).click();
    await peer.getByRole("button", { name: /Date Roulette.*Waiting for your acceptance/ }).click();
    await peer.getByRole("button", { name: "Accept invitation" }).click();
    await own.getByRole("button", { name: "Start game" }).click();
    for (const [dialog, window] of [[own, "Weekend"], [peer, "Evening"]] as const) {
      await dialog.getByRole("combobox", { name: "General availability" }).selectOption(window);
      await dialog.getByRole("checkbox", { name: "Firm preference for general availability" }).check();
      await dialog.getByRole("button", { name: "Submit date preferences" }).click();
    }
    await own.getByRole("button", { name: "Generate idea" }).click();
    await expect(own.getByText(/No available idea meets both sets of firm preferences/)).toBeVisible();
    await peer.getByRole("button", { name: "Edit date preferences" }).click();
    await peer.getByRole("checkbox", { name: "Firm preference for general availability" }).uncheck();
    await peer.getByRole("button", { name: "Update preferences" }).click();
    await expect(own.getByRole("button", { name: "Propose this plan" })).toBeVisible();
    const idea = own.locator(".experience-card").getByRole("heading", { level: 3 });
    const title = await idea.innerText();
    await own.getByRole("button", { name: "Try another idea" }).click();
    await expect(idea).not.toHaveText(title);
    await first.screenshot({ path: shots + "/date-roulette-mobile.png", animations: "disabled" });
  } finally { await Promise.all([first.close(), second.close()]); }
});

test("Music and date hubs fit required viewports in both themes", async ({ browser, origin }) => {
  test.setTimeout(120_000);
  const page = await signIn(browser, origin, "aarav.cse");
  try {
    const match = await matchId(page, "Meera");
    for (const [width, height] of layouts) {
      for (const theme of ["dark", "light"]) {
        await page.setViewportSize({ width, height });
        for (const area of ["music", "date-experiences"]) {
          await page.goto((area === "music" ? "/music" : "/date-experiences") + "?match=" + match);
          await expect(page.getByRole("heading", {
            name: area === "music" ? "Music after class" : "Date experiences", exact: true,
          })).toBeVisible();
          if (await page.locator("html").getAttribute("data-theme") !== theme) {
            await page.getByRole("button", { name: "Switch to " + theme + " theme", exact: true }).click();
          }
          await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
          if (area === "music") {
            await expect(page.getByRole("heading", { name: "Shared music" })).toBeVisible();
            await expect(page.getByRole("button", { name: /The walk home/ })).toBeVisible();
          } else {
            await page.getByRole("button", { name: "Idea library" }).click();
            await page.getByRole("combobox", { name: "Budget", exact: true }).selectOption("Free", { timeout: 7000 });
            await expect(page.getByRole("heading", { name: "Campus photography walk" })).toBeVisible();
          }
          expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
          if ([360, 1440].includes(width)) {
            await page.screenshot({ path: shots + "/" + area + "-" + width + "-" + theme + ".png", animations: "disabled" });
          }
        }
      }
    }
  } finally { await page.close(); }
});
