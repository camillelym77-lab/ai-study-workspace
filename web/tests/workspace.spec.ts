import { expect, test } from "@playwright/test";

test("demo uploads sources, cites them, approves a plan, grades practice and benchmarks", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Try the demo" }).click();
  await expect(page.getByRole("heading", { name: "AI Product Fundamentals" })).toBeVisible();
  const nav = page.getByRole("navigation", { name: "Workspace" });
  await nav.getByRole("button", { name: "Knowledge base" }).click();
  await page.getByLabel("Choose source files").setInputFiles({
    name: "Field notes.txt", mimeType: "text/plain",
    buffer: Buffer.from("Mangrove forests protect coastlines by stabilizing sediment and absorbing wave energy."),
  });
  await page.getByRole("button", { name: "Index sources" }).click();
  await expect(page.getByRole("button", { name: /^Field notes.txt 1 passage$/ })).toBeVisible();

  await nav.getByRole("button", { name: "Ask workspace" }).click();
  await page.getByRole("textbox", { name: "Ask a question" }).fill("How do mangrove forests protect coastlines?");
  await page.getByRole("button", { name: "Send", exact: true }).click();
  await expect(page.getByText(/absorbing wave energy/)).toBeVisible();
  await page.getByRole("button", { name: /Field notes.txt/ }).click();
  const source = page.getByRole("dialog", { name: "Field notes.txt" });
  await expect(source.getByText(/stabilizing sediment/)).toBeVisible();
  const download = page.waitForEvent("download");
  await source.getByRole("link", { name: "Download original" }).click();
  expect((await download).suggestedFilename()).toBe("Field notes.txt");
  await source.getByRole("button", { name: "Close source" }).click();

  await nav.getByRole("button", { name: "Learning agent" }).click();
  await page.getByRole("textbox", { name: "Study goal" }).fill("Review hybrid search and evaluate grounded answers");
  await page.getByRole("button", { name: "Draft study plan" }).click();
  await expect(page.getByRole("heading", { name: "Review proposed plan" })).toBeVisible();
  await expect(page.getByText("No approved tasks")).toBeVisible();
  await page.getByRole("textbox", { name: "Task", exact: true }).first().fill("Review document retrieval");
  await page.getByRole("button", { name: "Approve and save" }).click();
  await page.getByRole("checkbox", { name: /Review document retrieval/ }).click();
  await expect(page.getByRole("checkbox", { name: /Review document retrieval/ })).toBeChecked();

  await nav.getByRole("button", { name: "Practice & progress" }).click();
  await page.getByRole("textbox", { name: "Topic", exact: true }).fill("Hybrid search");
  await page.getByRole("button", { name: "Generate question" }).click();
  await page.locator(".quiz-options").getByRole("button").first().click();
  await expect(page.getByText(/\/1 correct/)).toBeVisible();
  await expect(page.getByText(/day interval/)).toBeVisible();
  await page.getByRole("textbox", { name: "Topics to revisit" }).fill("Hybrid search, Evaluation");
  await page.getByRole("button", { name: "Save profile" }).click();
  await expect(page.getByText("Profile saved.")).toBeVisible();

  await nav.getByRole("button", { name: "Learning agent" }).click();
  await page.getByRole("textbox", { name: "Study goal" }).fill("Review retrieval and improve my weakest topics");
  await page.getByRole("button", { name: "Replan from progress" }).click();
  await expect(page.getByText("Tasks this draft will replace")).toBeVisible();
  await expect(page.getByRole("checkbox", { name: /Review document retrieval/ })).toBeChecked();
  await page.getByRole("button", { name: "Approve and save" }).click();
  await expect(page.getByRole("heading", { name: "Review proposed plan" })).toHaveCount(0);
  await expect(page.getByRole("checkbox", { name: /Review document retrieval/ })).toBeChecked();

  await nav.getByRole("button", { name: "Evaluation lab" }).click();
  await page.getByRole("button", { name: "Run benchmark" }).click();
  await expect(page.getByRole("heading", { name: "Retrieval comparison" })).toBeVisible({ timeout: 25000 });
  await expect(page.getByText(/30 labeled questions/)).toBeVisible();
  await page.getByText("V1 TF-IDF · case results").click();
  await page.getByText("Grade this answer").first().click();
  await page.getByRole("checkbox", { name: "Correct answer" }).check();
  await page.getByRole("button", { name: "Save review" }).click();
  await expect(page.getByText(/1 human reviews/)).toBeVisible();

  await nav.getByRole("button", { name: "Execution traces" }).click();
  await expect(page.getByRole("heading", { name: "Execution traces" })).toBeVisible();
  await expect(page.getByText("Run retrieval and answer benchmark")).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { name: "AI Product Fundamentals" })).toBeVisible();
  await expect(page.getByText("1/8")).toBeVisible();
});

