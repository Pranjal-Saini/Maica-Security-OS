import { expect, type Page } from "@playwright/test";

// Tests sign in to their own tenant (dev realm, tenant ...00e2) so their rows never land in the demo account.
export async function login(page: Page, role: "owner" | "auditor") {
  await page.goto("/");
  await page.locator("#username").fill(`${role}@e2e.test`);  // Keycloak login form
  await page.locator("#password").fill("dev");
  await page.locator("#kc-login").click();
  await expect(page.getByTestId("score")).toBeVisible();
}
