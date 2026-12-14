import { correctLinear, incorrectLinear } from "./fixtures/linear-answers";
import { expect, test, type Page } from "@playwright/test";

async function openRecords(page: Page) {
  await page.getByRole("button", { name: /的用户菜单/ }).click();
  await page.getByRole("menuitem", { name: "学习记录", exact: true }).click();
}

test("课程预设提交后直接打开记录即可生成画像，读取失败可重试", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "注册学生账号" }).click();
  await page.getByLabel("账号", { exact: true }).fill("history_" + Date.now());
  for (const name of ["密码", "确认密码"]) {
    await page.getByLabel(name, { exact: true }).fill("demo-password");
  }
  await page.getByRole("button", { name: "注册并进入学习空间" }).click();
  await page.getByRole("button", { name: "data-structures", exact: true }).click();
  await page.getByRole("button", { name: "线性结构与栈", exact: true }).click();
  const root = page.locator(".curriculum-node").filter({
    has: page.getByText("线性结构基础", { exact: true }),
  });
  await root.getByRole("button", { name: "进入学习" }).click();
  const exercise = page.getByRole("region", { name: "课程预设练习" });
  for (const round of [0, 1]) {
    if (round) await exercise.getByRole("button", { name: "重新练习并更新各题结果" }).click();
    for (let i = 1; i <= 3; i++) {
      await exercise.getByRole("radio", { name: round ? correctLinear : incorrectLinear }).check();
      await exercise.getByRole("button", { name: "提交本题" }).click();
      await expect(exercise.getByText(`本轮已答 ${i} / 3 题`)).toBeVisible();
    }
  }
  await openRecords(page);
  const rows = page.locator(".history-row");
  await expect(rows).toHaveCount(6);
  const portrait = page.getByRole("region", { name: "学习画像" });
  await portrait.getByRole("button", { name: "为我生成画像" }).click();
  await expect(portrait).toContainText("累计有效作答 6 次，答对 3 次");
  await page.getByRole("button", { name: "返回学习地图", exact: true }).click();
  await page.route("**/history?limit=50", route => route.abort(), { times: 1 });
  await openRecords(page);
  await expect(page.getByText("学习记录未更新。", { exact: false })).toBeVisible();
  await expect(rows).toHaveCount(0);
  await page.getByRole("button", { name: "重试读取" }).click();
  await expect(rows).toHaveCount(6);
  await expect(portrait).toContainText("累计有效作答 6 次");
});
