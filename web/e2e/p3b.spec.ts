import { expect, test, type Page } from "@playwright/test";
import fs from "fs";
import path from "path";

const SHOTS = path.resolve(__dirname, "../../../.build/screens");
const sizes = { 1440: { width: 1440, height: 900 }, 390: { width: 390, height: 844 } };

async function setup(page: Page, lang: string, vp: { width: number; height: number }) {
  fs.mkdirSync(SHOTS, { recursive: true });
  await page.setViewportSize(vp);
  await page.addInitScript((l) => localStorage.setItem("gstn.lang", l), lang);
}

for (const [w, vp] of Object.entries(sizes)) {
  for (const lang of ["en", "hi"]) {
    test(`compare readers shows wrong fields in red and the score (${w}, ${lang})`, async ({ page }) => {
      await setup(page, lang, vp);
      let live = 0;
      page.on("request", (r) => { if (/\/api\/(notice|reply)/.test(r.url())) live++; });
      await page.goto("/how-it-works");
      const cmp = page.getByTestId("compare");
      await expect(cmp).toBeVisible();
      await expect(cmp.locator("[data-ok='no']").first()).toBeVisible();
      await expect(cmp.locator("[data-ok='no']").first()).toHaveClass(/text-red-700/);
      await expect(cmp).toContainText("/ 22");
      expect(live).toBe(0);
      await cmp.scrollIntoViewIfNeeded();
      await page.screenshot({ path: `${SHOTS}/r6-p3b-${w}-${lang}-compare.png`, fullPage: true });
    });

    test(`adaption page lists datasets, judge scores and the artifact map (${w}, ${lang})`, async ({ page }) => {
      await setup(page, lang, vp);
      await page.goto("/how-it-works");
      await page.getByRole("main").locator('a[href="/adaption"]').first().click();
      await expect(page.getByTestId("stack-id")).toContainText("a41d1eff-1068-4843-b652-24f806786781");
      await expect(page.getByTestId("judge-all")).toContainText("/ 10");
      await expect(page.getByTestId("ask-eval")).toContainText("15");
      // no page-wide sideways cut: wide tables scroll inside their own box
      const over = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      expect(over).toBeLessThanOrEqual(1);
      await page.screenshot({ path: `${SHOTS}/r6-p3b-${w}-${lang}-adaption.png`, fullPage: true });
    });
  }
}

test("how it works tables scroll sideways at 390 px instead of being cut", async ({ page }) => {
  await setup(page, "en", sizes[390]);
  await page.goto("/how-it-works");
  const over = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(over).toBeLessThanOrEqual(1);
  const scrolls = await page.locator("main table").evaluateAll((ts) =>
    ts.every((t) => t.parentElement!.scrollWidth >= t.parentElement!.clientWidth && getComputedStyle(t.parentElement!).overflowX === "auto"));
  expect(scrolls).toBe(true);
});
