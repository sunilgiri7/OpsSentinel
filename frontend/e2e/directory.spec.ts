import {test, expect} from "@playwright/test";

test("register a site, vendor and asset, then reload and archive the asset", async ({page}, info)=>{
  await page.goto("/");
  await page.getByLabel("Username").fill("foundation-e2e");
  await page.getByLabel("Password", {exact:true}).fill("synthetic-ci-only");
  await page.getByRole("button",{name:"Sign in",exact:true}).click();
  const create = page.locator("form").filter({has:page.getByRole("heading",{name:"Create workspace"})});
  if (!await create.isVisible()) await page.getByRole("button",{name:"New workspace"}).click();
  await create.getByLabel("Name",{exact:true}).fill("Synthetic "+info.project.name);
  await create.getByLabel("Time zone").fill("UTC");
  await create.getByLabel("Currency").fill("INR");
  await create.getByRole("button",{name:"Create workspace"}).click();
  for (const [kind,name] of [["Sites","North"],["Vendors","Cooling Co"],["Assets","Roof AHU"]]) {
    await page.getByRole("navigation").getByRole("button",{name:kind,exact:true}).click();
    await page.getByRole("button",{name:"Add record"}).click();
    const editor=page.locator("form").filter({has:page.getByRole("heading",{name:"Add record"})});
    await editor.getByLabel("Name",{exact:true}).fill(name);
    if (kind==="Sites") await editor.getByLabel("Time zone").fill("UTC");
    if (kind==="Assets") {
      await editor.getByLabel("Site",{exact:true}).selectOption({label:"North"});
      await editor.getByLabel("Equipment type").fill("Air handler");
    }
    await editor.getByRole("button",{name:"Save record"}).click();
    await expect(page.getByText(name,{exact:true}).first()).toBeVisible();
  }
  await page.reload();
  await page.getByRole("navigation").getByRole("button",{name:"Assets"}).click();
  await expect(page.getByText("Roof AHU",{exact:true}).first()).toBeVisible();
  await page.screenshot({path:info.outputPath("directory.png"),fullPage:true});
  await page.getByRole("button",{name:"Edit",exact:true}).click();
  page.once("dialog",dialog=>dialog.accept());
  await page.getByRole("button",{name:"Archive",exact:true}).click();
  await expect(page.getByText("No records in this scope.")).toBeVisible();
  await page.getByLabel("Include archived").check();
  await expect(page.getByText("Roof AHU",{exact:true}).first()).toBeVisible();
});
