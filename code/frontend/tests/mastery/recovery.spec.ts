import { expect, test, type Page } from "@playwright/test";

async function enterPoint(page: Page) {
    await page.getByRole("button", { name: "数据结构", exact: true }).click();
    await page.getByRole("button", { name: "基本概念", exact: true }).click();
    await page
        .locator(".curriculum-node")
        .filter({ hasText: "数据、逻辑结构与存储结构" })
        .getByRole("button", { name: /开始学习|继续学习/ })
        .click();
}

async function openIntro(page: Page, account: string) {
    const registered = await page.request.post("/api/v1/auth/register", {
        data: { username: account, password: "demo-password" },
    });
    expect(registered.ok()).toBeTruthy();
    await page.goto("/");
    await page.getByRole("textbox", { name: "账号" }).fill(account);
    await page.getByRole("textbox", { name: "密码" }).fill("demo-password");
    await page.getByRole("button", { name: "进入学习空间" }).click();
    await enterPoint(page);
}

test("选答及快速改答串行保存，不翻题也保留最后选择", async ({ page }) => {
    await openIntro(page, "draft-check");
    await page.getByRole("button", { name: /^(开始|继续)练习$/ }).click();
    const writes: { revision: number; answers: Record<string, string> }[] = [];
    let release!: () => void;
    const gate = new Promise<void>((r) => (release = r));
    await page.route("**/tasks/*/draft", async (route) => {
        writes.push(route.request().postDataJSON());
        if (writes.length === 1) await gate;
        await route.continue();
    });
    const radios = page.locator(".mastery").getByRole("radio");
    await radios.first().check();
    await expect.poll(() => writes.length, { timeout: 2200 }).toBe(1);
    await radios.nth(1).check();
    await radios.nth(2).check();
    expect(writes.length).toBe(1);
    release();
    await expect(page.getByText("草稿已保存", { exact: true })).toBeVisible();
    expect(writes.map((w) => w.revision)).toEqual([0, 1]);
    expect(Object.values(writes[1].answers)).toEqual([await radios.nth(2).getAttribute("value")]);
    await page.reload();
    await enterPoint(page);
    await page.getByRole("button", { name: /^(开始|继续)练习$/ }).click();
    await expect(radios.nth(2)).toBeChecked();
    await page.route(
        "**/tasks/*/draft",
        (r) => r.fulfill({ status: 409, json: { error: { message: "草稿已更新" } } }),
        { times: 1 },
    );
    await radios.first().check();
    await expect(page.getByText(/已恢复最新选择/)).toBeVisible();
    await expect(radios.nth(2)).toBeChecked();
});

test("加练遇到冲突后恢复在途任务，可以结束且不会重复申请", async ({ page }) => {
    await openIntro(page, "practice-check");
    let posts = 0;
    await page.route("**/knowledge-points/*/ai-practices", (route) => {
        if (route.request().method() === "POST") {
            posts++;
            return route.fulfill({ status: 409, json: { error: { message: "已有加练" } } });
        }
        return route.fulfill({ json: { items: posts ? [{ practice_id: "existing", status: "generating" }] : [] } });
    });
    await page.route("**/ai-practices/existing", (r) =>
        r.fulfill({
            json: {
                practice_id: "existing",
                status: "ready",
                questions: ["已答题", "未答题"].map((stem, i) => ({
                    key: String(i),
                    stem,
                    options: [{ id: "A", text: "选项" }],
                })),
                feedback: [{ question_key: "0", correct: true, answer: { option_id: "A" }, explanation: "解析" }],
            },
        }),
    );
    await page.route("**/ai-practices/existing/abandon", (r) => r.fulfill({ json: {} }));
    await page.getByRole("button", { name: "个人 AI 加练" }).click();
    await expect.soft(page.getByText(/已授权.*资料/)).toBeVisible({ timeout: 1800 });
    await page.getByRole("button", { name: "申请加练" }).click();
    const end = page.getByRole("button", { name: "结束本轮加练" });
    await expect(end).toBeVisible({ timeout: 2200 });
    await expect(page.locator(".drill legend")).toContainText("未答题");
    await expect(page.getByText(/已恢复本轮进度/)).toBeVisible();
    const drill = page.locator(".drill");
    const back = drill.getByRole("button", { name: "返回", exact: true });
    await expect(drill.locator(".sheet-actions")).toContainText("返回");
    await expect(drill.getByRole("button", { name: /保存|问助手/ })).toHaveCount(0);
    await drill.getByRole("radio").check();
    await drill.getByRole("button", { name: "上一题" }).click();
    await expect(drill.locator(".feedback")).toContainText("解析");
    await drill.getByRole("button", { name: "第 2 题，未答" }).click();
    await expect(drill.getByRole("radio")).toBeChecked();
    await back.click();
    let release!: () => void;
    const waiting = new Promise<void>((resolve) => (release = resolve));
    await page.route("**/ai-practices/existing", async (route) => {
        await waiting;
        await route.fallback();
    });
    const detail = page.waitForRequest("**/ai-practices/existing");
    await page.getByRole("button", { name: "个人 AI 加练" }).click();
    await detail;
    try {
        expect(await page.getByRole("button", { name: "申请加练" }).isVisible()).toBe(false);
        await expect(page.getByRole("region", { name: "知识点简介" })).toBeVisible();
    } finally {
        release();
    }
    await expect(drill.locator("legend")).toContainText("未答题");
    await end.click();
    await expect(page.getByRole("button", { name: "申请加练" })).toBeEnabled();
    expect(posts).toBe(1);
});

