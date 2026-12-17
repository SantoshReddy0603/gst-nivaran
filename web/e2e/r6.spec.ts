import { expect, test, type Page } from "@playwright/test";
import fs from "fs";
import path from "path";

const SHOTS = path.resolve(__dirname, "../../../.build/screens");
const sizes = { 1440: { width: 1440, height: 900 }, 390: { width: 390, height: 844 } };
const live = !!process.env.E2E_URL;
const OWN_PDF = path.resolve(__dirname, "fixtures/own-notice.pdf");

async function uploadOwn(page: Page) {
  await page.goto("/read");
  await page.getByTestId("notice-file").setInputFiles(OWN_PDF);
  await expect(page.getByRole("heading", { name: /What this means|इसका मतलब/ })).toBeVisible({ timeout: 60_000 });
}

for (const [w, vp] of Object.entries(sizes)) {
  for (const lang of ["en", "hi"]) {
    test(`rules result first, model result swaps in with a note (${w}, ${lang})`, async ({ page }) => {
      fs.mkdirSync(SHOTS, { recursive: true });
      await page.setViewportSize(vp);
      await page.addInitScript((l) => localStorage.setItem("gstn.lang", l), lang);
      await uploadOwn(page);
      await expect(page.getByTestId("ai-note")).toBeVisible();
      // the model upgrade finishes in the background and always leaves a note, whatever its outcome
      await expect(page.getByTestId("ai-note")).not.toContainText(/\.\.\.$/, { timeout: 60_000 });
      await expect(page.getByRole("heading", { name: /What this means|इसका मतलब/ })).toBeVisible({ timeout: 60_000 });
      await page.screenshot({ path: `${SHOTS}/r6-p1-${w}-${lang}-ai-note.png`, fullPage: true });
    });
  }
}

test("the mock upload swaps in the model's details", async ({ page }) => {
  test.skip(live, "mock data only");
  await uploadOwn(page);
  await expect(page.getByTestId("ai-note")).toContainText("AI checked the notice and filled in more details: 1", { timeout: 20_000 });
  const saved = await page.evaluate(() => JSON.parse(localStorage.getItem("gstn.notices.v1")!)[0].notice);
  expect(saved.legal_name).toBe("SAMPLE TRADERS");
  expect(saved.model_pending).toBe(false);
});

test("a full browser store drops the oldest invoice rows and still saves", async ({ page }) => {
  await page.addInitScript(() => {
    const set = Storage.prototype.setItem;
    Storage.prototype.setItem = function (k: string, v: string) {
      const cap = (window as unknown as { __cap?: number }).__cap;
      if (cap && k === "gstn.notices.v1" && v.length > cap) throw new DOMException("full", "QuotaExceededError");
      return set.call(this, k, v);
    };
  });
  await page.goto("/read");
  await page.getByTestId("sample-asmt10-itc").click();
  await page.getByRole("link", { name: "Find the mismatch" }).first().click();
  await page.getByRole("button", { name: "Use sample files" }).click();
  await expect(page.getByTestId("excess")).toBeVisible({ timeout: 30_000 });
  const size = await page.evaluate(() => localStorage.getItem("gstn.notices.v1")!.length);
  const rowsBefore = await page.evaluate(() => JSON.parse(localStorage.getItem("gstn.notices.v1")!)[0].reconciliation.rows.length);
  expect(rowsBefore).toBeGreaterThan(10);
  await page.goto("/read");
  await page.evaluate((s) => ((window as unknown as { __cap: number }).__cap = s + 300), size);
  await page.getByTestId("sample-reg17-nonfiling").click();
  await expect(page.getByRole("heading", { name: "What this means" })).toBeVisible();
  const list = await page.evaluate(() => JSON.parse(localStorage.getItem("gstn.notices.v1")!));
  expect(list).toHaveLength(2);
  expect(list.find((n: { reconciliation?: unknown }) => n.reconciliation).reconciliation.rows).toHaveLength(0);
});

