import { expect, test, type Page } from "@playwright/test";

async function login(page: Page, username: string) {
  await page.goto("/");
  await page.getByRole("textbox", {name:"账号"}).fill(username);
  await page.getByRole("textbox", {name:"密码"}).fill("demo-password");
  await page.getByRole("button", {name:/进入学习空间/}).click();
  await expect(page.getByRole("button", {name:username + " 的用户菜单"})).toBeVisible();
}
async function openRoot(page: Page) {
  await page.getByRole("link", {name:"Aristotle 首页"}).click();
  await page.getByRole("button", {name:"data-structures",exact:true}).click();
  await page.getByRole("button", {name:"线性结构与栈",exact:true}).click();
  await page.locator(".curriculum-node").filter({has:page.getByText("线性结构基础",{exact:true})})
    .getByRole("button", {name:"进入学习"}).click();
  return page.getByRole("region", {name:"个人 AI 加练",exact:true});
}

test("未做预设即可个人加练，逐题反馈、跨刷新续做，独立历史不改变课程进度", async ({page}) => {
  const username = "private-" + Date.now();
  const registered = await page.request.post("/api/v1/auth/register", {data:{username,password:"demo-password"}});
  expect(registered.ok()).toBeTruthy();
  const token = (await registered.json()).access_token;
  await login(page, username);
  const headers = {Authorization:"Bearer " + token};
  const beforeResponse = await page.request.get("/api/v1/knowledge-points/linear/progress-detail", {headers});
  expect(beforeResponse.ok(), await beforeResponse.text()).toBeTruthy();
  const progressBefore = await beforeResponse.json();
  expect(progressBefore.preset_completed).toBe(0);
  const practice = await openRoot(page);
  await expect(practice.getByRole("button",{name:"生成个人加练（3 题）"})).toBeEnabled();
  await practice.getByRole("button",{name:"生成个人加练（3 题）"}).click();
  await expect(practice.locator("legend")).toContainText("练习场景");
  await practice.getByRole("radio", {name:"栈顶",exact:true}).check();
  await practice.getByRole("button",{name:"提交加练本题"}).click();
  await expect(practice.locator(".feedback")).toContainText("加练答对了");
  await expect(practice.getByText("本轮加练已答 1 / 3 题",{exact:true})).toBeVisible();
  await page.reload();
  const resumed = await openRoot(page);
  await expect(resumed.getByText("本轮加练已答 1 / 3 题",{exact:true})).toBeVisible();
  for (const index of [1,2]) {
    await resumed.getByRole("radio",{name:"栈底",exact:true}).check();
    await resumed.getByRole("button",{name:"提交加练本题"}).click();
    await expect(resumed.locator(".feedback")).toContainText("加练答错了");
    if (index === 1) await resumed.getByRole("button",{name:"下一道加练题"}).click();
  }
  await expect(resumed.getByRole("status").filter({hasText:"本轮加练已完成"})).toContainText("答对 1 / 3");
  const afterResponse = await page.request.get("/api/v1/knowledge-points/linear/progress-detail",{headers});
  expect(afterResponse.ok(), await afterResponse.text()).toBeTruthy();
  const progressAfter = await afterResponse.json();
  expect(progressAfter).toEqual(progressBefore);
  const history = await (await page.request.get("/api/v1/history",{headers})).json();
  expect(history.total).toBe(0);
  const privateHistory = await (await page.request.get("/api/v1/knowledge-points/linear/ai-practices",{headers})).json();
  expect(privateHistory.total).toBe(1);
  expect(privateHistory.items[0]).toMatchObject({answered:3,correct:1,status:"completed"});
  const other = await page.request.post("/api/v1/auth/login",{data:{username:"student2",password:"demo-password"}});
  const otherHeaders = {Authorization:"Bearer " + (await other.json()).access_token};
  expect((await page.request.get("/api/v1/ai-practices/" + privateHistory.items[0].practice_id,{headers:otherHeaders})).status()).toBe(404);
  await resumed.getByRole("button",{name:"生成个人加练（3 题）"}).click();
  await expect(resumed.locator("legend")).toBeVisible();
  await expect(resumed.getByRole("navigation",{name:"个人加练历史"}).getByRole("button")).toHaveCount(2);
});