test("登录等待按响应头生效，换账号可用，切回仍受限，到期可登录", async ({ page }) => {
    await page.clock.install();
    await page.goto("/");
    let calls = 0;
    await page.route("**/auth/login", (r) => {
        calls++;
        return r.fulfill({ status: 429, headers: { "Retry-After": "12" }, json: { error: { message: "稍后重试" } } });
    });
    const name = page.getByRole("textbox", { name: "账号" });
    await name.fill("student1");
    const login = page.getByRole("button", { name: "进入学习空间" });
    await login.click();
    await expect(page.getByText(/\d+ 秒后重试/)).toBeVisible({ timeout: 2200 });
    await expect(login).toBeDisabled();
    await name.fill("student2");
    await expect(login).toBeEnabled();
    await name.fill("student1");
    await expect(login).toBeDisabled();
    await name.press("Enter");
    expect(calls).toBe(1);
    await page.clock.fastForward(13000);
    await expect(login).toBeEnabled();
});

test("个人加练复用普通卷布局，悬浮助手绑定本题并逐题提交", async ({ page }) => {
    await openIntro(page, "drill-layout");
    const button = (name: string) => page.getByRole("button", { name, exact: true });
    await button("个人 AI 加练").click();
    await button("申请加练").click();
    const drill = page.locator(".drill");
    await expect(drill.locator("legend")).toBeVisible();
    const bounds = async (name: string) => (await button(name).boundingBox())!;
    const body = (await drill.locator(".question-body").boundingBox())!;
    expect((await bounds("返回")).y).toBeLessThan(body.y);
    await expect(drill.getByRole("button", { name: /平台提示|获取本题提示/ })).toHaveCount(0);
    expect((await bounds("上一题")).x).toBeLessThan(body.x);
    expect((await bounds("下一题")).x).toBeGreaterThan(body.x + body.width);
    await button("打开学习助手").click();
    await expect(page.getByPlaceholder("问问这道题…")).toBeVisible();
    const hint = button("获取本题提示");
    await expect(page.locator(".platform-hint")).toContainText("学习分析");
    const requested = page.waitForResponse("**/ai-practices/*/hints/*");
    await hint.click();
    expect((await requested).ok()).toBeTruthy();
    await expect(page.locator(".platform-result")).toContainText("约束条件");
    await button("关闭学习助手").click();
    await expect(drill.locator(".tip")).toContainText("约束条件");
    await drill.getByRole("radio").first().check();
    await button("提交本题").click();
    await expect(drill.locator(".feedback")).toBeVisible();
    await button("打开学习助手").click();
    await expect(page.getByPlaceholder("问问这道题…")).toBeVisible();
    await expect(hint).toHaveCount(0);
    await button("关闭学习助手").click();
    await button("下一题").click();
    await expect(drill.locator("legend")).toContainText("第 2 题");
    await expect(button("提交本题")).toBeDisabled();
    let attempted = 0;
    await page.route("**/ai-practices/*/answers", async (route) => {
        attempted++;
        expect((await route.fetch()).ok()).toBeTruthy();
        await route.fulfill({ status: 409, json: { error: { message: "本题已在另一窗口提交" } } });
    });
    await drill.getByRole("radio").last().check();
    await button("提交本题").click();
    await expect(drill).toContainText("本题已在另一窗口提交");
    await expect(drill.locator(".feedback")).toBeVisible();
    await expect(button("返回")).toBeEnabled();
    expect(attempted).toBe(1);
});

