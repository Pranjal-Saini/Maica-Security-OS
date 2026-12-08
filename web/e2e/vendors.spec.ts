import { expect, test } from "@playwright/test";
import { login } from "./helpers";

test("vendor risk drops after the contract and questionnaire", async ({ page }) => {
  const name = `Vendor ${Date.now()}`;
  await login(page, "owner@demo.test");
  await page.getByRole("link", { name: "Data map", exact: true }).click();
  await page.getByLabel("Processor name").fill(name);
  await page.locator("#proccountry").fill("IN");
  await page.getByRole("button", { name: "Add processor" }).click();
  await expect(page.getByTestId("processor").filter({ hasText: name })).toBeVisible();

  await page.getByRole("link", { name: "Vendors", exact: true }).click();
  const card = page.getByTestId("vendor").filter({ hasText: name });
  await expect(card.getByTestId("risk-reasons")).toContainText("no contract recorded");
  await expect(card).toContainText("high");

  await card.getByText("Edit details and questionnaire").click();
  await card.getByLabel("Services").fill("Payroll processing");
  await card.getByLabel("DPA ends").fill("2099-12-31");
  await card.getByRole("button", { name: "Save details" }).click();
  await expect(card).toContainText("DPA ends 2099-12-31");
  await card.getByText("Edit details and questionnaire").click();
  for (const box of await card.getByRole("combobox").all()) await box.selectOption("yes");
  await card.getByRole("button", { name: "Save questionnaire" }).click();
  await expect(card).toContainText("reviewed");
  await expect(card.getByTestId("risk-reasons")).not.toContainText("questionnaire");
});
