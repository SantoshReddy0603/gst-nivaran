import { expect, test } from "@playwright/test";

for (const [w, h] of [[1440, 900], [390, 844]]) {
  test(`unticking an invoice lowers Pay now and the to-do line (${w})`, async ({ page }) => {
    await page.setViewportSize({ width: w, height: h });
    await page.goto("/");
    await page.getByTestId("sample-asmt10-itc").click();
    await page.getByRole("link", { name: "Find the mismatch" }).first().click();
    await page.getByRole("button", { name: "Use sample files" }).click();
    await expect(page.getByTestId("pay-now")).toBeVisible();
    const total = async () => (await page.getByTestId("todo-pay").textContent()) ?? "";
    const before = await total();
    expect(before).toContain("1,01,422.86");
    const box = page.getByTestId("pay-accept").locator("visible=true").first();
    await box.uncheck();
    const after = await total();
    expect(after).not.toEqual(before);
    await expect(page.getByTestId("pay-now")).not.toContainText("1,01,422.86");
    await box.check();
    expect(await total()).toEqual(before);
  });
}
