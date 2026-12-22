import { availableFlag, finishSheet } from "./fixtures/course";
import { expect, test } from "@playwright/test";
import { explain, readStep } from "./fixtures/student-demo";

test("全部答错仍锁定，独立答对三分之二解锁，最终小测通过才显示掌握", async ({ page }) => {
    if (!test.info().config.metadata.studentDemo) test.setTimeout(75_000);
    await page.goto("/");
    await page.getByRole("textbox", { name: "账号" }).fill("student2");
    await page.getByRole("textbox", { name: "密码" }).fill("demo-password");
    await page.getByRole("button", { name: /进入学习空间/ }).click();
    async function map() {
        await page.getByRole("link", { name: "Aristotle 首页" }).click();
        await page.getByRole("button", { name: "数据结构", exact: true }).click();
        await page.getByRole("button", { name: "线性结构与栈", exact: true }).click();
    }
    const root = page
        .locator(".curriculum-node")
        .filter({ has: page.locator(".point-title").getByText("线性结构基础", { exact: true }) });
    const child = page
        .locator(".curriculum-node")
        .filter({ has: page.locator(".point-title").getByText("栈的概念", { exact: true }) });
    const scopeChanges: string[] = [];
    page.on("request", (request) => {
        if (/\/(diagnostics|learning-scope|recommendations)$/.test(request.url())) scopeChanges.push(request.url());
    });
    await map();
    await page.getByRole("button", { name: "返回章节" }).click();
    await page.getByRole("button", { name: "栈操作", exact: true }).click();
    const ops = page
        .locator(".curriculum-node")
        .filter({ has: page.locator(".point-title").getByText("栈操作与分析", { exact: true }) });
    await expect(ops.getByRole("button", { name: "开始学习" })).toHaveCount(0);
    await expect(ops.getByRole("button", { name: "前往解锁" })).toBeEnabled();
    await expect(ops).toContainText("先学「线性结构基础」");
    await ops.locator(".point-toggle").click();
    await ops.getByRole("button", { name: /先学.*栈的概念.*线性结构与栈/ }).click();
    await expect(child.locator(".point-toggle")).toBeFocused();
    await expect(child.locator(".point-summary")).not.toContainText("线性结构基础");
    await expect(child.getByRole("button", { name: "开始学习" })).toHaveCount(0);
    await expect(child.getByRole("button", { name: "前往解锁" })).toBeEnabled();
    await child.getByRole("button", { name: /先学.*线性结构基础/ }).click();
    await expect(root.locator(".point-title")).toBeFocused();
    await expect(root).not.toHaveAttribute("style", /background-color/);
    const canvas = page.frameLocator('iframe[title="科目随机地形知识地图"]').getByRole("img");
    // The root is the only available flag in this chapter. Tap its painted face.
    await expect.poll(() => availableFlag(canvas).catch(() => null)).not.toBeNull();
    const flag = await availableFlag(canvas);
    await page.emulateMedia({ reducedMotion: "no-preference" });
    await canvas.click({ position: flag });
    await expect(root).toHaveAttribute("style", /background-color/);
    await expect(child).not.toHaveAttribute("style", /background-color/);
    await expect(root).toContainText("共 12 道练习题");
    await expect(root).not.toContainText("完成全部练习且答对至少");
    await expect(root.locator(".point-title")).toBeFocused();
    await expect(root).not.toHaveAttribute("style", /background-color/);
    const tasks: string[] = [];
    page.on("request", (request) => {
        if (request.method() === "POST" && request.url().endsWith("/tasks")) tasks.push(request.url());
    });
    const start = root.getByRole("button", { name: "开始学习" });
    await start.click();
    const intro = page.getByRole("region", { name: "知识点简介" });
    await expect(intro).toContainText("线性结构把元素");
    await expect(intro).toContainText("共 12 道练习题");
    await expect(page.getByRole("radio")).toHaveCount(0);
    async function returnToPoint(control: ReturnType<typeof page.getByRole>) {
        const progress = page.waitForResponse("**/api/v1/progress");
        await control.click();
        await progress;
        const chapter = page.getByRole("button", { name: "线性结构与栈", exact: true });
        await expect(chapter.or(root)).toBeVisible();
        if (await chapter.isVisible()) await chapter.click();
        await expect(root).toBeVisible();
    }
    await returnToPoint(page.getByRole("button", { name: "返回学习地图" }));
    await start.click();
    await expect(intro).toBeVisible();
    expect(tasks).toHaveLength(0);
    await intro.getByRole("button", { name: "开始练习" }).click();
    await expect(page.getByRole("button", { name: "保存并暂停" })).toBeVisible();
    expect(scopeChanges).toHaveLength(0);
    const entry = page.getByRole("region", { name: "课程掌握进度" });
    const practice = entry.getByRole("region", { name: "课程预设练习" });
    await expect(practice.locator("legend")).toBeVisible();
    expect(tasks).toHaveLength(1);
    const progressDetails = practice.getByRole("region", { name: "学习资格" });
    const paper = entry.getByRole("region", { name: "最终小测" });
    const retry = practice.getByRole("button", { name: "重新练习" });
    const back = page.getByRole("tab", { name: "学习地图", exact: true });
    async function resumeResult() {
        await root.getByRole("button", { name: /^(继续学习|订正练习|复习|开始学习)$/ }).click();
        await intro.getByRole("button", { name: /^(开始|继续)练习$/ }).click();
        await expect(progressDetails).toBeVisible();
    }
    await finishSheet(practice, 12);
    await expect(progressDetails).toContainText("待达标");
    await expect(progressDetails).toContainText("待解锁");
    await practice.getByRole("button", { name: "回看试卷" }).click();
    await expect(practice.locator(".wrong")).toContainText("你的选择");
    await expect(practice.locator(".right")).toContainText("正确答案");
    await expect(practice.locator(".feedback")).toContainText("答错了");
    await expect(practice.getByRole("button", { name: "错题变式" })).toBeEnabled();
    await practice.getByRole("button", { name: "返回本轮结果" }).click();
    await returnToPoint(back);
    await expect(child.getByRole("button", { name: "前往解锁" })).toBeEnabled();
    await expect(root.locator(".goal")).toContainText("先修未达标，查看错题与提示补证");
    await resumeResult();
    await retry.click();
    await expect(practice.locator(".sheet-index button")).toHaveCount(9);
    await finishSheet(practice, 3);
    await expect(progressDetails).toContainText("已满足");
    await expect(progressDetails).toContainText("待解锁");
    await explain(page, "重练独立答对 6/9，达到先修要求。仍有错题，小测尚未解锁。");
    await returnToPoint(back);
    await expect(child.getByRole("button", { name: "开始学习" })).toBeEnabled();
    await expect(root.locator(".goal")).toContainText("先修已达标，订正错题后可参加小测");
    const toggle = child.locator(".point-toggle");
    await toggle.press("Enter");
    await expect(child.getByRole("button", { name: /先修已达标.*线性结构基础/ })).toBeVisible();
    await toggle.press("Space");
    await expect(child.locator(".prerequisites")).toBeHidden();
    await resumeResult();
    await retry.click();
    await finishSheet(practice);
    await expect(progressDetails).toContainText("可参加");
    await expect(progressDetails).toContainText("未掌握");
    await explain(page, "达到先修门槛后还可以参加最终小测。本场演示使用受控模型出卷。");
    await entry.getByRole("button", { name: /生成并开始/ }).click();
    await expect(paper.locator("legend")).toBeVisible();
    await expect(practice).toBeHidden();
    await expect(progressDetails).toBeHidden();
    await expect(entry).not.toHaveClass(/lesson-results/);
    await expect(paper).not.toHaveClass(/lesson-results/);
    await expect(paper.getByRole("button", { name: /提示|助手|追问/ })).toHaveCount(0);
    await expect(paper.locator(".practice-session legend")).toContainText("第 1 题");
    const previous = paper.getByRole("button", { name: "上一题" });
    const next = paper.getByRole("button", { name: "下一题" });
    const handIn = paper.getByRole("button", { name: "提交整卷" });
    const first = paper
        .locator(".option-row")
        .filter({ has: page.getByText("栈顶", { exact: true }) })
        .getByRole("radio");
    const submissions: string[][] = [];
    page.on("request", (request) => {
        if (request.url().endsWith("/submit") && request.method() === "POST") {
            submissions.push(
                request
                    .postDataJSON()
                    .answers.map((answer: { selected_option_id: string }) => answer.selected_option_id),
            );
        }
    });
    await expect(previous).toBeDisabled();
    await expect(handIn).toHaveCount(0);
    await paper.locator(".option-row").filter({ hasText: "栈底" }).getByRole("radio").check();
    await next.click();
    await expect(paper.locator("legend")).toContainText("第 2 题");
    await expect(first).not.toBeChecked();
    await expect(paper.locator(".practice-help")).toHaveCount(0);
    await page.goBack();
    await expect(progressDetails).toBeVisible();
    await paper.getByRole("button", { name: "继续小测" }).click();
    await expect(paper.locator("legend")).toContainText("第 2 题");
    await previous.click();
    await expect(paper.locator(".option-row").filter({ hasText: "栈底" }).getByRole("radio")).toBeChecked();
    await first.check();
    await next.click();
    await next.click();
    for (let i = 3; i <= 6; i++) {
        await expect(paper.getByRole("group")).toHaveCount(1);
        await expect(paper.locator("legend")).toContainText("第 " + i + " 题");
        await readStep(paper.getByRole("group"), "question");
        await first.check();
        if (i < 6) await next.click();
    }
    await expect(handIn).toHaveCount(0);
    await paper.getByRole("button", { name: "补答第 2 题" }).click();
    await expect(paper.locator("legend")).toContainText("第 2 题");
    await first.check();
    await expect(handIn).toBeEnabled();
    const nav = paper.getByRole("navigation", { name: "小测题号" });
    await nav.getByRole("button", { name: "第 6 题，已答" }).click();
    await expect(paper.locator("legend")).toContainText("第 6 题");
    await expect(first).toBeChecked();
    await expect(paper.getByText("已答 6 / 6 题")).toBeVisible();
    expect(submissions).toHaveLength(0);
    await handIn.click();
    await page.getByRole("button", { name: "继续检查" }).click();
    expect(submissions).toHaveLength(0);
    await nav.getByRole("button", { name: "第 2 题，已答" }).click();
    await handIn.click();
    await page.getByRole("button", { name: "确认交卷" }).click();

    await explain(page, "最终小测通过，当前知识点才显示「已掌握」。");
    await expect(paper.getByRole("status")).toContainText("小测通过");
    await expect(paper.getByRole("button", { name: /追问解析/ })).toBeVisible();
    expect(submissions).toEqual([Array(6).fill("A")]);
    const detail = paper.getByRole("button", { name: /第 1 题 · 正确/ });
    await detail.press("Enter");
    await expect(paper.getByText("正确答案 A 栈顶")).toBeVisible();
    await expect(paper.getByText("你的答案 A 栈顶")).toBeVisible();
    expect(
        await page.evaluate(() => Object.keys(localStorage).filter((k) => k.startsWith("aristotle:paper:"))),
    ).toHaveLength(0);
    await detail.press("Space");
    await expect(detail).toHaveAttribute("aria-expanded", "false");
    await page.getByRole("button", { name: "返回本轮结果" }).click();
    await expect(progressDetails).toContainText("已掌握");
    await paper.getByRole("button", { name: "查看结果" }).click();
    await expect(paper.getByRole("status")).toContainText("小测通过");
    await returnToPoint(back);
    await expect(root.getByRole("button", { name: "复习", exact: true })).toBeVisible();
    await expect(root.locator(".goal")).toHaveCount(0);
    await page.getByRole("tab", { name: "学习记录", exact: true }).click();
    await expect(
        page.locator(".round-panel article").filter({ hasText: "小测" }).first().locator(".round-result"),
    ).toContainText("已掌握");
});