test("mobile navigation and course creation work without horizontal overflow", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await page.getByRole("button", { name: "Try the demo" }).click();
  await expect(page.getByRole("heading", { name: "AI Product Fundamentals" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await page.getByRole("button", { name: "Open navigation" }).click();
  await page.getByRole("button", { name: "New course" }).click();
  await expect(page.getByRole("button", { name: "Close navigation" })).toHaveCount(0);
  await page.getByRole("textbox", { name: "Course name" }).fill("Learning Design");
  await page.getByRole("button", { name: "Create course" }).click();
  await expect(page.getByRole("heading", { name: "Learning Design" })).toBeVisible();
});

test("reviewers can open the measured showcase without a course account", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Technical showcase" }).click();
  await expect(page.getByRole("heading", { name: "Measured retrieval comparison" })).toBeVisible();
  await expect(page.getByText("This run used no hosted model.", { exact: false })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Frozen bilingual validation" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Recorded Agent recovery" })).toBeVisible();
  await expect(page.getByRole("rowheader", { name: "Hybrid + reranking" })).toHaveCount(2);
});

test("planning confirms ambiguous dates and scoped memory keeps source files", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Try the demo" }).click();
  await expect(page.getByRole("heading", { name: "AI Product Fundamentals" })).toBeVisible();
  const nav = page.getByRole("navigation", { name: "Workspace" });
  await nav.getByRole("button", { name: "Learning agent" }).click();
  const goal = page.getByRole("textbox", { name: "Study goal" });
  const deadline = page.getByLabel("Deadline", { exact: true });
  await goal.fill("Review hybrid search, 30 minutes per day.");
  await page.getByRole("button", { name: "Extract dates and time with AI" }).click();
  await expect(page.getByText(/enter your deadline/)).toBeVisible();
  await expect(deadline).toHaveValue("");
  await goal.fill("优先复习混合检索，7天后考试，每天30分钟，北京时间。");
  await page.getByRole("button", { name: "Extract dates and time with AI" }).click();
  await expect(deadline).toHaveValue(/\d{4}-\d{2}-\d{2}/);
  await expect(page.getByLabel("Time zone")).toHaveValue("Asia/Shanghai");
  await expect(page.getByLabel("Priorities")).toHaveValue("混合检索");
  await page.getByRole("button", { name: "Draft study plan" }).click();
  await expect(page.getByRole("heading", { name: "Review proposed plan" })).toBeVisible();

  await nav.getByRole("button", { name: "Practice & progress" }).click();
  await page.getByLabel("Memory to clear").selectOption("profile");
  page.once("dialog", dialog => dialog.accept());
  await page.getByRole("button", { name: "Clear selected memory" }).click();
  await expect(page.getByRole("button", { name: "Clear selected memory" })).toBeEnabled();
  await nav.getByRole("button", { name: "Learning agent" }).click();
  await expect(page.getByRole("heading", { name: "Review proposed plan" })).toHaveCount(0);
  await nav.getByRole("button", { name: "Knowledge base" }).click();
  await expect(page.getByText("4 indexed files")).toBeVisible();
});
