import { expect, test } from "@playwright/test";
import { login } from "./helpers";

const API = process.env.API_URL ?? "http://localhost:8000";

test("a security tool's alerts are dismissed with a reason or opened as a breach", async ({ page }) => {
  const tag = Date.now();
  await login(page, "owner");
  await page.getByRole("link", { name: "Settings" }).click();
  await page.getByLabel("Key name").fill(`siem ${tag}`);
  await page.locator("#keyrole").selectOption("alert_sender");
  await page.getByRole("button", { name: "Create key" }).click();
  const key = (await page.getByTestId("secret").textContent())!.trim();

  for (const title of [`Port scan ${tag}`, `Bulk download ${tag}`]) {
    const r = await page.request.post(`${API}/alerts`, { headers: { Authorization: `Bearer ${key}` },
      data: { source: "Wazuh", title, severity: "high", details: "host db-1" } });
    expect(r.status()).toBe(201);
  }
  // The key can send alerts and nothing else.
  expect((await page.request.get(`${API}/alerts`, { headers: { Authorization: `Bearer ${key}` } })).status()).toBe(403);

  await page.getByRole("link", { name: "Breaches", exact: true }).click();
  const queue = page.getByTestId("alert-queue");
  const scan = queue.locator("div.border-b").filter({ hasText: `Port scan ${tag}` });
  await expect(scan).toContainText("host db-1");

  page.once("dialog", (d) => d.accept("Our own weekly scan"));
  await scan.getByRole("button", { name: "Not a breach" }).click();
  await expect(queue).not.toContainText(`Port scan ${tag}`);

  await queue.locator("div.border-b").filter({ hasText: `Bulk download ${tag}` }).getByRole("button", { name: "It's a breach" }).click();
  await expect(page.getByRole("heading", { name: `Bulk download ${tag}` })).toBeVisible();
});
