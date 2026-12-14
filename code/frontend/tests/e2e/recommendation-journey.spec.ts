import { expect, test, type Page } from "@playwright/test";
import { explain, readStep } from "./fixtures/student-demo";

async function finishSegment(page: Page, answers: string[]) {
  const quiz = page.getByRole("region", { name: "独立答题页面" });
  for (const [index, answer] of answers.entries()) {
    await readStep(quiz.locator(".question"), "question");
    await quiz.locator(".answers").getByText(answer, { exact: true }).click();
    await quiz.getByRole("button", { name: "提交答案" }).click();
    await readStep(quiz.locator(".feedback"), "feedback");
    await quiz.getByRole("button", { name: index === answers.length - 1 ? "完成并查看结果" : "下一题" }).click();
  }
}

test("兼容旧诊断API记录，推荐资料复习后使用不同题目的复测", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("textbox", { name: "账号" }).fill("review-learner");
  await page.getByRole("button", { name: /进入学习空间/ }).click();
  await page.getByRole("button",{name:"当前学习安排"}).click();
  await page.locator("#map-scope").click();
  await page.getByText("data-structures · 线性结构与栈", { exact: true }).click();
  await page.getByRole("button", { name: "确认范围" }).click();
  // Legacy diagnosis remains available through the API for existing learners.
  const token = await page.evaluate(() => sessionStorage.getItem("aristotle-api-token"));
  const headers = {Authorization: "Bearer " + token};
  const initial = await page.request.post("/api/v1/diagnostics", {headers, data:{}});
  expect(initial.ok()).toBeTruthy();
  const round = await initial.json();
  expect(round.kind).toBe("initial");
  expect(round.segments).toHaveLength(3);
  const answers = [["一对一", "0", "连续存储空间"],
    ["最近放上的盘子先取走", "后调用的函数先返回", "只在一端执行入栈和出栈"], ["2", "B", "1"]];
  for (const [i, segment] of round.segments.entries()) {
    const id = segment.task_id;
    expect((await page.request.post(`/api/v1/tasks/${id}/actions`, {headers,data:{action:"accept"}})).ok()).toBeTruthy();
    const task = await (await page.request.get(`/api/v1/tasks/${id}`, {headers})).json();
    expect(task.questions).toHaveLength(3);
    for (const [j, question] of task.questions.entries()) {
      const saved = await page.request.post(`/api/v1/tasks/${id}/attempts`, {headers,data:{
        question_key:question.key, selected:answers[i][j], submission_id:crypto.randomUUID(),
      }});
      expect(saved.ok()).toBeTruthy();
    }
    const completed = await page.request.post(`/api/v1/tasks/${id}/actions`, {headers,data:{action:"complete"}});
    expect((await completed.json()).task.lifecycle).toBe("completed");
  }
  const context = await (await page.request.get("/api/v1/learning-context", {headers})).json();
  expect(context.initial_completed).toBe(true);
  expect(context.diagnostic.status).toBe("completed");
  await page.reload();
  await page.getByRole("button",{name:"当前学习安排"}).click();
  await page.getByRole("button",{name:"生成学习安排"}).click();
  const accept = page.getByRole("button", { name: "接受安排并开始" });
  await expect(accept).toBeVisible();
  await expect(page.getByText("应用：3 题，正确率 0%", { exact: true })).toBeVisible();
  await explain(page, "栈的应用题 3 道全错。推荐依据已经显示，下一步是回看资料。");
  await accept.click();
  await expect(page.getByRole("heading", { name: /先理解栈/ })).toBeVisible();
  await explain(page, "先读复习资料。系统会保留原来的作答证据，再用新题检验。");
  await page.getByRole("button", { name: "已完成复习，查看反馈" }).click();
  await page.getByRole("button", { name: "开始复测" }).click();
  await expect(page.getByRole("heading", { name: /空栈依次 push/ })).toBeVisible();
  await explain(page, "读完资料后换一组应用题复测，用新作答更新证据。");
  await finishSegment(page, ["3", "X", "8"]);
  await page.getByRole("button", { name: "返回学习空间" }).click();
  const sidebar = page.locator("aside.sidebar");
  await sidebar.getByRole("button", { name: "展开导航" }).click();
  await expect(sidebar.locator(".nav-link")).toHaveCount(0);
  await sidebar.getByRole("button", { name: /的用户菜单/ }).click();
  await page.getByRole("menuitem", { name: "学习记录" }).click();
  const portrait = page.getByRole("region", { name: "学习画像" });
  await portrait.getByRole("button", { name: "为我生成画像" }).click();
  await expect(portrait).toContainText("累计有效作答 12 次");
  await expect(portrait.getByRole("button", { name: "重新生成画像" })).toBeEnabled();
  const row = page.locator(".history-row").filter({ has: page.getByRole("heading", { name: /空栈依次 push/ }) });
  await expect(row).toHaveCount(1);
  await row.getByText("查看本次作答").click();
  await expect(row).not.toContainText("wf_stack_b1:v1");
  await expect(row).toContainText("你的选项：3");
  await explain(page, "学习记录保留了复测当时的题目版本和所选答案。");
  await row.getByRole("button", { name: /报告答案/ }).click();
  await expect(page.getByRole("heading", { name: "报告题目问题" })).toBeVisible();
});

test("学生从头像进入学习记录后可以返回学习地图", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("textbox", { name: "账号" }).fill("student2");
  await page.getByRole("button", { name: /进入学习空间/ }).click();
  await page.getByRole("button", { name: "student2 的用户菜单" }).click();
  await page.getByRole("menuitem", { name: "学习记录" }).click();
  await expect(page.getByRole("heading", { name: "学习记录", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "返回学习地图" }).click();
  await expect(page.getByRole("heading", { name: "学习地图", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "当前学习安排" })).toBeVisible();
});
