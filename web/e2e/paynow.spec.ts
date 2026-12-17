import { expect, test } from "@playwright/test";

for (const [w, h] of [[1440, 900], [390, 844]]) {
  test(`unticking an invoice lowers Pay now and the to-do line (${w})`, async ({ page }) => {
    await page.setViewportSize({ width: w, height: h });
    await page.goto("/read");
    await page.getByTestId("sample-asmt10-itc").click();
    await page.getByRole("link", { name: "Find the mismatch" }).first().click();
    await page.getByRole("button", { name: "Use sample files" }).click();
    await expect(page.getByTestId("pay-now")).toBeVisible({ timeout: 20_000 });
    const total = async () => (await page.getByTestId("todo-pay").textContent()) ?? "";
    const before = await total();
    const sum = /[\d,]+\.\d\d/.exec(before)![0];
    if (!process.env.E2E_URL) expect(sum).toBe("1,01,422.86"); // a live API adds interest up to today
    const offset = page.getByTestId("pay-offset");
    await expect(offset).toContainText("11,067.50"); // late claims, above the Rs 66,006 in the notice
    const box = page.getByTestId("pay-accept").locator("visible=true").first();
    await box.uncheck();
    const after = await total();
    expect(after).not.toEqual(before);
    await expect(page.getByTestId("pay-now")).not.toContainText(sum);
    await box.check();
    expect(await total()).toEqual(before);
  });
}
