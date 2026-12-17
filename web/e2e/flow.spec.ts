import { expect, test } from "@playwright/test";
import fs from "fs";
import path from "path";

const SHOTS = path.resolve(__dirname, "../../.build/screens");
const sizes = { phone: { width: 390, height: 844 }, desktop: { width: 1440, height: 900 } };

for (const [name, vp] of Object.entries(sizes)) {
  test(`sample flow (${name})`, async ({ page }) => {
    fs.mkdirSync(SHOTS, { recursive: true });
    await page.setViewportSize(vp);
    const shot = (n: string) => page.screenshot({ path: `${SHOTS}/${name}-${n}.png`, fullPage: true });

    await page.goto("/read");
    await expect(page.getByRole("heading", { level: 1 })).toContainText("Read a notice");
    await shot("1-home");

    await page.getByTestId("sample-asmt10-itc").click();
    await expect(page).toHaveURL(/\/notice\/\w+$/);
    await expect(page.getByText("Rs 66,006").first()).toBeVisible();
    await expect(page.getByRole("heading", { name: "What this means" })).toBeVisible();
    await expect(page.getByTestId("days-left").first()).toContainText(/days? left/);
    const [ics] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Add to calendar" }).click()]);
    expect(ics.suggestedFilename()).toMatch(/\.ics$/);
    await shot("2-notice");

    await page.getByRole("button", { name: "Looks wrong? Edit" }).click();
    await page.getByLabel("Reference no.").fill("ZD2905250099999");
    await shot("2b-notice-edit");
    await page.getByRole("button", { name: "Done" }).click();
    await expect(page.getByText("ZD2905250099999")).toBeVisible();

    await page.getByRole("link", { name: "Find the mismatch" }).first().click();
    await page.getByRole("button", { name: "Use sample files" }).click();
    await expect(page.getByTestId("explains")).toContainText("Explains Rs 66,006 of Rs 66,006");
    await expect(page.getByTestId("chip-missing_in_2b")).toContainText("(9)");
    await page.getByTestId("chip-missing_in_2b").click();
    await shot("3-reconcile");
    await expect(page.locator('a[href^="https://wa.me/?text="]').first()).toBeVisible();
    const [csv] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Download CSV" }).click()]);
    expect(csv.suggestedFilename()).toBe("reconciliation.csv");

    await page.getByRole("link", { name: "Draft reply" }).last().click();
    await page.getByRole("button", { name: "Create draft" }).click();
    await expect(page.getByTestId("reply-body")).toContainText("66,006");
    await expect(page.getByText("Draft for review with your CA before filing.").first()).toBeVisible();
    await shot("4-reply");
    await page.getByRole("button", { name: "Download PDF" }).click();
    await expect(page.getByText("Fill in the authorised signatory")).toBeVisible();
    await page.getByLabel("Authorised signatory").fill("A. Kumar, Proprietor");
    await page.getByLabel("Address").fill("12 Market Road, Pune");
    const [pdf] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Download PDF" }).click()]);
    expect(pdf.suggestedFilename()).toMatch(/\.pdf$/);

    await page.locator("main").getByRole("link", { name: "My notices", exact: true }).click();
    await expect(page.getByTestId("status").first()).toHaveText("Reply drafted");
    await page.getByRole("button", { name: "Mark as filed" }).click();
    await expect(page.getByTestId("status").first()).toHaveText("Filed");
    await shot("5-inbox");

    if (name === "phone") await page.getByRole("button", { name: "More" }).click();
    await page.getByRole("link", { name: "How it works" }).click();
    await expect(page.getByText("Held-out set of 60 notices")).toBeVisible();
    await shot("6-how");

    await page.goto("/inbox");
    await page.getByRole("button", { name: /^Delete/ }).click();
    await expect(page.getByText("No notices yet")).toBeVisible();
  });
}

test("language persists and Hindi chrome", async ({ page }) => {
  await page.goto("/login");
  await page.locator("#lang").selectOption("hi");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("GST नोटिस");
  await page.locator("#lang").selectOption("kn");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("GST ನೋಟಿಸ್");
  await page.locator("#lang").selectOption("hi");
  await page.reload();
  await expect(page.locator("#lang")).toHaveValue("hi");
});

test("DRC-01A sample skips the mismatch step", async ({ page }) => {
  await page.goto("/read");
  await page.getByTestId("sample-drc01a-itc").click();
  await expect(page.getByRole("heading", { name: "What this means" })).toBeVisible();
  await expect(page.getByRole("link", { name: /Find the mismatch/ })).toHaveCount(0);
  await page.getByRole("link", { name: "Draft reply" }).last().click();
  await page.getByRole("button", { name: "Create draft" }).click();
  await expect(page.getByTestId("reply-body")).not.toBeEmpty();
});

