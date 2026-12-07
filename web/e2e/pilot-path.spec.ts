import { expect, test } from "@playwright/test";

// The launch-gate steps a pilot does in the dashboard (runbooks/pilot-onboarding.md), without the API docs.
test("owner completes the pilot setup steps in the UI", async ({ page }) => {
  page.on("dialog", (d) => d.accept(d.type() === "prompt" ? "24" : undefined));  // confirm() on publish; overlap hours
  const tag = Date.now();
  await page.goto("/");
  await page.locator("#username").fill("owner@demo.test");
  await page.locator("#password").fill("dev");
  await page.locator("#kc-login").click();
  await expect(page.getByTestId("score")).toBeVisible();

  // 1. Assessment: answer everything, save; on return the answers are pre-filled.
  await page.getByRole("link", { name: "Assessment", exact: true }).click();
  const partial = page.locator('[data-testid^="answer-"][data-testid$="-partial"]');
  await partial.first().waitFor();                 // questions load after the page shell
  for (const b of await partial.all()) await b.click();
  await page.getByRole("button", { name: "Save assessment" }).click();
  await expect(page.getByRole("status")).toContainText("Saved");
  await page.waitForURL((u) => u.pathname === "/");
  await page.getByRole("link", { name: "Assessment", exact: true }).click();
  await expect(page.getByTestId("prefilled")).toBeVisible();
  await expect(page.getByRole("button", { name: "Save assessment" })).toBeEnabled();

  // 2. Agent registration token, shown once with the register command.
  await page.getByRole("link", { name: "Integrations", exact: true }).click();
  await page.getByRole("button", { name: "New registration token" }).click();
  await expect(page.getByTestId("secret")).toHaveText(/.{30,}/);
  await expect(page.getByText("sos_agent register")).toBeVisible();

  // 3-4. A manual system and why its data is processed.
  await page.getByRole("link", { name: "Data map", exact: true }).click();
  await page.getByLabel("Name").fill(`Payroll SaaS ${tag}`);
  await page.getByLabel("Country (2 letters)").fill("IN");
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await expect(page.getByText(`Payroll SaaS ${tag}`).first()).toBeVisible();
  await page.getByLabel("System").selectOption({ label: `Payroll SaaS ${tag}` });
  await page.getByLabel("Data category").selectOption("__new");
  await page.getByLabel("New category name").fill(`Salary ${tag}`);
  await page.getByLabel("Purpose", { exact: true }).selectOption("__new");
  await page.getByLabel("New purpose name").fill(`Payroll ${tag}`);
  await page.getByLabel("Legal basis").selectOption("contract");
  await page.getByRole("button", { name: "Record", exact: true }).click();
  await expect(page.getByText(`Salary ${tag} → Payroll ${tag}`)).toBeVisible();

  // 5. Notice drafted from the data map, saved, published.
  await page.getByRole("link", { name: "Notice & consent", exact: true }).click();
  await page.getByRole("button", { name: "New draft from the data map" }).click();
  await expect(page.getByLabel("Text (en)")).toHaveValue(new RegExp(`Payroll ${tag}: Salary ${tag}`));
  await page.getByPlaceholder("hi, ta…").fill("hi");
  await page.getByRole("button", { name: "Add language" }).click();
  await page.getByLabel("Title (hi)").fill("गोपनीयता सूचना");
  await page.getByLabel("Text (hi)").fill("हिंदी पाठ (परीक्षण)");
  await page.getByRole("button", { name: "Save draft" }).click();
  const draft = page.getByTestId("notice").filter({ hasText: "draft" }).first();
  await expect(draft).toContainText("en, hi");
  await draft.getByRole("button", { name: "Publish" }).click();
  await expect(page.getByTestId("notice").first()).toContainText("published");

  // 6. Site for the banner: secret once, embed code with the site key.
  await page.getByLabel("Site name").fill(`Website ${tag}`);
  await page.getByLabel(/Allowed origins/).fill("https://www.example.in");
  await page.getByRole("button", { name: "Create site" }).click();
  await expect(page.getByTestId("secret")).toHaveText(/.{30,}/);
  await expect(page.getByText("SecurityOS.init").first()).toBeVisible();
  await page.getByTestId("site").filter({ hasText: `Website ${tag}` }).locator("summary").click();
  await page.getByTestId("site").filter({ hasText: `Website ${tag}` }).getByRole("button", { name: "Rotate signing secret" }).click();
  await expect(page.getByText("The old secret keeps working until")).toBeVisible();   // 24 h overlap

  // Dashboard picks up the evidence.
  await page.getByRole("link", { name: "Overview", exact: true }).click();
  await expect(page.getByTestId("duty-notice")).toContainText("yes");
});
