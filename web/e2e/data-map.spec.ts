import { expect, test } from "@playwright/test";
import { login } from "./helpers";

test("processors, the flow picture and the inventory", async ({ page }) => {
  const tag = Date.now();
  await login(page, "owner@demo.test");
  await page.getByRole("link", { name: "Data map", exact: true }).click();

  // A processor abroad with no contract, then a purpose that shares data with it.
  await page.getByLabel("Processor name").fill(`Mailer ${tag}`);
  await page.locator("#proccountry").fill("US");
  await page.getByRole("button", { name: "Add processor" }).click();
  await expect(page.getByTestId("processor").filter({ hasText: `Mailer ${tag}` })).toContainText("US");

  await page.locator("#sysname").fill(`Ledger ${tag}`);
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await expect(page.getByTestId("system").filter({ hasText: `Ledger ${tag}` })).toBeVisible();
  await page.locator("#psys").selectOption({ label: `Ledger ${tag}` });
  await page.locator("#pcat").selectOption("__new");
  await page.getByLabel("New category name").fill(`Salary ${tag}`);
  await page.locator("#ppur").selectOption("__new");
  await page.getByLabel("New purpose name").fill(`Payroll ${tag}`);
  await page.locator("#pproc").selectOption({ label: `Mailer ${tag}` });
  await page.getByRole("button", { name: "Record", exact: true }).click();

  const ledger = page.getByTestId("system").filter({ hasText: `Ledger ${tag}` });
  await expect(ledger).toContainText(`via Mailer ${tag}`);
  await expect(ledger).toContainText(`Mailer ${tag} in US`);
  await expect(ledger).toContainText(`Mailer ${tag}`);
  await expect(page.getByTestId("data-flow")).toContainText(`Payroll ${tag}`);

  // Inventory: set the new category's retention.
  await page.getByRole("link", { name: "Inventory" }).click();
  const row = page.getByTestId("category").filter({ hasText: `Salary ${tag}` });
  await row.getByLabel(`Retention days for Salary ${tag}`).fill("400");
  await row.getByRole("button", { name: "Save" }).click();
  await expect(row.getByRole("button", { name: "Save" })).toBeDisabled();
  await page.reload();
  await expect(page.getByTestId("category").filter({ hasText: `Salary ${tag}` }).getByLabel(`Retention days for Salary ${tag}`)).toHaveValue("400");
});

test("integrations show the catalogue, system health and the Docker command", async ({ page }) => {
  await login(page, "owner@demo.test");
  await page.getByRole("link", { name: "Integrations" }).click();
  await expect(page.getByTestId("catalogue-item").filter({ hasText: "PostgreSQL" })).toContainText("available");
  await expect(page.getByTestId("catalogue-item").filter({ hasText: "MongoDB" })).toContainText("coming later");
  await page.getByRole("button", { name: "New registration token" }).click();
  await expect(page.getByText(/docker run -d --name sos-agent/)).toBeVisible();
  await expect(page.getByText(/state_dir = "\/state"/)).toBeVisible();
});
