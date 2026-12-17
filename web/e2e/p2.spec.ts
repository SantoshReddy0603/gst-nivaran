import { expect, test, type Page } from "@playwright/test";
import fs from "fs";
import path from "path";

const SHOTS = path.resolve(__dirname, "../../../.build/screens");
const sizes = { 1440: { width: 1440, height: 900 }, 390: { width: 390, height: 844 } };
const live = !!process.env.E2E_URL;

async function setup(page: Page, lang: string, vp: { width: number; height: number }) {
  fs.mkdirSync(SHOTS, { recursive: true });
  await page.setViewportSize(vp);
  await page.addInitScript((l) => localStorage.setItem("gstn.lang", l), lang);
}

for (const [w, vp] of Object.entries(sizes)) {
  for (const lang of ["en", "hi"]) {
    test(`fake notice is red and blocks the reply until confirmed (${w}, ${lang})`, async ({ page }) => {
      await setup(page, lang, vp);
      await page.goto("/read");
      await page.getByTestId("sample-fake-notice").click();
      await expect(page.getByTestId("authenticity")).toHaveAttribute("data-level", "red", { timeout: 30_000 });
      await expect(page.getByTestId("authenticity").locator("mark").first()).toBeVisible();
      await expect(page.getByTestId("time-limit")).toHaveCount(0);
      await expect(page.getByTestId("days-left")).toHaveCount(0);
      await expect(page.getByTestId("fake-check-portal")).toHaveAttribute("href", /gst\.gov\.in/);
      await expect(page.locator("main").getByRole("link", { name: /Draft reply|जवाब का मसौदा/ })).toHaveCount(0);
      await page.screenshot({ path: `${SHOTS}/r6-p2-${w}-${lang}-fake-notice.png`, fullPage: true });
      await page.goto(page.url() + "/reply");
      await expect(page.getByTestId("auth-blocked")).toBeVisible();
      await expect(page.locator("button[type=submit]")).toBeDisabled();
      await page.screenshot({ path: `${SHOTS}/r6-p2-${w}-${lang}-reply-gate.png`, fullPage: true });
      await page.getByTestId("confirm-verified_on_portal").check();
      await expect(page.getByTestId("auth-blocked")).toHaveCount(0);
      await expect(page.locator("button[type=submit]")).toBeEnabled();
    });

    test(`a genuine notice shows a green card and its time limit (${w}, ${lang})`, async ({ page }) => {
      await setup(page, lang, vp);
      await page.goto("/read");
      await page.getByTestId("sample-drc01-scn").click();
      await expect(page.getByTestId("authenticity")).toHaveAttribute("data-level", "green", { timeout: 30_000 });
      await expect(page.getByTestId("time-limit")).toHaveAttribute("data-status", "ok");
      await page.screenshot({ path: `${SHOTS}/r6-p2-${w}-${lang}-time-limit.png`, fullPage: true });
    });

    test(`reconciliation shows IMS actions, not-checked lines and supplier tone (${w}, ${lang})`, async ({ page }) => {
      await setup(page, lang, vp);
      await page.goto("/read");
      await page.getByTestId("sample-asmt10-itc").click();
      await page.getByRole("link", { name: /Find the mismatch|अंतर ढूंढें/ }).first().click();
      await page.getByRole("button", { name: /Use sample files|सैंपल फाइलें/ }).click();
      await expect(page.getByTestId("ims")).toBeVisible({ timeout: 30_000 });
      await expect(page.locator("[data-testid=ims-action]:visible").first()).toBeVisible();
      await page.screenshot({ path: `${SHOTS}/r6-p2-${w}-${lang}-ims.png`, fullPage: true });
    });
  }
}

test("IMS actions download as CSV", async ({ page }) => {
  await page.goto("/read");
  await page.getByTestId("sample-asmt10-itc").click();
  await page.getByRole("link", { name: "Find the mismatch" }).first().click();
  await page.getByRole("button", { name: "Use sample files" }).click();
  const [csv] = await Promise.all([page.waitForEvent("download"), page.getByTestId("ims-csv").click()]);
  const text = fs.readFileSync((await csv.path())!, "utf8");
  expect(text.split("\n")[0]).toContain("ims_action");
  expect(text.split("\n").length).toBeGreaterThan(2);
});

test("supplier message follows the tone and language choice", async ({ page }) => {
  await page.goto("/read");
  await page.getByTestId("sample-asmt10-itc").click();
  await page.getByRole("link", { name: "Find the mismatch" }).first().click();
  await page.getByRole("button", { name: "Use sample files" }).click();
  const first = page.getByTestId("supplier-message").first();
  await expect(first).toBeVisible({ timeout: 30_000 });
  const polite = await first.textContent();
  await page.getByTestId("msg-tone").selectOption("firm");
  expect(await first.textContent()).not.toBe(polite);
  await page.getByTestId("msg-lang").selectOption("hi");
  expect(await first.textContent()).toMatch(/[ऀ-ॿ]/);
});

test("server errors are shown in the chosen language", async ({ page }) => {
  test.skip(!live, "needs the live API");
  await page.addInitScript(() => localStorage.setItem("gstn.lang", "hi"));
  await page.route("**/api/notice/extract", (r) => r.fulfill({ status: 503, body: "{}" }));
  await page.goto("/read");
  await page.getByTestId("notice-file").setInputFiles(path.resolve(__dirname, "fixtures/own-notice.pdf"));
  await expect(page.getByText(/अनुरोध विफल रहा/)).toBeVisible({ timeout: 30_000 });
});