test("reply states supplier facts only when the user confirms them", async ({ page }) => {
  await page.goto("/read");
  await page.getByTestId("sample-asmt10-itc").click();
  await page.getByRole("link", { name: /Find the mismatch/ }).first().click();
  await page.getByRole("button", { name: "Use sample files" }).click();
  await expect(page.getByTestId("explains")).toBeVisible();
  await page.getByRole("link", { name: "Draft reply" }).last().click();
  const boxes = page.getByTestId("confirmations").getByRole("checkbox");
  await expect(boxes).toHaveCount(2);
  await expect(boxes.first()).not.toBeChecked();
  await page.getByRole("button", { name: "Create draft" }).click();
  const body = page.getByTestId("reply-body");
  await expect(body).toContainText("section 75(4)");
  await expect(body).not.toContainText("written to each supplier");
  await boxes.nth(1).check();
  await page.getByRole("button", { name: "Draft again" }).click();
  await expect(body).toContainText("written to each supplier");
});

test("share link opens read-only for the CA without any server call", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  const calls: string[] = [];
  page.on("request", (r) => calls.push(r.url()));
  await page.goto("/read");
  await page.getByTestId("sample-asmt10-itc").click();
  await page.getByRole("link", { name: "Find the mismatch" }).first().click();
  await page.getByRole("button", { name: "Use sample files" }).click();
  await expect(page.getByTestId("explains")).toBeVisible();
  await page.getByRole("link", { name: "Draft reply" }).last().click();
  await page.getByRole("button", { name: "Create draft" }).click();
  await expect(page.getByTestId("reply-body")).toContainText("66,006");
  await page.getByTestId("share-copy").click();
  await expect(page.getByTestId("share-copy")).toContainText("Copied");
  const url = await page.evaluate(() => navigator.clipboard.readText());
  expect(url).toMatch(/\/share#d=[\w-]+$/);
  expect(url.length).toBeLessThan(6000);

  // a fresh page with no local data opens the link
  const ca = await context.newPage();
  ca.on("request", (r) => calls.push(r.url()));
  await ca.goto(url);
  await expect(ca.getByTestId("share-notice")).toContainText("ASMT-10");
  await expect(ca.getByTestId("share-notice")).toContainText("Rs 66,006");
  await expect(ca.getByTestId("share-explains")).toContainText("Explains Rs 66,006 of Rs 66,006");
  await expect(ca.getByTestId("share-rows").locator("tr")).toHaveCount(20);
  await expect(ca.getByTestId("share-draft")).toContainText("66,006");
  expect(calls.some((c) => c.includes("#d="))).toBe(false);

  const bad = await context.newPage();
  await bad.goto("/share#d=not-a-real-payload");
  await expect(bad.getByText("This link looks incomplete or damaged")).toBeVisible();
});

test("batch supplier follow-ups are tracked and shown in the inbox", async ({ page }) => {
  await page.goto("/read");
  await page.getByTestId("sample-asmt10-itc").click();
  await page.getByRole("link", { name: "Find the mismatch" }).first().click();
  await page.getByRole("button", { name: "Use sample files" }).click();
  await expect(page.getByTestId("explains")).toBeVisible();
  const [all] = await Promise.all([page.waitForEvent("download"), page.getByTestId("download-all").click()]);
  expect(all.suggestedFilename()).toBe("supplier-messages.txt");
  const sent = page.locator('[data-testid^="sent-"]');
  const total = await sent.count();
  expect(total).toBeGreaterThan(1);
  await sent.first().click();
  await expect(sent.first()).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByLabel("Follow up by")).toHaveCount(1);
  await page.getByRole("link", { name: "My notices", exact: true }).click();
  await expect(page.getByTestId("followups")).toContainText(`1 of ${total} suppliers messaged`);
  await page.reload();
  await expect(page.getByTestId("followups")).toContainText("next follow-up");
});

test("outward check: sample shows short-paid months", async ({ page }) => {
  await page.goto("/read");
  await page.getByRole("link", { name: "Check outward tax" }).first().click();
  await expect(page).toHaveURL(/\/outward$/);
  await expect(page.getByRole("heading", { level: 1 })).toContainText("GSTR-1 vs GSTR-3B");
  await page.getByRole("button", { name: "Try sample files" }).click();
  await expect(page.getByTestId("short-total")).toHaveText("Rs 36,000");
  await expect(page.getByTestId("excess-total")).toHaveText("Rs 1,000");
  const rows = page.getByTestId("outward-rows").locator("tr");
  await expect(rows).toHaveCount(6);
  await expect(rows.nth(3)).toContainText("Jul 2025");
  await expect(rows.nth(3)).toContainText("Short paid");
  const [f] = await Promise.all([page.waitForEvent("download"), page.getByTestId("outward-template").click()]);
  expect(f.suggestedFilename()).toBe("outward-template.csv");
});

