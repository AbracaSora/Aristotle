import { availableFlag } from "./fixtures/course";
import { expect, test } from "@playwright/test";
import { explain, readStep } from "./fixtures/student-demo";

test("全部答错仍锁定，订正两题解锁，最终小测通过才显示掌握", async ({ page }) => {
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
    await expect(root).toContainText("共 3 道练习题");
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
    await expect(intro).toContainText("共 3 道练习题");
    await expect(page.getByRole("radio")).toHaveCount(0);
    await page.getByRole("button", { name: "返回学习地图" }).click();
    await start.click();
    await expect(intro).toBeVisible();
    expect(tasks).toHaveLength(0);
    await intro.getByRole("button", { name: "开始练习" }).click();
    await expect(page.getByRole("button", { name: "返回学习地图" })).toBeVisible();
    expect(scopeChanges).toHaveLength(0);
    const entry = page.getByRole("region", { name: "课程掌握进度" });
    const practice = entry.getByRole("region", { name: "课程预设练习" });
    await expect(practice.locator("legend")).toBeVisible();
    expect(tasks).toHaveLength(1);
    const correctTexts = ["一对一", "0", "连续存储空间"];
    const wrongTexts = ["一对多", "1", "必须不连续"];
    for (let i = 0; i < 3; i++) {
        // Select by frozen option text; displayed option order may change per task.
        await expect(practice.locator("legend")).toContainText(`第 ${i + 1} 题`);
        await readStep(practice.locator("legend"), "question");
        await practice
            .locator(".option-row")
            .filter({ has: page.getByText(wrongTexts[i], { exact: true }) })
            .getByRole("radio")
            .check();
        await practice.getByRole("button", { name: "提交本题" }).click();
        await expect(practice.getByRole("status")).toContainText("答错了");
        await expect(practice.getByRole("status")).toContainText("你选了");
        await expect(practice.locator(".right .option-text")).toHaveText(correctTexts[i]);
        await expect(practice.locator(".wrong")).toContainText("你的选择");
        await expect(practice.locator(".right")).toContainText("正确答案");
        await expect(practice.getByRole("status")).not.toContainText("本题考查");
        await expect(practice.getByText(`本轮已答 ${i + 1} / 3 题`)).toBeVisible();
        await page.getByRole("button", { name: "打开学习助手" }).click();
        const assistant = page.getByRole("dialog", { name: "学习助手" });
        await expect(assistant.getByRole("button", { name: "解释上一题" })).toHaveCount(0);
        await expect(assistant.getByRole("log")).not.toContainText(await practice.locator("legend span").innerText());
        await expect(assistant.getByRole("group", { name: "快捷提问" }).getByRole("button")).toHaveCount(4);
        await expect(assistant.getByRole("button", { name: "分析我的错误" })).toBeVisible();
        await expect(assistant.getByRole("button", { name: "给我提示" })).toHaveCount(0);
        await assistant.getByRole("button", { name: "解释本题" }).click();
        await expect(assistant.locator(".reply p")).toHaveText(await practice.locator(".verdict p").innerText());
        await assistant.getByRole("button", { name: "关闭学习助手" }).click();
        await readStep(practice.getByRole("status"), "feedback");
        const match = (await practice.getByRole("status").innerText()).match(/正确选项 ([A-H])/);
        expect(match).toBeTruthy();

        await practice.getByRole("button", { name: i < 2 ? "下一题" : "查看本轮结果" }).click();
    }
    const progressDetails = entry.locator(".milestone summary");
    await expect(practice.getByRole("progressbar", { name: "本轮进度" })).toHaveCount(0);
    await expect(entry.getByText(/各题最近一次答对 0 道/)).toBeHidden();
    await progressDetails.click();
    await expect(entry.getByText(/各题最近一次答对 0 道/)).toBeVisible();
    await expect(practice.locator(".review-disclosure")).toHaveCount(0);
    await expect(practice).toContainText("待复习 3 题");
    await expect(entry).toHaveClass(/lesson-results/);
    await expect(entry).toHaveCSS("border-top-width", "1px");
    await expect(practice).toHaveCSS("box-shadow", "none");
    await expect(entry.getByRole("region", { name: "最终小测" })).toHaveCSS("box-shadow", "none");
    await explain(page, "三道预设题全部完成，最近答对数仍是零。");
    await page.getByRole("button", { name: "返回学习地图" }).click();
    await expect(child.getByRole("button", { name: "开始学习" })).toHaveCount(0);
    await expect(child.getByRole("button", { name: "前往解锁" })).toBeEnabled();
    await explain(page, "回到地图：先修正确率不足，后继知识点仍然锁定。");
    await expect(root).toContainText("再订正 2 题");
    await root.getByRole("button", { name: "订正练习" }).click();
    await page.getByRole("button", { name: "继续练习", exact: true }).click();
    await expect(page.getByText("本次为复习模式", { exact: true })).toBeVisible();
    await expect(practice.getByText("本轮已答 0 / 3 题")).toBeVisible();
    for (let i = 0; i < 2; i++) {
        await expect(practice.locator("legend")).toContainText(`第 ${i + 1} 题`);
        await readStep(practice.locator("legend"), "question");
        await practice
            .locator(".option-row")
            .filter({ has: page.getByText(/^(一对一|0|连续存储空间)$/) })
            .getByRole("radio")
            .check();
        await practice.getByRole("button", { name: "提交本题" }).click();
        await expect(practice.getByText(`本轮已答 ${i + 1} / 3 题`)).toBeVisible();
        await readStep(practice.getByRole("status"), "feedback");
        await practice.getByRole("button", { name: "下一题" }).click();
    }
    await map();
    await expect(child.getByRole("button", { name: "开始学习" })).toBeEnabled();
    await expect(child).not.toContainText(/推荐起点|推荐下一步/);
    await expect(child.locator(".prerequisites")).toBeHidden();
    const toggle = child.locator(".point-toggle");
    await expect(toggle).toHaveAttribute("aria-expanded", "false");
    await toggle.press("Enter");
    await expect(child.getByRole("button", { name: /先修已达标.*线性结构基础/ })).toBeVisible();
    await expect(child.getByRole("button", { name: "进入小测" })).toBeDisabled();
    await expect(child.locator(".point-details")).not.toContainText(/最近答对|最终小测/);
    await toggle.press("Space");
    await expect(child.locator(".prerequisites")).toBeHidden();
    await explain(page, "订正两题后，前驱达到 2/3，后继「栈的概念」已经解锁。");
    await root.getByRole("button", { name: "继续学习" }).click();
    await page.getByRole("button", { name: "继续练习", exact: true }).click();
    await expect(practice.getByText("本轮已答 2 / 3 题")).toBeVisible();
    const paper = entry.getByRole("region", { name: "最终小测" });
    await expect(entry.locator(".milestone")).toHaveCount(0);
    await expect(paper).toHaveCount(0);
    await practice
        .locator(".option-row")
        .filter({ has: page.getByText(/^(一对多|1|必须不连续)$/) })
        .getByRole("radio")
        .check();
    await practice.getByRole("button", { name: "提交本题" }).click();
    const results = practice.getByRole("button", { name: "查看本轮结果" });
    await expect(results).toBeVisible();
    await expect(entry.locator(".milestone")).toHaveCount(0);
    await expect(paper).toHaveCount(0);
    await results.click();
    await expect(progressDetails).toContainText("已满足先修要求");
    await progressDetails.click();
    await expect(entry.getByRole("heading", { name: "课程进度 · 预设题已完成" })).toBeVisible();
    await expect(entry.locator(".milestone")).toContainText("各题最近一次答对 2 道");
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
    for (let i = 3; i <= 5; i++) {
        await expect(paper.getByRole("group")).toHaveCount(1);
        await expect(paper.locator("legend")).toContainText("第 " + i + " 题");
        await readStep(paper.getByRole("group"), "question");
        await first.check();
        if (i < 5) await next.click();
    }
    await expect(handIn).toHaveCount(0);
    await paper.getByRole("button", { name: "补答第 2 题" }).click();
    await expect(paper.locator("legend")).toContainText("第 2 题");
    await first.check();
    await expect(handIn).toBeEnabled();
    const nav = paper.getByRole("navigation", { name: "小测题号" });
    await nav.getByRole("button", { name: "第 5 题，已答" }).click();
    await expect(paper.locator("legend")).toContainText("第 5 题");
    await expect(first).toBeChecked();
    await expect(paper.getByText("已答 5 / 5 题")).toBeVisible();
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
    expect(submissions).toEqual([["A", "A", "A", "A", "A"]]);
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
    await expect(entry.getByRole("heading", { name: "课程进度 · 已掌握" })).toBeVisible();
    await paper.getByRole("button", { name: "查看结果" }).click();
    await expect(paper.getByRole("status")).toContainText("小测通过");
});
