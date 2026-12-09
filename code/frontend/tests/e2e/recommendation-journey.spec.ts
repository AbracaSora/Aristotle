import { expect, test, type Page } from "@playwright/test";
import { explain, readStep } from "./fixtures/student-demo";

async function finishSegment(page: Page, answers: string[]) {
  const quiz = page.getByRole("region", { name: "独立答题页面" });
  for (const [index, answer] of answers.entries()) {
    await readStep(quiz.locator(".question"), "question");
    await quiz.locator(".answers").getByText(answer, { exact: true }).click();
    await quiz.getByRole("button", { name: "提交答案" }).click();
    await readStep(quiz.locator(".feedback"), "feedback");
    await quiz.getByRole("button", { name: index === answers.length - 1 ? "查看反馈" : "下一题" }).click();
  }
  await quiz.getByRole("button", { name: "完成本段并查看反馈" }).click();
}

test("应用诊断结束后一步进入推荐，从复习返回不同题目的复测", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("textbox", { name: "账号" }).fill("review-learner");
  await page.getByRole("button", { name: /进入学习空间/ }).click();
  await page.locator("#map-scope").click();
  await page.getByText("data-structures · 线性结构与栈", { exact: true }).click();
  await page.getByRole("button", { name: "确认章节" }).click();
  await explain(page, "选择整章进行初诊，系统按知识点和认知维度收集证据。");
  await page.getByRole("button", { name: "当前安排", exact: true }).click();
  await page.getByRole("button", { name: "开始初始诊断" }).click();
  await finishSegment(page, ["一对一", "0", "连续存储空间"]);
  await page.getByRole("button", { name: "继续下一段诊断" }).click();
  await finishSegment(page, ["最近放上的盘子先取走", "后调用的函数先返回", "只在一端执行入栈和出栈"]);
  await page.getByRole("button", { name: "继续下一段诊断" }).click();
  await finishSegment(page, ["2", "B", "1"]);
  await page.getByRole("button", { name: "查看下一步安排" }).click();
  const accept = page.getByRole("button", { name: "接受安排并开始" });
  await expect(accept).toBeVisible();
  await expect(page.getByText("应用：3 题，正确率 0%", { exact: true })).toBeVisible();
  await explain(page, "栈的应用题 3 道全错。推荐依据已经显示，下一步是回看资料。");
  await accept.click();
  await expect(page.getByRole("heading", { name: /先理解栈/ })).toBeVisible();
  await explain(page, "先读复习资料。系统会保留原来的作答证据，再用新题检验。");
  await page.getByRole("button", { name: "已完成复习，查看反馈" }).click();
  await page.getByRole("button", { name: "开始复测" }).click();
  await expect(page.locator(".quiz-source")).toContainText("wf_stack_b1:v1");
  await explain(page, "读完资料后换一组应用题复测，用新作答更新证据。");
  await finishSegment(page, ["3", "X", "8"]);
  await page.getByRole("region", { name: "独立答题页面" }).getByRole("button", { name: "学习记录" }).click();
  const row = page.locator(".history-row").filter({ has: page.getByRole("heading", { name: /空栈依次 push/ }) });
  await expect(row).toHaveCount(1);
  await row.getByText("查看本次作答").click();
  await expect(row).toContainText("wf_stack_b1:v1");
  await expect(row).toContainText("你的选项：3");
  await explain(page, "学习记录保留了复测当时的题目版本和所选答案。");
  await row.getByRole("button", { name: /报告答案/ }).click();
  await expect(page.getByRole("heading", { name: "报告题目问题 · wf_stack_b1:v1" })).toBeVisible();
});
