import { expect, test, type Page } from "@playwright/test";
import path from "path";

// feature check against the live API: every sample, uploads, read aloud, all eight languages, 390 px layout
const live = !!process.env.E2E_URL;
const SAMPLES = ["asmt10-itc", "drc01a-itc", "reg17-nonfiling", "drc01-scn", "drc01c-itc", "drc01b-outward", "fake-notice"];
const LANGS = ["en", "hi", "kn", "ta", "te", "mr", "gu", "bn"];
const SAMPLE_DIR = path.resolve(__dirname, "../../api/samples");
const FIX = path.resolve(__dirname, "fixtures");
const phone = { width: 390, height: 844 };

function watch(page: Page) {
  const errs: string[] = [];
  page.on("pageerror", (e) => errs.push(e.message));
  page.on("console", (m) => { if (m.type() === "error" && !/Failed to load resource/.test(m.text())) errs.push(m.text()); });
  return errs;
}

async function noOverflow(page: Page) {
  const over = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(over).toBeLessThanOrEqual(1);
}

test.describe("live feature check", () => {
  test.skip(!live, "needs the live API");
  test.setTimeout(120_000);

  for (const id of SAMPLES) {
    test(`sample ${id} opens, explains and fits a phone`, async ({ page }) => {
      const errs = watch(page);
      await page.setViewportSize(phone);
      await page.goto("/read");
      await page.getByTestId(`sample-${id}`).click();
      await expect(page).toHaveURL(/\/notice\/\w+$/);
      await expect(page.getByRole("heading", { name: "What this means" })).toBeVisible({ timeout: 30_000 });
      await expect(page.getByTestId("authenticity")).toBeVisible();
      if (id === "fake-notice") await expect(page.getByTestId("authenticity")).toContainText(/not|fake|portal/i);
      await expect(page.getByRole("button", { name: "Read aloud" })).toBeVisible();
      await noOverflow(page);
      expect(errs).toEqual([]);
    });
  }

  test("read aloud speaks the explanation and can be stopped", async ({ page }) => {
    await page.addInitScript(() => {
      const spoken: string[] = [];
      (window as unknown as { spoken: string[] }).spoken = spoken;
      class U { text: string; lang = ""; rate = 1; onend: (() => void) | null = null; onerror: (() => void) | null = null; constructor(t: string) { this.text = t; } }
      (window as unknown as { SpeechSynthesisUtterance: unknown }).SpeechSynthesisUtterance = U;
      Object.defineProperty(window, "speechSynthesis", { value: { getVoices: () => [], addEventListener() {}, removeEventListener() {}, cancel() {}, speak(u: U) { spoken.push(u.text); } }, configurable: true });
    });
    await page.goto("/read");
    await page.getByTestId("sample-asmt10-itc").click();
    await page.getByRole("button", { name: "Read aloud" }).click();
    await expect(page.getByRole("button", { name: "Stop" })).toBeVisible();
    expect(await page.evaluate(() => (window as unknown as { spoken: string[] }).spoken.join(" "))).toContain("66,006");
  });

  const uploads: [string, string, RegExp][] = [
    ["own PDF", path.join(FIX, "own-notice.pdf"), /./],
    ["photo of a notice", path.join(SAMPLE_DIR, "asmt10-itc/notice_photo.jpg"), /ASMT-10/],
    ["text PDF of a DRC-07 order", path.join(FIX, "drc07-order.pdf"), /DRC-07/],
    ["scanned PDF of a DRC-07 order", path.join(FIX, "scanned-drc07.pdf"), /DRC-07/],
  ];
  for (const [name, file, form] of uploads) {
    test(`upload: ${name}`, async ({ page }) => {
      const errs = watch(page);
      await page.goto("/read");
      await page.getByTestId("notice-file").setInputFiles(file);
      await expect(page).toHaveURL(/\/notice\/\w+$/, { timeout: 90_000 });
      await expect(page.getByRole("heading", { name: "What this means" })).toBeVisible({ timeout: 60_000 });
      await expect(page.locator("main")).toContainText(form, { timeout: 60_000 });
      expect(errs).toEqual([]);
    });
  }

  test("DRC-07 shows the appeal date, the order-date note and the pre-deposit", async ({ page }) => {
    await page.goto("/read");
    await page.getByTestId("notice-file").setInputFiles(path.join(FIX, "drc07-order.pdf"));
    await expect(page.getByRole("heading", { name: "What this means" })).toBeVisible({ timeout: 60_000 });
    await expect(page.getByText(/10 April 2027|10 Apr 2027/).first()).toBeVisible({ timeout: 60_000 });
    await expect(page.getByText(/date the order is communicated/i).first()).toBeVisible();
    await expect(page.getByText(/Rs 20 crore/).first()).toBeVisible();
  });

  test("reconcile with an uploaded register and GSTR-2B explains the notice amount", async ({ page }) => {
    await page.goto("/read");
    await page.getByTestId("sample-asmt10-itc").click();
    await page.getByRole("link", { name: "Find the mismatch" }).first().click();
    await page.getByTestId("register-input").setInputFiles(path.join(SAMPLE_DIR, "asmt10-itc/purchase_register.xlsx"));
    await page.getByTestId("gstr2b-input").setInputFiles(path.join(SAMPLE_DIR, "asmt10-itc/gstr2b.json"));
    await page.locator("form button[type=submit]").click();
    await expect(page.getByTestId("explains")).toContainText("Explains Rs 66,006 of Rs 66,006", { timeout: 60_000 });
    await expect(page.getByTestId("interest")).toBeVisible();
    await expect(page.getByTestId("ims")).toBeVisible();
    await expect(page.getByTestId("supplier-message").first()).toBeVisible();
    const [csv] = await Promise.all([page.waitForEvent("download"), page.getByTestId("ims-csv").click()]);
    expect(csv.suggestedFilename()).toMatch(/\.csv$/);
  });

  for (const lang of LANGS) {
    test(`language ${lang} renders with no missing or raw keys`, async ({ page }) => {
      const errs = watch(page);
      await page.addInitScript((l) => localStorage.setItem("gstn.lang", l), lang);
      await page.setViewportSize(phone);
      const bad = (txt: string) => txt.match(/\b[a-z]+[A-Z][A-Za-z]+\b/g)?.filter((w) => !/^(iPhone|WhatsApp|GSTIN|GSTR|eGov|DigiLocker|IGST|CGST|SGST|PDF|ASMT|DRC)/.test(w)) ?? [];
      const pages = ["/login", "/read", "/how-it-works", "/adaption", "/inbox", "/outward", "/match", "/draft", "/early", "/suppliers", "/clients"];
      for (const p of pages) {
        await page.goto(p);
        await page.waitForLoadState("networkidle");
        const txt = await page.locator("main").innerText();
        expect(bad(txt), p).toEqual([]);
        expect(txt).not.toMatch(/undefined|\[object|NaN/);
        await noOverflow(page);
      }
      for (const id of ["asmt10-itc", "drc01-scn", "fake-notice"]) {
        await page.goto("/read");
        await page.getByTestId(`sample-${id}`).click();
        await expect(page.getByTestId("authenticity")).toBeVisible({ timeout: 30_000 });
        if (id === "fake-notice") await expect(page.getByTestId("days-left")).toHaveCount(0); // a fake notice gets no countdown
        else await expect(page.getByTestId("days-left").first().or(page.getByTestId("time-limit")).first()).toBeVisible();
        const txt = await page.locator("main").innerText();
        expect(bad(txt), id).toEqual([]);
        expect(txt).not.toMatch(/undefined|\[object|NaN/);
        if (lang !== "en") expect(txt).toMatch(/[^\x00-\x7F]{3}/);
        await noOverflow(page);
      }
      expect(errs).toEqual([]);
    });
  }
});
