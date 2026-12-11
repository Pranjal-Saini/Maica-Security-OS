import { expect, test } from "@playwright/test";
import { login } from "./helpers";

test("a policy is drafted, published, sent to staff and gets a new version", async ({ page }) => {
  const title = `Password policy ${Date.now()}`;
  await login(page, "owner");
  await page.getByRole("link", { name: "Policies", exact: true }).click();
  await page.getByLabel("Title").fill(title);
  await page.locator("#n-body").fill("Use a password manager.");
  await page.getByRole("button", { name: "Save as draft" }).click();

  const card = page.getByTestId("policy");
  await expect(card).toContainText("draft");
  page.once("dialog", (d) => d.accept());
  await card.getByRole("button", { name: "Publish" }).click();
  await expect(card).toContainText("published");

  await card.getByLabel(/Ask staff to read it/).fill("ravi@e2e.test\nmeena@e2e.test");
  page.once("dialog", (d) => { expect(d.message()).toContain("Sent 2"); d.accept(); });
  await card.getByRole("button", { name: "Send links" }).click();
  await expect(card).toContainText("0 of 2 have confirmed they read it");
  await expect(page.getByRole("row").filter({ hasText: title })).toContainText("0 of 2");

  await card.getByRole("button", { name: "Make a new version" }).click();
  await expect(page.getByRole("row").filter({ hasText: title })).toHaveCount(2);
});
