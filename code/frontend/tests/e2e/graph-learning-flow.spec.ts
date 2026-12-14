import { incorrectLinear } from "./fixtures/linear-answers";
import { expect, test } from "@playwright/test";
import { explain, readStep } from "./fixtures/student-demo";

test("真实无已发布课程的图谱：首次全错、复习2/3解锁、画像与跨刷新恢复", async ({page}) => {
  const username = "图谱_" + Date.now();
  const register = await page.request.post("/api/v1/auth/register", {data:{username,password:"demo-password"}});
  expect(register.ok()).toBeTruthy();
  const headers = {Authorization:"Bearer " + (await register.json()).access_token};
  expect(await (await page.request.get("/api/v1/subjects", {headers})).json()).toEqual([]);
  await page.goto("/");
  await page.getByLabel("账号", {exact:true}).fill(username);
  await page.getByLabel("密码", {exact:true}).fill("demo-password");
  await page.getByRole("button", {name:"进入学习空间", exact:true}).click();
  await page.getByRole("button", {name:"线性结构与栈（演示章）", exact:true}).click();
  const root = page.locator(".curriculum-node").filter({has:page.getByText("线性结构基础", {exact:true})});
  const child = page.locator(".curriculum-node").filter({has:page.getByText("栈的概念", {exact:true})});
  const enter = () => root.getByRole("button", {name:"进入学习"}).click();
  await expect(child.getByRole("button", {name:"进入学习"})).toBeDisabled();
  await explain(page, "点击已解锁知识点直接练习，首次练习也逐题保存，不需要先做整章初诊。" );
  const firstResponse = page.waitForResponse(r => r.url().endsWith("/knowledge-points/linear/reviews"));
  await enter();
  const first = await (await firstResponse).json();
  expect(first.is_review).toBe(false);
  const quiz = page.getByRole("region", {name:"独立答题页面"});
  const answers = new Map<string,string>();
  for (let i = 0; i < 3; i++) {
    await readStep(quiz.locator(".question"), "question");
    await quiz.locator(".answers").getByText(incorrectLinear).click();
    const saved = page.waitForResponse(r => r.url().endsWith(`/tasks/${first.id}/attempts`));
    await quiz.getByRole("button", {name:"提交答案"}).click();
    const attempt = await (await saved).json();
    expect(attempt.correct).toBe(false);
    answers.set(attempt.question_key, attempt.answer);
    await readStep(quiz.locator(".feedback"), "feedback");
    await quiz.getByRole("button", {name:i < 2 ? "下一题" : "完成并查看结果"}).click();
  }
  await quiz.getByRole("button", {name:"返回学习地图"}).click();
  await expect(child.getByRole("button", {name:"进入学习"})).toBeDisabled();
  await explain(page, "三道题全部做过，但最近答案全错，后继仍锁定。重新点本知识点可进入复习。" );
  const reviewResponse = page.waitForResponse(r => r.url().endsWith("/knowledge-points/linear/reviews"));
  await enter();
  const review = await (await reviewResponse).json();
  expect(review.is_review).toBe(true);
  expect(review.id).not.toBe(first.id);
  for (let i = 0; i < 2; i++) {
    await readStep(quiz.locator(".question"), "question");
    await quiz.locator(".answers").getByText(answers.get(review.questions[i].key)!, {exact:true}).click();
    await quiz.getByRole("button", {name:"提交答案"}).click();
    await expect(quiz.locator(".feedback")).toContainText("回答正确");
    await readStep(quiz.locator(".feedback"), "feedback");
    if (i === 0) {
      await quiz.getByRole("button", {name:"返回学习空间"}).click();
      await expect(child.getByRole("button", {name:"进入学习"})).toBeDisabled();
      await enter();
      await expect(quiz.getByLabel("答题进度")).toHaveText("2 / 3");
    }
  }
  await quiz.getByRole("button", {name:"返回学习空间"}).click();
  await expect(child.getByRole("button", {name:"进入学习"})).toBeEnabled();
  await explain(page, "订正两题达到三分之二，后继立即解锁；本点未答完的复习仍可以继续。" );
  await page.reload();
  await page.getByRole("button", {name:"线性结构与栈（演示章）", exact:true}).click();
  await expect(child.getByRole("button", {name:"进入学习"})).toBeEnabled();
  await enter();
  await expect(quiz.getByLabel("答题进度")).toHaveText("3 / 3");
  await quiz.getByRole("button", {name:"返回学习空间"}).click();
  await page.getByRole("button", {name:/的用户菜单/}).click();
  await page.getByRole("menuitem", {name:"学习记录"}).click();
  await expect(page.locator(".history-row")).toHaveCount(5);
  const portrait = page.getByRole("region", {name:"学习画像"});
  await portrait.getByRole("button", {name:"为我生成画像"}).click();
  await expect(portrait).toContainText("累计有效作答 5 次");
  await page.reload();
  await page.getByRole("button", {name:/的用户菜单/}).click();
  await page.getByRole("menuitem", {name:"学习记录"}).click();
  await expect(portrait).toContainText("累计有效作答 5 次");
  await expect(portrait.getByRole("button", {name:"重新生成画像"})).toBeEnabled();
  await explain(page, "学习记录包含首次练习与复习，共五次有效作答。画像保存后刷新仍可读取。" );
});
