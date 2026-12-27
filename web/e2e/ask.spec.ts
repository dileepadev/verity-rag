import { expect, test } from "@playwright/test";

test("ask, open a citation, give feedback", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByText("Don't enter personal information.")).toBeVisible();
  await expect(page.getByText("Not legal advice")).toBeVisible();

  await page.getByLabel("Your question").fill("How many days of annual leave do I get?");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(page.getByTestId("answer")).toContainText("seventeen days of annual leave");
  await expect(page.getByText("Written by fake")).toBeVisible();
  await expect(page.getByText("1 of 1 cited sentence supported")).toBeVisible();
  await page.getByText("About this answer").click();
  await expect(page.getByText("1,100 read, 60 written")).toBeVisible();

  await page.getByRole("button", { name: /^Source S1: Harbour Workers/ }).click();
  const viewer = page.getByRole("dialog");
  await expect(viewer.getByRole("img", { name: "Page 1 of Harbour Workers" })).toBeVisible();
  const mark = viewer.getByTestId("highlight").locator("rect").first();
  await expect(mark).toBeVisible();
  const [box, image] = [await mark.boundingBox(), await viewer.getByRole("img").boundingBox()];
  expect(box!.y).toBeGreaterThan(image!.y);
  expect(box!.y + box!.height).toBeLessThan(image!.y + image!.height);
  await page.keyboard.press("Escape");
  await expect(viewer).toBeHidden();

  await page.getByRole("button", { name: "No", exact: true }).click();
  await page.getByLabel("It's wrong").check();
  await page.getByLabel(/^Comment/).fill("It is eighteen days.");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByText("Your rating is saved.")).toBeVisible();
});

test("a refusal shows the three closest sections", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Your question").fill("Do I get maternity leave?");
  await page.keyboard.press("Enter");

  const answer = page.getByRole("region", { name: "Answer" });
  await expect(answer.getByText("there is no answer")).toBeVisible();
  await expect(answer.getByRole("listitem")).toHaveCount(3);
  await expect(answer.getByText("didn't find the answer")).toBeVisible();

  await page.getByRole("button", { name: "Ask another question" }).click();
  await expect(answer).toBeHidden();
  await expect(page.getByLabel("Your question")).toBeFocused();
});

test("an answer that can't be checked gives way to the passages", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Your question").fill("How many days of sick leave do I get?");
  await page.keyboard.press("Enter");

  const answer = page.getByRole("region", { name: "Answer" });
  await expect(answer.getByText("Written answers are unavailable at the moment.")).toBeVisible();
  await expect(answer.getByText("nine days of sick leave [S1]")).toBeHidden();
  await expect(answer.getByRole("listitem").first()).toBeVisible();
});

test("everything that can be clicked has a pointer", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Your question").fill("Anything");
  const arrows = await page
    .locator("a[href]:visible, button:visible")
    .evaluateAll((all) => all.filter((one) => getComputedStyle(one).cursor !== "pointer").length);
  expect(arrows).toBe(0);
});

test("the keyboard alone opens a citation and returns to it", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Your question").focus();
  await page.keyboard.type("How many days of annual leave do I get?");
  await page.keyboard.press("Enter");
  const citation = page.getByRole("button", { name: /^Source S1: Harbour Workers/ });
  await expect(citation).toBeVisible();

  for (let presses = 0; presses < 15; presses++) {
    if (await citation.evaluate((button) => button === document.activeElement)) break;
    await page.keyboard.press("Tab");
  }
  await expect(citation).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toBeHidden();
  await expect(citation).toBeFocused();
});

test("every page says how to contact the maintainer", async ({ page }) => {
  for (const path of ["/", "/about", "/privacy"]) {
    await page.goto(path);
    await page.getByRole("link", { name: "Contact", exact: true }).click();
    const email = page.getByRole("link", { name: "contact@dileepa.dev" });
    await expect(email).toBeInViewport();
    await expect(email).toHaveAttribute("href", "mailto:contact@dileepa.dev");
  }
});

test("the theme follows the system until it is switched", async ({ page }) => {
  const html = page.locator("html");
  await page.emulateMedia({ colorScheme: "dark" });
  await page.goto("/");
  await expect(html).toHaveClass(/\bdark\b/);
  await page.getByRole("button", { name: "Switch between light and dark" }).click();
  await expect(html).not.toHaveClass(/\bdark\b/);
  await page.reload();
  await expect(html).not.toHaveClass(/\bdark\b/);
});

test("nothing is wider than the screen", async ({ page }) => {
  for (const path of ["/", "/about", "/privacy"]) {
    await page.goto(path);
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow).toBe(0);
  }
});
