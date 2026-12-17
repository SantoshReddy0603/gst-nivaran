import { expect, test, type Page } from "@playwright/test";
import fs from "fs";
import path from "path";

const SHOTS = path.resolve(__dirname, "../../../.build/screens");
const live = !!process.env.E2E_URL;
const sizes = { 1440: { width: 1440, height: 900 }, 390: { width: 390, height: 844 } };

async function setup(page: Page, lang: string, vp: { width: number; height: number }) {
  fs.mkdirSync(SHOTS, { recursive: true });
  await page.setViewportSize(vp);
  await page.addInitScript((l) => localStorage.setItem("gstn.lang", l), lang);
}

for (const [w, vp] of Object.entries(sizes)) {
  for (const lang of ["en", "hi"]) {
    test(`provenance chips on the notice, the explanation and the answer (${w}, ${lang})`, async ({ page }) => {
      await setup(page, lang, vp);
      await page.goto("/read");
      await page.getByTestId("sample-asmt10-itc").click();
      await expect(page.getByTestId("chip-read")).toHaveAttribute("title", /gst-nivaran/, { timeout: 30_000 });
      await expect(page.getByTestId("chip-explain")).toContainText("gemma-4-31b-it");
      await page.getByTestId("ask-card").getByRole("button").first().click();
      // a question outside the recorded cache goes to the live model, which may fall back to rules
      await expect(page.getByTestId("ask-answer")).toContainText(lang === "en" ? /gemma-4-31b-it/ : /gemma-4-31b-it|बिल्ट-इन नियम/, { timeout: 45_000 });
      await page.screenshot({ path: `${SHOTS}/r6-p3-${w}-${lang}-provenance.png`, fullPage: true });
    });
  }
}

// tool-calling Ask needs the live API and a model call, so these run only against E2E_URL
for (const [w, vp] of Object.entries(sizes)) {
  for (const [lang, q] of [["en", "How much interest would I owe if I pay on 31 Dec 2026?"], ["hi", "अगर मैं 31 दिसंबर 2026 को भुगतान करूँ तो कितना ब्याज लगेगा?"]]) {
    test(`ask answers with tools and shows how (${w}, ${lang})`, async ({ page }) => {
      test.skip(!live, "live API only");
      await setup(page, lang, vp);
      await page.goto("/read");
      await page.getByTestId("sample-asmt10-itc").click();
      await page.locator('a[href$="/reconcile"]').first().click();
      await page.getByRole("button", { name: /Use sample files|सैंपल फाइलें/ }).first().click();
      await expect(page.getByTestId("excess")).toBeVisible({ timeout: 30_000 });
      await page.goBack();
      await page.getByTestId("ask-card").locator("input").fill(q);
      await page.getByTestId("ask-card").locator("button[type=submit]").click();
      await expect(page.getByTestId("ask-trace")).toContainText("interest_if_paid_on", { timeout: 60_000 });
      await expect(page.getByTestId("ask-trace")).toContainText("->");
      await page.getByTestId("ask-card").scrollIntoViewIfNeeded();
      await page.screenshot({ path: `${SHOTS}/r6-p3-${w}-${lang}-ask-tools.png`, fullPage: true });
    });
  }
}

for (const [w, vp] of Object.entries(sizes)) {
  for (const lang of ["en", "hi"]) {
    test(`how it works names the stack and the few-shot prompt (${w}, ${lang})`, async ({ page }) => {
      await setup(page, lang, vp);
      await page.goto("/how-it-works");
      await expect(page.getByText(/stack\/gst-nivaran/).first()).toBeVisible({ timeout: 30_000 });
      await expect(page.getByText(/two worked examples/).first()).toBeVisible();
      await page.screenshot({ path: `${SHOTS}/r6-p3-${w}-${lang}-how-it-works.png`, fullPage: true });
    });
  }
}
