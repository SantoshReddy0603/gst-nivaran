import { expect, test } from "@playwright/test";

const pages: [string, string][] = [
  ["login", "/login"], ["read", "/read"], ["inbox", "/inbox"], ["match", "/match"], ["draft", "/draft"], ["early", "/early"],
  ["suppliers", "/suppliers"], ["clients", "/clients"], ["how", "/how-it-works"], ["outward", "/outward"],
];

async function noOverflow(page: import("@playwright/test").Page, name: string) {
  const wide = await page.evaluate(() => {
    const vw = document.documentElement.clientWidth;
    const out: string[] = [];
    document.querySelectorAll("body *").forEach((el) => {
      const r = el.getBoundingClientRect();
      if (r.right > vw + 1 && r.width > 0) out.push(`${el.tagName}.${(el.className || "").toString().slice(0, 60)} ${Math.round(r.right)}`);
    });
    return { vw, sw: document.documentElement.scrollWidth, out: out.slice(0, 5) };
  });
  expect(wide.sw, `${name}: ${wide.out.join(" | ")}`).toBeLessThanOrEqual(wide.vw);
}

test("no sideways scroll on a phone", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  for (const [name, url] of pages) {
    await page.goto(url);
    await noOverflow(page, name);
  }
  await page.goto("/read");
  await page.getByTestId("sample-asmt10-itc").click();
  await expect(page.getByRole("heading", { name: "What this means" })).toBeVisible();
  await noOverflow(page, "notice");
  await page.getByTestId("ask-card").getByRole("button", { name: "When must I reply?" }).click();
  await expect(page.getByTestId("ask-answer")).toBeVisible();
  await noOverflow(page, "notice-ask");
  await page.getByRole("link", { name: "Find the mismatch" }).first().click();
  await page.getByRole("button", { name: "Use sample files" }).click();
  await expect(page.getByTestId("explains")).toBeVisible();
  await noOverflow(page, "reconcile");
  await page.getByRole("link", { name: "Draft reply" }).last().click();
  await page.getByRole("button", { name: "Create draft" }).click();
  await expect(page.getByTestId("reply-body")).not.toBeEmpty();
  await noOverflow(page, "reply");
});
