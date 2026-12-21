import { expect, test, type Page } from "@playwright/test";
import { explain, readStep } from "./fixtures/student-demo";

async function finishPoint(page: Page, answers: string[]) {
    const quiz = page.getByRole("region", { name: "课程预设练习" });
    for (let index = 0; index < answers.length; index++) {
        await expect(quiz.locator("legend")).toContainText(`第 ${index + 1} 题`);
        await readStep(quiz.locator("legend"), "question");
        await quiz
            .locator(".option-row")
            .filter({ has: page.getByText(new RegExp(`^(${answers.join("|")})$`)) })
            .getByRole("radio")
            .check();
        await quiz.getByRole("button", { name: "提交本题" }).click();
        await expect(quiz.getByRole("status")).toContainText("正确选项");
        await readStep(quiz.getByRole("status"), "feedback");
        await quiz.getByRole("button", { name: index === answers.length - 1 ? "查看本轮结果" : "下一题" }).click();
    }
}

test("学生自主选点、复习并按需申请报告，系统不自动分配下一任务", async ({ page }) => {
    const username = "map-check";
    const password = "demo-password";
    const assignments: string[] = [];
    const selectedPoints: string[] = [];
    page.on("request", (request) => {
        if (request.method() !== "POST") return;
        if (/\/api\/v1\/(recommendations|diagnostics)$/.test(request.url())) assignments.push(request.url());
        if (request.url().endsWith("/tasks")) selectedPoints.push(request.postDataJSON().knowledge_id);
    });
    await page.goto("/", { waitUntil: "domcontentloaded" });
    await page.getByRole("textbox", { name: "账号" }).fill(username);
    await page.getByRole("textbox", { name: "密码" }).fill(password);
    await page.getByRole("button", { name: /进入学习空间/ }).click();
    await page.getByRole("button", { name: "数据结构", exact: true }).click();
    await page.getByRole("button", { name: "线性结构与栈", exact: true }).click();
    await expect(page.getByRole("button", { name: "当前学习安排" })).toHaveCount(0);
    await expect(page.locator(".route-panel")).not.toContainText(/推荐起点|推荐下一步/);
    const point = (name: string) =>
        page.locator(".curriculum-node").filter({ has: page.getByText(name, { exact: true }) });
    async function enter(name: string) {
        const action = point(name).getByRole("button", { name: /^(开始学习|继续学习|订正练习|复习)$/ });
        await action.click();
        const intro = page.getByRole("region", { name: "知识点简介" });
        const practice = page.getByRole("region", { name: "课程预设练习" });
        await expect(intro.or(practice)).toBeVisible();
        if (await intro.isVisible()) await intro.getByRole("button", { name: "开始练习", exact: true }).click();
    }
    const back = page.getByRole("button", { name: "返回学习地图" });
    await explain(page, "从地图选择已解锁的知识点，完成后自行选择栈。");
    expect(selectedPoints).toEqual([]);
    await enter("线性结构基础");
    await finishPoint(page, ["一对一", "0", "连续存储空间"]);
    await back.click();
    expect(selectedPoints).toEqual(["linear"]);
    await expect(point("栈的概念").getByRole("button", { name: "开始学习" })).toBeEnabled();
    await enter("栈的概念");
    await finishPoint(page, ["最近放上的盘子先取走", "后调用的函数先返回", "元素必须是整数"]);
    await expect(page.getByRole("progressbar", { name: "本轮正确率" })).toContainText("67%");
    await expect(page.getByText("查看下一步安排")).toHaveCount(0);
    await back.click();
    expect(selectedPoints).toEqual(["linear", "stack"]);
    await explain(page, "回到原章节后，自主选择订正练习。");
    await enter("栈的概念");
    await finishPoint(page, ["最近放上的盘子先取走", "后调用的函数先返回", "只在一端执行入栈和出栈"]);
    await expect(page.getByRole("progressbar", { name: "本轮正确率" })).toContainText("100%");
    await back.click();
    expect(selectedPoints).toEqual(["linear", "stack", "stack"]);
    expect(assignments).toEqual([]);
    await page.getByRole("button", { name: username + " 的用户菜单" }).click();
    await page.getByRole("menuitem", { name: "学习记录" }).click();
    const report = page.locator(".report-panel");
    await expect(report.getByRole("heading", { name: "整体学习报告" })).toBeVisible();
    const generate = report.getByRole("button", { name: "生成 / 更新整体报告" });
    await expect(generate).toBeEnabled();
    const requested = page.waitForRequest(
        (request) => request.method() === "POST" && request.url().endsWith("/me/learning-report"),
    );
    await generate.click();
    expect((await requested).postDataJSON().request_id).toBeTruthy();
    await expect(report).toContainText("根据有效提交生成的整体报告");
    await expect(generate).toBeEnabled();
    const rounds = page.locator(".round-panel article");
    await expect(rounds).toHaveCount(3);
    const review = rounds.filter({ has: page.getByRole("button", { name: /栈的概念.*3\/3/ }) });
    await review.locator(".round-toggle").click();
    const question = review.locator("details.question").filter({ has: page.getByText(/栈与一般线性表相比/) });
    await question.locator("summary").click();
    await expect(question).toContainText("只在一端执行入栈和出栈");
    await expect(question).toContainText("所选：");
    await expect(question).not.toContainText("c3:v1");
    await question.getByRole("button", { name: "反馈题目" }).click();
    await expect(page.getByRole("dialog")).toContainText("报告题目问题");
});

test("学生从头像进入学习记录后可以返回学习地图", async ({ page }) => {
    await page.goto("/", { waitUntil: "domcontentloaded" });
    await page.getByRole("textbox", { name: "账号" }).fill("student2");
    await page.getByRole("button", { name: /进入学习空间/ }).click();
    await page.getByRole("button", { name: "student2 的用户菜单" }).click();
    await page.getByRole("menuitem", { name: "学习记录" }).click();
    await expect(page.getByRole("heading", { name: "学习记录", exact: true })).toBeVisible();
    await page.getByRole("button", { name: "返回学习地图" }).click();
    await expect(page.getByRole("heading", { name: "学习地图", exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "当前学习安排" })).toHaveCount(0);
});
