import { expect, type Page } from "@playwright/test";

export async function login(page: Page, user: string) {
  await page.goto("/");
  await page.locator("#username").fill(user);       // Keycloak login form
  await page.locator("#password").fill("dev");
  await page.locator("#kc-login").click();
  await expect(page.getByTestId("score")).toBeVisible();
}
