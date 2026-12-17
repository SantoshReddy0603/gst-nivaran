import { expect, test, type Page } from "@playwright/test";
import fs from "fs";

const setProfile = (page: Page, p: object) =>
  page.addInitScript((v) => localStorage.setItem("gstn.profile", v), JSON.stringify(p));

const owner = { role: "owner", name: "Asha Traders" };
const ca = { role: "ca", name: "Demo and Co" };

test("a first visit goes to login, and a business owner lands on the dashboard", async ({ page }) => {
  await page.goto("/");
  await page.waitForURL(/\/login$/);
  await page.getByLabel("Your name or business").fill("Asha Traders");
  await page.locator("#gstin").fill("29ABC");
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.locator("#gstin-bad")).toBeVisible();
  await page.locator("#gstin").fill("");
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Asha Traders");
  await expect(page.getByRole("link", { name: "Clients" })).toHaveCount(0);
  await page.reload();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Asha Traders");
});

test("a guest opens the sample notice straight away", async ({ page }) => {
  await page.goto("/login");
  await page.getByTestId("guest").click();
  await page.waitForURL(/\/notice\//);
  await expect(page.getByRole("heading", { name: "What this means" })).toBeVisible();
  await expect(page.getByTestId("who")).toContainText("Guest");
  await page.goto("/");
  await expect(page.getByTestId("attention").getByRole("link")).toHaveCount(1);
});

test("pages opened by a link need no login", async ({ page }) => {
  for (const p of ["/read", "/how-it-works", "/early", "/outward"]) {
    await page.goto(p);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    expect(new URL(page.url()).pathname).toBe(p);
  }
});

test("a CA sees the notices grouped by client, the nearest deadline first", async ({ page }) => {
  await page.goto("/login");
  await page.getByText("CA or tax consultant").click();
  await expect(page.locator("#gstin")).toHaveCount(0);
  await page.getByLabel("Your name or business").fill("Demo and Co");
  await page.getByRole("button", { name: "Continue" }).click();
  await page.waitForURL(/\/clients$/);
  await page.getByTestId("demo-clients").click();
  const cards = page.getByTestId("clients").locator("> li");
  await expect(cards).toHaveCount(3, { timeout: 20_000 });
  const days = (await page.getByTestId("clients").innerText()).match(/\d+(?= days? left)/g)!.map(Number);
  expect(days[0]).toBe(Math.min(...days));
  const [csv] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: /CSV/ }).click()]);
  expect(fs.readFileSync(await csv.path(), "utf8").trim().split("\n").length).toBeGreaterThanOrEqual(4);
});

test("early warning: the sample purchases would bring a notice", async ({ page }) => {
  await setProfile(page, owner);
  await page.goto("/early");
  await page.getByRole("button", { name: /sample/i }).click();
  await expect(page.getByTestId("early-result")).toHaveAttribute("data-level", "risk");
  await expect(page.getByTestId("early-result")).toContainText("DRC-01C");
  await expect(page.getByTestId("early-late")).toContainText("Rs 11,067.50");
  const email = page.getByTestId("early-suppliers").getByRole("link", { name: "Email" }).first();
  expect(await email.getAttribute("href")).toMatch(/^mailto:\?subject=/);

  await page.locator("main").getByRole("link", { name: "Supplier risk" }).click();
  const rows = page.getByTestId("supplier-risk").locator("> li");
  await expect(rows.nth(1)).toBeVisible();
  await expect(page.getByTestId("sup-count")).toContainText(String(await rows.count()));
  const amounts = (await rows.locator("p.text-lg").allInnerTexts()).map((x) => Number(x.replace(/[^\d.]/g, "").replace(/^\./, "")));
  expect(amounts).toEqual([...amounts].sort((a, b) => b - a));
});

test("the tools open on a notice picked from the list", async ({ page }) => {
  await setProfile(page, owner);
  await page.goto("/read");
  await page.getByTestId("sample-asmt10-itc").click();
  await page.waitForURL(/\/notice\//);
  await page.goto("/match");
  await page.getByTestId("pick").getByRole("link").first().click();
  await page.waitForURL(/\/reconcile$/);
  await page.goto("/draft");
  await page.getByTestId("pick").getByRole("link").first().click();
  await page.waitForURL(/\/reply$/);
});

test("a spoken question is sent and answered", async ({ page }) => {
  await page.addInitScript(() => {
    class Fake {
      lang = "";
      onresult: ((e: unknown) => void) | null = null;
      onend: (() => void) | null = null;
      start() {
        setTimeout(() => {
          if (!(window as unknown as { silent?: boolean }).silent) this.onresult?.({ results: [[{ transcript: "When must I reply?" }]] });
          this.onend?.();
        }, 300);
      }
      abort() { this.onend?.(); }
    }
    Object.assign(window, { SpeechRecognition: Fake, webkitSpeechRecognition: Fake });
    // like Chrome and Edge, the voice list is empty until the browser has loaded it
    const synth = new EventTarget() as EventTarget & Record<string, unknown>;
    const spoken: string[] = [];
    let voices: unknown[] = [];
    Object.assign(window, {
      spoken,
      loadVoices: () => { voices = [{ lang: "en-IN", name: "Test", localService: false }]; synth.dispatchEvent(new Event("voiceschanged")); },
      SpeechSynthesisUtterance: class { constructor(public text: string) {} },
    });
    Object.assign(synth, { getVoices: () => voices, cancel() {}, speak(u: { text: string }) { spoken.push(u.text); } });
    Object.defineProperty(window, "speechSynthesis", { value: synth, configurable: true });
  });
  await page.goto("/read");
  await page.getByTestId("sample-asmt10-itc").click();
  const card = page.getByTestId("ask-card");
  await expect(card.getByText(/Google/)).toBeVisible();
  await page.getByTestId("ask-voice").click();
  await expect(page.getByTestId("ask-voice")).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByTestId("ask-answer")).toBeVisible();
  const spoken = () => page.evaluate(() => (window as unknown as { spoken: string[] }).spoken.length);
  expect(await spoken()).toBe(0);
  await page.evaluate(() => (window as unknown as { loadVoices: () => void }).loadVoices());
  await expect.poll(spoken).toBe(1);
  await expect(page.getByTestId("ask-answer").getByRole("button", { name: "Stop" })).toBeVisible();
  await page.evaluate(() => Object.assign(window, { silent: true }));
  await page.getByTestId("ask-voice").click();
  await expect(card.getByText(/could not hear/i)).toBeVisible();
});

test("the phone menu opens every page and closes after a choice", async ({ page }) => {
  await setProfile(page, ca);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await page.getByRole("button", { name: "More" }).click();
  const menu = page.getByRole("dialog");
  await expect(menu.getByRole("link", { name: "Clients" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(menu).toHaveCount(0);
  await page.getByRole("button", { name: "More" }).click();
  await menu.getByRole("link", { name: "Supplier risk" }).click();
  await page.waitForURL(/\/suppliers$/);
  await expect(menu).toHaveCount(0);
});
