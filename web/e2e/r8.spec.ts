import { expect, test } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const live = !!process.env.E2E_URL;
const notice = JSON.parse(fs.readFileSync(path.join(__dirname, "../mocks/notice-asmt10-itc.json"), "utf8"));

test("a language file is fetched only when that language is chosen, and stays available offline", async ({ page, context }) => {
  const scripts: string[] = [];
  page.on("response", async (r) => {
    if (r.url().includes("/_next/static/") && r.url().endsWith(".js")) scripts.push(await r.text().catch(() => ""));
  });
  const has = (s: string) => scripts.some((x) => x.includes(s));
  await page.goto("/read");
  await page.waitForLoadState("networkidle");
  expect(has("{b} ಪುಟಗಳಲ್ಲಿ")).toBe(false);
  expect(has("{b} பக்கங்களில்")).toBe(false);
  await page.evaluate(() => navigator.serviceWorker.ready.then(() => undefined));
  await page.waitForFunction(() => !!navigator.serviceWorker.controller);
  await page.locator("select").first().selectOption("kn");
  await expect(page.locator("html")).toHaveAttribute("lang", "kn");
  await expect(page.locator("h1")).toContainText(/[\u0c80-\u0cff]/);
  expect(has("{b} பக்கங்களில்")).toBe(false);
  await page.reload();
  await page.waitForLoadState("networkidle");
  await context.setOffline(true);
  await page.reload();
  await expect(page.locator("h1")).toContainText(/[\u0c80-\u0cff]/);
  await context.setOffline(false);
});

test("the offline cache is named after the build", async ({ page }) => {
  await page.goto("/read");
  const url = await page.evaluate(() => navigator.serviceWorker.ready.then((r) => r.active!.scriptURL));
  const build = new URL(url).searchParams.get("v");
  expect(build).toBeTruthy();
  expect(await page.evaluate(() => caches.keys())).toContain(`gstn-shell-${build}`);
});

// The API's answers are given here, so no model is called; it needs a build that talks to an API.
for (const ok of [true, false]) {
  test(`a six-page scan ${ok ? "is read two pages at a time" : "keeps the first pages when the rest fail"}`, async ({ page }) => {
    test.skip(!live, "needs a build without mocks");
    const starts: string[] = [];
    let sent = "";
    const first = { ...notice, legal_name: null, raw_text: "PAGE ONE AND TWO", pages_read: 2, pages_total: 6, model_pending: false };
    await page.route("**/api/notice/explain", (r) => r.fulfill({ status: 503, body: "{}" }));
    await page.route("**/api/notice/extract", (r) => r.fulfill({ json: first }));
    await page.route("**/api/notice/extract/pages", async (r) => {
      const start = /name="start"\r\n\r\n(\d+)/.exec(r.request().postDataBuffer()!.toString("latin1"))![1];
      starts.push(start);
      await new Promise((f) => setTimeout(f, 1500));
      await r.fulfill(ok ? { json: { text: `PAGE ${start}`, pages_read: 2, pages_total: 6 } } : { status: 503, body: "{}" });
    });
    await page.route("**/api/notice/extract/model", (r) => {
      sent = r.request().postDataJSON().text;
      return r.fulfill({ json: { ...notice, legal_name: "READ FROM PAGE FIVE", model_pending: false } });
    });
    await page.goto("/read");
    await page.getByTestId("notice-file").setInputFiles({ name: "scan.pdf", mimeType: "application/pdf", buffer: Buffer.from("%PDF-1.4 scan") });
    await expect(page.getByTestId("ai-note")).toContainText("2 of 6");
    if (ok) {
      await expect(page.getByTestId("ai-note")).toContainText("4 of 6");
      await expect(page.getByTestId("ai-note")).not.toContainText("of 6", { timeout: 15_000 });
      const saved = await page.evaluate(() => JSON.parse(localStorage.getItem("gstn.notices.v1")!)[0].notice);
      expect(saved).toMatchObject({ legal_name: "READ FROM PAGE FIVE", pages_read: 6, pages_total: 6, model_pending: false });
      await expect(page.getByTestId("pages-warn")).toHaveCount(0);
      expect(starts).toEqual(["3", "5"]);
      expect(sent).toBe("PAGE ONE AND TWO\n\nPAGE 3\n\nPAGE 5");
    } else {
      await expect(page.getByTestId("pages-warn")).toContainText("2 of 6");
      expect(starts).toEqual(["3"]);
    }
  });
}