test("首次查询加练失败只显示重试，确认无在途任务后才可申请", async ({ page }) => {
    await openIntro(page, "drill-retry");
    await page.route("**/knowledge-points/*/ai-practices", (r) => r.fulfill({ status: 503, json: {} }), { times: 1 });
    const button = (name: string) => page.getByRole("button", { name, exact: true });
    await button("个人 AI 加练").click();
    await expect(button("重试")).toBeVisible();
    await expect(button("申请加练")).toHaveCount(0);
    await button("重试").click();
    await expect(button("申请加练")).toBeEnabled();
});

test("桌面知识点简介整体垂直居中，返回导航保留在顶部", async ({ page }) => {
    await openIntro(page, "intro-center");
    const intro = page.getByRole("region", { name: "知识点简介" });
    await expect(intro).toBeVisible();
    for (const height of [720, 960]) {
        await page.setViewportSize({ width: 1440, height });
        const box = (await intro.boundingBox())!;
        const back = (await page.getByRole("button", { name: "返回学习地图" }).boundingBox())!;
        expect(Math.abs(box.y + box.height / 2 - height / 2)).toBeLessThan(2);
        expect(back.y).toBeLessThan(48);
        expect(back.y + back.height).toBeLessThan(box.y);
    }
});

test("普通卷仅本题答疑可获取平台提示，失败可重试，换题后不串题", async ({ page }) => {
    await openIntro(page, "hint-check");
    const button = (name: string) => page.getByRole("button", { name, exact: true });
    const hint = button("获取本题提示");
    const sheet = page.locator(".mastery");
    await button("开始练习").click();
    await expect(sheet.locator("legend")).toBeVisible();
    await expect(sheet.getByRole("button", { name: /平台提示|获取本题提示/ })).toHaveCount(0);
    await button("打开学习助手").click();
    const chat = page.locator(".tutor");
    await expect(chat).toContainText("不计入独立答对");
    await chat.getByText("知识点", { exact: true }).click();
    await expect(hint).toHaveCount(0);
    await chat.getByText("本题答疑", { exact: true }).click();
    const path = "**/tasks/*/hints/*";
    await page.route(path, (r) => r.fulfill({ status: 409, json: { error: { message: "提示状态已变化" } } }), {
        times: 1,
    });
    const reread = page.waitForResponse((r) => /\/tasks\/[^/]+$/.test(r.url()) && r.request().method() === "GET");
    await hint.click();
    expect((await reread).ok()).toBeTruthy();
    await expect(chat.getByRole("alert")).toContainText("提示状态已变化");
    await page.route(path, (r) => r.fulfill({ status: 502, json: {} }), { times: 1 });
    await button("重试本题提示").click();
    await expect(chat.getByRole("alert")).toBeVisible();
    const sent = page.waitForResponse(path);
    await button("重试本题提示").click();
    expect((await sent).ok()).toBeTruthy();
    await expect(chat.getByRole("log")).toContainText("约束条件");
    await expect(hint).toHaveCount(0);
    await button("关闭学习助手").click();
    await expect(sheet.locator(".tip")).toContainText("约束条件");
    await button("下一题").click();
    await expect(sheet.locator(".tip")).toHaveCount(0);
    await button("打开学习助手").click();
    await expect(hint).toBeVisible();
    await expect(chat.getByRole("log")).not.toContainText("约束条件");
});

test("使用提示后全对仍保留原分，回看只能补证，不能再申请提示", async ({ page }) => {
    await openIntro(page, "hint-score");
    const button = (name: string) => page.getByRole("button", { name, exact: true });
    await button("开始练习").click();
    const sheet = page.locator(".mastery");
    await expect(sheet.locator("legend")).toBeVisible();
    await button("打开学习助手").click();
    await button("获取本题提示").click();
    await expect(page.locator(".platform-result")).toBeVisible();
    await button("关闭学习助手").click();
    for (let i = 1; i <= 12; i++) {
        await expect(sheet.locator("legend")).toContainText(`第 ${i} 题`);
        await sheet.locator('input[value="A"]').check();
        if (i < 12) await button("下一题").click();
    }
    await button("整卷提交").click();
    await expect(page.locator(".round-summary")).toContainText("答对 12 题");
    await expect(page.getByLabel("学习资格")).toContainText("独立答对 11 题");
    await expect(button("生成并开始")).toBeEnabled();
    await button("回看试卷").click();
    await button("第 1 题，可做变式").click();
    await expect(button("独立补证变式")).toBeVisible();
    await button("打开学习助手").click();
    await expect(page.getByPlaceholder("问问这道题…")).toBeVisible();
    await expect(button("获取本题提示")).toHaveCount(0);
});
