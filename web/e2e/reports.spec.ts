import { expect, test } from "@playwright/test";
import { login } from "./helpers";

test("owner files evidence and checks the activity log", async ({ page }) => {
  const tag = Date.now();
  await login(page, "owner@demo.test");
  await page.getByRole("link", { name: "Audit & reports" }).click();

  await page.getByLabel("Title").fill(`Mailer DPA ${tag}`);
  await page.locator("#evduty").selectOption("processors");
  await page.locator("#evfile").setInputFiles({ name: "dpa.pdf", mimeType: "application/pdf", buffer: Buffer.from(`%PDF ${tag}`) });
  await page.getByRole("button", { name: "Upload" }).click();
  await expect(page.getByTestId("evidence").filter({ hasText: `Mailer DPA ${tag}` })).toContainText("dpa.pdf");

  await page.getByRole("button", { name: "Verify chain" }).click();
  await expect(page.getByTestId("chain")).toContainText("Chain intact");
  await page.getByLabel("Filter by table").selectOption("evidence_files");
  await expect(page.getByTestId("audit-entry").first()).toContainText("insert evidence files");
});
