import { expect, test } from "@playwright/test";
import { login } from "./helpers";

test("owner records the DPO and manages an API key", async ({ page }) => {
  const tag = Date.now();
  await login(page, "owner@demo.test");
  await page.getByRole("link", { name: "Settings" }).click();

  await page.getByLabel("DPO email").fill(`dpo-${tag}@demo.test`);
  await page.getByRole("checkbox", { name: "GDPR (EU / UK data subjects)" }).check();
  await page.getByRole("button", { name: "Save", exact: true }).first().click();
  await page.reload();
  await expect(page.getByLabel("DPO email")).toHaveValue(`dpo-${tag}@demo.test`);
  await expect(page.getByRole("checkbox", { name: "GDPR (EU / UK data subjects)" })).toBeChecked();

  await page.getByLabel("Key name").fill(`reports ${tag}`);
  await page.getByRole("button", { name: "Create key" }).click();
  await expect(page.getByText(/sos_[A-Za-z0-9_-]{20,}/)).toBeVisible();      // shown once
  const row = page.getByTestId("api-key").filter({ hasText: `reports ${tag}` });
  await row.getByRole("button", { name: "Revoke" }).click();
  await expect(row).toContainText("revoked");
});
