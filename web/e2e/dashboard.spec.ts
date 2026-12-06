import { expect, test, type Page } from "@playwright/test";

async function login(page: Page, user: string) {
  await page.goto("/");
  await page.locator("#username").fill(user);       // Keycloak login form
  await page.locator("#password").fill("dev");
  await page.locator("#kc-login").click();
  await expect(page.getByTestId("score")).toBeVisible();
}

test("owner signs in, sees readiness and runs a breach drill", async ({ page }) => {
  await login(page, "owner@demo.test");
  await expect(page.getByTestId("duty-breach")).toBeVisible();

  await page.getByRole("link", { name: "Breaches" }).click();
  const title = `E2E drill ${Date.now()}`;
  await page.getByLabel("What happened (short)").fill(title);
  await page.getByText("This is a drill").click();
  await page.getByRole("button", { name: "Start breach response" }).click();

  await expect(page.getByRole("heading", { name: title })).toBeVisible();
  await expect(page.getByTestId("countdown")).toContainText(/7[12]h \d\dm \d\ds left/);
  await page.getByTestId("step-contain").getByRole("checkbox").click();
  await expect(page.getByTestId("step-contain")).toContainText("by");
  await page.getByRole("button", { name: "Draft notices" }).click();
  await expect(page.getByTestId("people-notice")).toContainText("DRILL");
});

test("auditor can read but not report breaches", async ({ page }) => {
  await login(page, "auditor@demo.test");
  await page.getByRole("link", { name: "Breaches" }).click();
  await expect(page.getByRole("heading", { name: "Breaches and incidents" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Start breach response" })).toHaveCount(0);
});
