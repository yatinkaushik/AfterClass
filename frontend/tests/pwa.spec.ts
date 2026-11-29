import { expect, test } from "./fixtures/afterclass";

test.use({ serviceWorkers: "allow" });

test("PWA updates legacy cache and keeps private data off disk caches", async ({ page, context }) => {
  await page.goto("/offline.html");
  await page.evaluate(async () => {
    const old = await caches.open("afterclass-shell-v1");
    await old.put("/", new Response("legacy shell"));
  });
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText(/Something more/);
  await expect.poll(() => page.evaluate(() => Boolean(navigator.serviceWorker.controller))).toBe(true);
  const manifest = await (await page.request.get("/manifest.webmanifest")).json();
  expect(manifest).toMatchObject({ name: "AfterClass", start_url: "/", display: "standalone" });
  for (const icon of manifest.icons) expect((await page.request.get(icon.src)).ok()).toBe(true);

  expect((await page.request.post("/api/v1/auth/dev-demo/aarav.cse")).status()).toBe(200);
  await page.goto("/profile");
  const photo = page.getByRole("img", { name: "Profile photo 1", exact: true });
  await expect.poll(() => photo.evaluate((element: HTMLImageElement) => element.naturalWidth)).toBeGreaterThan(0);
  const url = (await photo.getAttribute("src"))!;
  const cache = await page.evaluate(async () => {
    const names = await caches.keys();
    const urls = await Promise.all(names.map(async (name) => (await (await caches.open(name)).keys())
      .map((request) => new URL(request.url).pathname)));
    return { names, paths: urls.flat().sort() };
  });
  expect(cache.names).toEqual(["afterclass-shell-v2"]);
  expect(cache.paths).toEqual(["/icon.svg", "/manifest.webmanifest", "/offline.html"]);
  await page.getByRole("button", { name: "Sign out", exact: true }).click();
  await expect(page.getByRole("button", { name: "Sign in", exact: true })).toBeVisible();
  expect((await page.request.get(url)).status()).toBe(401);
  await context.setOffline(true);
  await page.goto("/chat");
  await expect(page.getByRole("heading", { name: /offline/i })).toBeVisible();
  expect(await page.evaluate(async (photoUrl) => {
    try { return (await fetch(photoUrl)).status; } catch { return "network unavailable"; }
  }, url)).toBe("network unavailable");
  await context.setOffline(false);
  await page.getByRole("link", { name: "Try again" }).click();
  await expect(page.getByRole("button", { name: "Sign in", exact: true })).toBeVisible();
});