test("manifest and icons are served", async ({ page, request }) => {
  const m = await request.get("/manifest.webmanifest");
  expect(m.ok()).toBeTruthy();
  const j = await m.json();
  expect(j.display).toBe("standalone");
  for (const i of j.icons) expect((await request.get(i.src)).ok()).toBeTruthy();
  await page.goto("/read");
  await expect(page.locator('link[rel="manifest"]')).toHaveCount(1);
});

test("the shell and an opened notice work offline", async ({ page, context }) => {
  await page.goto("/read");
  await page.getByTestId("sample-asmt10-itc").click();
  await expect(page.getByRole("heading", { name: "What this means" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { name: "What this means" })).toBeVisible();
  await page.evaluate(() => navigator.serviceWorker.ready.then(() => undefined));
  await page.waitForFunction(() => !!navigator.serviceWorker.controller, null, { timeout: 15_000 }).catch(async () => {
    await page.reload();
    await page.waitForFunction(() => !!navigator.serviceWorker.controller);
  });
  await page.reload();
  const url = page.url();
  await context.setOffline(true);
  await page.reload();
  await expect(page.getByRole("heading", { name: "What this means" })).toBeVisible({ timeout: 20_000 });
  await page.goto("/how-it-works");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible({ timeout: 20_000 });
  await page.goto("/read");
  await expect(page.getByTestId("sample-asmt10-itc")).toBeVisible();
  expect(url).toContain("/notice/");
  await context.setOffline(false);
});

test("a failing server falls back to the recording for a sample, and says so for an upload", async ({ page }) => {
  test.skip(!live, "needs the live API");
  await page.route("**/api/notice/extract", (r) => r.fulfill({ status: 503, body: "{}" }));
  await page.route("**/api/notice/explain", (r) => r.fulfill({ status: 504, body: "{}" }));
  await page.goto("/read");
  await page.getByTestId("sample-asmt10-itc").click();
  await expect(page.getByRole("heading", { name: "What this means" })).toBeVisible({ timeout: 20_000 });
  await page.goto("/read");
  await page.getByTestId("notice-file").setInputFiles(OWN_PDF);
  await expect(page.getByText("Request failed (503).")).toBeVisible({ timeout: 20_000 });
});

test("IMS reasons and row notes are shown in the chosen language", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("gstn.lang", "hi"));
  await page.goto("/read");
  await page.getByTestId("sample-asmt10-itc").click();
  await page.getByRole("link", { name: /Find the mismatch|अंतर ढूंढें/ }).first().click();
  await page.getByRole("button", { name: /Use sample files|सैंपल फाइलें/ }).click();
  await expect(page.getByTestId("ims")).toBeVisible({ timeout: 30_000 });
  const badges = page.locator("[data-testid=ims-action]:visible");
  await expect(badges.first()).toBeVisible();
  const titles = await badges.evaluateAll((els) => els.map((e) => e.getAttribute("title") ?? ""));
  expect(titles.length).toBeGreaterThan(0);
  for (const t of titles) expect(t).toMatch(/[ऀ-ॿ]{3}/);
  const rows = await page.locator("tbody tr:visible").evaluateAll((els) => els.map((e) => e.getAttribute("title") ?? ""));
  expect(rows.some((t) => /[ऀ-ॿ]{3}/.test(t))).toBe(true);
});

test("DRC-07 rule text is translated, not the default", async ({ page }) => {
  test.skip(!live, "needs the live API for a DRC-07 order");
  await page.addInitScript(() => localStorage.setItem("gstn.lang", "kn"));
  await page.goto("/read");
  await page.getByTestId("notice-file").setInputFiles(path.resolve(__dirname, "fixtures/drc07-order.pdf"));
  await expect(page.getByText(/Section 107/).first()).toBeVisible({ timeout: 60_000 });
  await expect(page.getByText(/ಆದೇಶ/).first()).toBeVisible();
});
