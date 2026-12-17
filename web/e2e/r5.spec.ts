import { expect, test, type Page } from "@playwright/test";
import fs from "fs";
import JSZip from "jszip";
import path from "path";

const SHOTS = path.resolve(__dirname, "../../../.build/screens");
const sizes = { 1440: { width: 1440, height: 900 }, 390: { width: 390, height: 844 } };

const shot = (page: Page, n: string) => page.screenshot({ path: `${SHOTS}/r5-${page.viewportSize()!.width}-${n}.png`, fullPage: true });

async function openSample(page: Page, id: string, heading = "What this means") {
  await page.goto("/read");
  await page.getByTestId(`sample-${id}`).click();
  await expect(page.getByRole("heading", { name: heading })).toBeVisible();
}

for (const [w, vp] of Object.entries(sizes)) {
  test(`ask about this notice (${w})`, async ({ page }) => {
    fs.mkdirSync(SHOTS, { recursive: true });
    await page.setViewportSize(vp);
    await openSample(page, "asmt10-itc");
    const card = page.getByTestId("ask-card");
    await expect(card.getByRole("heading", { name: "Ask about this notice" })).toBeVisible();
    await expect(card.getByRole("button")).toHaveCount(5); // three ready questions, Ask and the microphone
    await card.getByRole("button", { name: "What happens if I ignore it?" }).click();
    const ans = page.getByTestId("ask-answer");
    await expect(ans).toContainText("Section 6");
    await expect(ans.getByRole("link").first()).toContainText("Section 61");
    await card.getByRole("textbox").fill("When must I reply?");
    await card.getByRole("button", { name: "Ask", exact: true }).click();
    await expect(ans).toContainText("30 days");
    await card.scrollIntoViewIfNeeded();
    await shot(page, "ask");
  });

  test(`inbox dashboard (${w})`, async ({ page }) => {
    await page.setViewportSize(vp);
    await openSample(page, "asmt10-itc");
    await openSample(page, "drc01a-itc");
    await openSample(page, "reg17-nonfiling");
    await page.goto("/inbox");
    await expect(page.getByTestId("stat-stake")).toContainText("Rs 1,98,166");
    await expect(page.getByTestId("stat-count")).toContainText("3");
    await expect(page.getByTestId("stat-next")).toContainText(/days? left/);
    await expect(page.getByTestId("status")).toHaveCount(3);
    await expect(page.getByRole("link", { name: "REG-17" }).first()).toBeVisible();
    await expect(page.locator("main li a.text-lg").first()).toHaveText("REG-17");
    await expect(page.getByTestId("overdue-badge")).toHaveCount(0);
    await shot(page, "inbox");

    // an overdue notice gets a badge and the strip turns red
    await page.evaluate(() => {
      const list = JSON.parse(localStorage.getItem("gstn.notices.v1")!);
      list.find((x: { notice: { form: string } }) => x.notice.form === "DRC-01A").notice.reply_due_date = "2026-12-01";
      localStorage.setItem("gstn.notices.v1", JSON.stringify(list));
    });
    await page.reload();
    await expect(page.getByTestId("overdue-badge")).toHaveCount(1);
    await expect(page.locator("main li a.text-lg").first()).toHaveText("DRC-01A");
    await expect(page.getByTestId("stat-next")).toContainText("overdue");
    await shot(page, "inbox-overdue");
  });

  test(`reconcile shows the late claims and the reply step has the CA pack (${w})`, async ({ page }) => {
    await page.setViewportSize(vp);
    await openSample(page, "asmt10-itc");
    await page.getByRole("link", { name: "Find the mismatch" }).first().click();
    await page.getByRole("button", { name: "Use sample files" }).click();
    await expect(page.getByTestId("explains")).toContainText("Explains Rs 66,006 of Rs 66,006");
    await expect(page.getByTestId("late-claims")).toContainText("2 invoices");
    await page.getByTestId("late-claims").scrollIntoViewIfNeeded();
    await shot(page, "reconcile-16-4");

    await page.getByRole("link", { name: "Draft reply" }).last().click();
    await page.getByRole("button", { name: "Create draft" }).click();
    await expect(page.getByTestId("reply-body")).toContainText("66,006");
    await page.getByTestId("ca-pack").scrollIntoViewIfNeeded();
    await shot(page, "reply-ca-pack");
    const [dl] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Download CA pack" }).click()]);
    expect(dl.suggestedFilename()).toMatch(/^gst-nivaran-ASMT-10-ZD\d+\.zip$/);
    const zip = await JSZip.loadAsync(fs.readFileSync((await dl.path())!));
    expect(Object.keys(zip.files).sort()).toEqual(["README.txt", "mismatches.csv", "reply-ASMT-11.pdf", "supplier-messages.txt"]);
    expect(await zip.file("README.txt")!.async("string")).toContain("Reply due:");
    expect((await zip.file("mismatches.csv")!.async("string")).split("\n").length).toBe(1 + 20);
  });
}

test("CA pack for a notice without a reconciliation holds the reply and the README only", async ({ page }) => {
  await openSample(page, "drc01a-itc");
  await page.getByRole("link", { name: "Draft reply" }).last().click();
  await page.getByRole("button", { name: "Create draft" }).click();
  await expect(page.getByTestId("reply-body")).not.toBeEmpty();
  const [dl] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Download CA pack" }).click()]);
  const zip = await JSZip.loadAsync(fs.readFileSync((await dl.path())!));
  expect(Object.keys(zip.files).sort()).toEqual(["README.txt", expect.stringMatching(/^reply-.*\.pdf$/)].sort());
});

test("ask card works in Hindi", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("gstn.lang", "hi"));
  await openSample(page, "drc01a-itc", "इसका मतलब");
  await expect(page.getByRole("heading", { name: "इस नोटिस के बारे में पूछें" })).toBeVisible();
  await page.getByRole("button", { name: "मुझे कब तक जवाब देना है?" }).click();
  await expect(page.getByTestId("ask-answer")).not.toBeEmpty({ timeout: 45_000 });
});