test("Hindi notice page translates title, discrepancy, deadline and month", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("gstn.lang", "hi"));
  await page.goto("/read");
  await page.getByTestId("sample-asmt10-itc").click();
  await expect(page.getByText("स्क्रूटनी के बाद रिटर्न में विसंगतियों की सूचना का नोटिस")).toBeVisible();
  await expect(page.getByText("नोटिस मिलने के 30 दिन के भीतर")).toBeVisible();
  await expect(page.getByText("GSTR-2B में उपलब्ध ITC से अधिक है")).toBeVisible();
  await expect(page.getByText(/\d+ जन॰ 2027/).first()).toBeVisible();
  await expect(page.getByTestId("days-left").first()).not.toContainText(/days? left/);
  await page.getByRole("link", { name: "Find the mismatch" }).or(page.locator('a[href$="/reconcile"]').first()).first().click();
  await expect(page.getByText("कोई फाइल नहीं चुनी गई").first()).toBeVisible();
});

test("home privacy line is honest and the stat has no unsourced claim", async ({ page }) => {
  await page.goto("/read");
  await expect(page.getByText("Nothing is stored on our servers. Notice text is sent to an AI model only to read and explain it.").first()).toBeVisible();
  await page.goto("/login");
  await expect(page.getByTestId("impact")).not.toContainText("most common cause");
  await expect(page.getByText("never leaves this session")).toHaveCount(0);
});

test("missing deadline shows an add-it prompt that opens the edit form", async ({ page }) => {
  await page.goto("/read");
  await page.getByTestId("sample-asmt10-itc").click();
  await expect(page.getByTestId("key-found")).toContainText("of 7 key details found");
  await page.getByRole("button", { name: "Looks wrong? Edit" }).click();
  await page.getByLabel("Reply due").fill("");
  await page.getByLabel("Interest", { exact: true }).fill("");
  await page.getByRole("button", { name: "Done" }).click();
  await expect(page.getByTestId("days-left")).toHaveCount(0);
  await page.getByRole("button", { name: "Deadline not found. Add it" }).click();
  await expect(page.getByLabel("Reply due")).toBeVisible();
  await page.getByLabel("Reply due").fill("2027-01-20");
  await page.getByRole("button", { name: "Done" }).click();
  await expect(page.getByTestId("days-left").first()).toContainText(/days? left/);
  await expect(page.getByText("Not stated").first()).toBeVisible();
});

test("DRC-01C goes to the mismatch with interest, supplier risk and an issues-first list", async ({ page }) => {
  const shot = (n: string) => page.screenshot({ path: `${SHOTS}/${page.viewportSize()!.width}-${n}.png`, fullPage: true });
  await page.goto("/read");
  await page.getByTestId("sample-drc01c-itc").click();
  await expect(page.getByText("DRC-01C").first()).toBeVisible();
  await expect(page.getByRole("heading", { name: "What this means" })).toBeVisible();
  await shot("drc01c-notice");
  await page.getByRole("link", { name: "Find the mismatch" }).first().click();
  await page.getByRole("button", { name: "Use sample files" }).click();
  await expect(page.getByTestId("explains")).toBeVisible();
  const issues = page.getByTestId("chip-issues");
  await expect(issues).toHaveAttribute("aria-pressed", "true");
  await expect(issues).toContainText("(20)");
  await expect(page.getByTestId("invoice-rows").locator("tr").first()).not.toContainText("Matched");
  await expect(page.getByTestId("interest")).toContainText("18% a year (Section 50(3))");
  await expect(page.getByTestId("interest")).toContainText("Interest applies only if this ITC was used to pay tax");
  await expect(page.getByTestId("interest")).toContainText("Pay in 30 days");
  await expect(page.getByText(/(High|Medium|Low) risk/).first()).toBeVisible();
  await shot("drc01c-reconcile");
});

test("DRC-01B goes to the GSTR-1 vs GSTR-3B check", async ({ page }) => {
  await page.goto("/read");
  await page.getByTestId("sample-drc01b-outward").click();
  await expect(page.getByText("DRC-01B").first()).toBeVisible();
  await expect(page.getByRole("link", { name: "Find the mismatch" })).toHaveCount(0);
  await page.screenshot({ path: `${SHOTS}/${page.viewportSize()!.width}-drc01b-notice.png`, fullPage: true });
  await page.getByRole("link", { name: "Check GSTR-1 against GSTR-3B" }).click();
  await expect(page.getByTestId("short-total")).toHaveText("Rs 36,000");
  await page.screenshot({ path: `${SHOTS}/${page.viewportSize()!.width}-drc01b-outward.png`, fullPage: true });
});
