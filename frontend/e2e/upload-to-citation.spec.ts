import { expect, test } from "@playwright/test";

test("register, upload document, wait for ready, ask question, inspect citation", async ({
  page,
}) => {
  const email = `e2e-${Date.now()}@example.com`;
  await page.goto("/");

  await page.getByRole("button", { name: "Register" }).click();
  await page.getByLabel("Full Name").fill("E2E Tester");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill("StrongPass!123");
  await page.getByRole("button", { name: "Create Account" }).click();

  await expect(page.getByText("Personal Workspace (owner)")).toBeVisible();

  await page.getByRole("button", { name: "Document Library" }).click();
  const fileInput = page.locator('input[type="file"]');
  await fileInput.setInputFiles({
    name: "e2e_guide.txt",
    mimeType: "text/plain",
    buffer: Buffer.from(
      "The Disaster Recovery RTO is 15 minutes and RPO is 5 minutes across primary regions."
    ),
  });

  await expect(page.getByText("e2e_guide.txt")).toBeVisible();
  await expect(page.getByText(/Ready/)).toBeVisible({ timeout: 30000 });

  await page.getByRole("button", { name: "Conversational Search" }).click();
  await page.getByPlaceholder(/Ask a question/i).fill("What is the Disaster Recovery RTO?");
  await page.getByRole("button", { name: "Send question" }).click();

  await expect(page.getByText(/15 minutes/)).toBeVisible({ timeout: 15000 });
  await page.getByRole("button", { name: /\[1\]/ }).click();
  await expect(page.getByLabel("Citation Details")).toContainText("e2e_guide.txt");
});
