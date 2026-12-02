import {expect, test} from "@playwright/test";

// Synthetic CI account (see .github workflow / README). Never real customer data.
const USER = process.env.E2E_USER ?? "foundation-e2e";
const PASSWORD = process.env.E2E_PASSWORD ?? "synthetic-ci-only";

test("create a workspace, register site, vendor and asset, reload, archive", async ({page}, info) => {
  await page.goto("/login");
  await page.getByLabel("Username").fill(USER);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", {name: "Sign in"}).click();
  await page.waitForURL(/\/(overview|setup)/);
  await page.goto("/setup?new=1");
  await page.getByLabel("Organisation name").fill(`Synthetic ${info.project.name} ${Date.now()}`);
  await page.getByRole("button", {name: "Currency"}).click();
  await page.getByPlaceholder("Type to search…").fill("in");
  await expect(page.getByRole("option").first()).toContainText("INR — Indian Rupee"); // smart suggestion
  await page.getByRole("option").first().click();
  await page.getByRole("button", {name: "Create workspace"}).click();
  await page.waitForURL("**/overview");
  await expect(page.getByRole("heading", {name: "Set up monitoring"})).toBeVisible();

  const records: [string, string][] = [["sites", "North"], ["vendors", "Cooling Co"], ["assets", "Roof AHU"]];
  for (const [kind, name] of records) {
    await page.goto(`/directory?tab=${kind}`);
    await page.getByRole("button", {name: `Add ${kind.slice(0, -1)}`}).first().click();
    const dialog = page.getByRole("dialog");
    await dialog.getByLabel("Name", {exact: true}).fill(name);
    if (kind === "assets") {
      await dialog.getByLabel("Site").selectOption({label: "North"});
      await dialog.getByLabel("Equipment type").fill("Air handler");
    }
    await dialog.getByRole("button", {name: "Save"}).click();
    await expect(page.getByRole("cell", {name, exact: true})).toBeVisible();
  }
  await page.reload();
  await expect(page.getByRole("cell", {name: "Roof AHU", exact: true})).toBeVisible();
  await page.screenshot({path: info.outputPath("directory.png"), fullPage: true});
  page.once("dialog", (d) => d.accept());
  await page.getByRole("button", {name: "Archive Roof AHU"}).click();
  await expect(page.getByText("No assets yet")).toBeVisible();
  await page.getByLabel("Include archived").check();
  await expect(page.getByRole("cell", {name: "Roof AHU", exact: true})).toBeVisible();
  await page.goto("/team");
  await page.getByRole("button", {name: "Add person"}).first().click();
  const add = page.getByRole("dialog");
  await add.getByLabel("Full name").fill("Synthetic Worker");
  await add.getByLabel("Work email").fill(`worker.${info.project.name}.${Date.now()}@example.invalid`);
  await add.getByRole("button", {name: "Add person"}).click();
  await expect(page.getByText("Share these sign-in details")).toBeVisible();
  await page.getByRole("button", {name: "Done"}).click();
  await expect(page.getByRole("cell", {name: /Synthetic Worker/})).toBeVisible();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(0);
});

test("golden synthetic scenario: overview → case evidence → invoice comparison", async ({page}, info) => {
  test.skip(!process.env.E2E_DEMO, "Requires `manage.py seed_demo` (set E2E_DEMO=1)");
  await page.goto("/login");
  await page.getByLabel("Username").fill("demo");
  await page.getByLabel("Password").fill(process.env.E2E_DEMO_PASSWORD ?? "demo-synthetic-only");
  await page.getByRole("button", {name: "Sign in"}).click();
  await page.waitForURL(/\/(overview|setup)/);
  if (!(await page.getByRole("button", {name: "Workspace and account"}).textContent())?.includes("Harbor")) {
    await page.getByRole("button", {name: "Workspace and account"}).click();
    await page.getByRole("menuitem", {name: /Harbor Facilities/}).click();
  }
  await expect(page.getByRole("heading", {name: "Needs your attention"})).toBeVisible();
  await expect(page.getByText("₹18,500").first()).toBeVisible(); // potential exposure, never "savings"
  await page.getByRole("link", {name: /Service reports missing for 2 of 8 units/}).first().click();
  await expect(page.getByText("No report yet for: HVAC-B07, HVAC-B08.")).toBeVisible();
  await page.screenshot({path: info.outputPath("case.png"), fullPage: true});
  await page.goto("/invoices");
  await page.getByRole("link", {name: /CA\/2026\/Q3-118/}).click();
  await expect(page.getByText("is included in the contract price", {exact: false}).first()).toBeVisible(); // may also appear in a recorded decision
  await expect(page.getByRole("cell", {name: "PRT-VLV-09"})).toBeVisible(); // authorized extra, not flagged
  await page.keyboard.press("Control+k");
  await expect(page.getByPlaceholder(/Search assets, contracts/)).toBeVisible();
  await page.keyboard.press("Escape");
});
