import { expect, test } from "@playwright/test";

// against a build without forced mocks (E2E_URL) there is no API: the network errors are real
const noApi = !!process.env.E2E_URL;

async function openSample(page: import("@playwright/test").Page, id = "asmt10-itc") {
  await page.goto("/");
  await page.getByTestId(`sample-${id}`).click();
  await page.waitForURL(/\/notice\//);
}

test.describe("mock build", () => {
  test.skip(noApi, "mocks only");

  test("sample shows the recorded label and Run live swaps in a timed live answer", async ({ page }) => {
    await openSample(page);
    await expect(page.getByTestId("chip-recorded")).toBeVisible();
    await expect(page.getByTestId("offline-note")).toHaveCount(0);
    await page.getByTestId("run-live").click();
    await expect(page.getByTestId("live-info")).toContainText(/Live answer from gemma-4-31b-it in \d+\.\d s/);
    await expect(page.getByTestId("chip-recorded")).toHaveCount(0);
  });

  test("the fake notice has no Run live button", async ({ page }) => {
    await openSample(page, "fake-notice");
    await expect(page.getByTestId("fake-warning")).toBeVisible();
    await expect(page.getByTestId("run-live")).toHaveCount(0);
  });

  test("scanned pages warning appears when some pages were not read", async ({ page }) => {
    await openSample(page);
    await expect(page.getByTestId("pages-warn")).toHaveCount(0);
    await page.evaluate(() => {
      const all = JSON.parse(localStorage.getItem("gstn.notices.v1")!);
      all[0].notice.pages_read = 2;
      all[0].notice.pages_total = 5;
      localStorage.setItem("gstn.notices.v1", JSON.stringify(all));
    });
    await page.reload();
    await expect(page.getByTestId("pages-warn")).toContainText("Only 2 of 5 pages were read");
  });

  test("an upload over 4 MB is refused before it is sent", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByText("Up to 4 MB in total.").first()).toBeVisible();
    await page.getByTestId("notice-file").setInputFiles({ name: "big.pdf", mimeType: "application/pdf", buffer: Buffer.alloc(5 * 1024 * 1024, 1) });
    await expect(page.getByText(/too large/i)).toBeVisible();
    await expect(page).toHaveURL(/\/$/);
  });

  test("the reconcile page checks the total size of its files", async ({ page }) => {
    await openSample(page);
    await page.goto(page.url() + "/reconcile");
    await page.getByTestId("gstr2b-input").setInputFiles({ name: "a.json", mimeType: "application/json", buffer: Buffer.alloc(3 * 1024 * 1024, 32) });
    await page.getByTestId("register-input").setInputFiles({ name: "r.csv", mimeType: "text/csv", buffer: Buffer.alloc(2 * 1024 * 1024, 32) });
    await page.getByRole("button", { name: /Find the mismatch/i }).click();
    await expect(page.getByText(/too large/i)).toBeVisible();
  });

  test("the hero preview is a button that opens the ASMT-10 sample", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");
    const hero = page.getByTestId("hero-preview");
    await expect(hero).toHaveAttribute("aria-label", /Open this sample/);
    await expect(hero).toContainText("Open this sample");
    await hero.focus();
    await page.keyboard.press("Enter");
    await page.waitForURL(/\/notice\//);
    await expect(page.getByTestId("chip-recorded")).toBeVisible();
  });
});

test.describe("build without mocks, API unreachable", () => {
  test.skip(!noApi, "needs E2E_URL");

  test("a sample falls back to the recording with an offline note", async ({ page }) => {
    await page.route("**/localhost:8000/**", (r) => r.abort());
    await openSample(page);
    await expect(page.getByTestId("offline-note")).toBeVisible();
    await expect(page.getByTestId("chip-recorded")).toBeVisible();
  });

  test("an own notice gets an error with retry, not the sample's text", async ({ page }) => {
    await page.route("**/localhost:8000/**", (r) => r.abort());
    await openSample(page);
    await page.evaluate(() => {
      const all = JSON.parse(localStorage.getItem("gstn.notices.v1")!);
      delete all[0].sampleId;
      all[0].explanations = {};
      localStorage.setItem("gstn.notices.v1", JSON.stringify(all));
    });
    await page.reload();
    await expect(page.getByRole("button", { name: /retry|try again/i })).toBeVisible();
    await expect(page.getByText("Notice for intimation of discrepancies")).toHaveCount(0);
    await expect(page.getByTestId("offline-note")).toHaveCount(0);
  });
});
