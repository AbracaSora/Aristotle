import { expect, test } from "@playwright/test";
test.beforeEach(async ({ page }) => {
    await page.goto("/");
    await page.getByRole("textbox", { name: "账号" }).fill("student2");
    await page.getByRole("textbox", { name: "密码" }).fill("demo-password");
    await page.getByRole("button", { name: /进入学习空间/ }).click();
    await page.getByRole("button", { name: "数据结构", exact: true }).click();
    await page.getByRole("button", { name: "基本概念", exact: true }).click();
    await page
        .locator(".curriculum-node")
        .filter({ hasText: "数据、逻辑结构与存储结构" })
        .getByRole("button", { name: /开始学习|继续学习/ })
        .click();
    await page.getByRole("button", { name: /^(开始|继续)练习$/ }).click();
    await expect(page.locator(".mastery")).toBeVisible();
});

const answer = "## 思路\n\n**复杂度** $O(n)$\n\n```python\nprint(1)\n```";
for (const question of [true, false]) {
    test((question ? "本题助手" : "学习助手") + "渲染回答，保留用户原文", async ({ page }) => {
        await page.route("**/learning-assistant", (r) => r.fulfill({ json: { answer } }));
        await page.getByRole("button", { name: "打开学习助手" }).click();
        if (!question) await page.getByRole("dialog").getByText("知识点", { exact: true }).click();
        await page.locator(".tutor textarea").first().fill("**用户原文**");
        await page.getByRole("button", { name: "发送提问", exact: true }).click();
        const log = page.getByRole("log");
        await expect(log).toContainText("**用户原文**");
        await expect(log.getByRole("heading", { name: "思路" })).toBeVisible({ timeout: 2000 });
        await expect(log.locator(".katex")).toHaveCount(1);
        await expect(log.locator("pre code span").first()).toBeVisible();
        await page.context().grantPermissions(["clipboard-read", "clipboard-write"]);
        if (question)
            await page.evaluate(() => {
                Object.defineProperty(navigator, "clipboard", { value: undefined, configurable: true });
            });
        await log.getByRole("button", { name: "复制代码" }).click();
        if (question) await page.evaluate(() => Reflect.deleteProperty(navigator, "clipboard"));
        await expect(log.getByText("已复制")).toBeVisible();
        expect(await page.evaluate(() => navigator.clipboard.readText())).toBe("print(1)\n");
        expect(await log.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(true);
    });
}

test("知识点快捷提问保留草稿与授权，使用和本题答疑相同的布局", async ({ page }) => {
    await page.getByRole("button", { name: "打开学习助手" }).click();
    const panel = page.getByRole("dialog", { name: "学习助手" });
    const composer = panel.locator(".composer:visible");
    const baseline = await composer.boundingBox();
    const suggestions = panel.getByRole("log").getByRole("group", { name: "快捷提问" });
    await expect(suggestions).toBeVisible();
    await expect(panel.locator("form .shortcuts")).toHaveCount(0);
    await panel.getByText("知识点", { exact: true }).click();
    await expect(suggestions.getByRole("button")).toHaveCount(4);
    const welcome = (await panel.locator(".messages:visible > .bubble").first().boundingBox())!;
    const prompts = (await suggestions.boundingBox())!;
    expect(prompts.y - welcome.y - welcome.height).toBeCloseTo(8, 0);
    expect(prompts.x).toBeCloseTo(welcome.x, 0);
    const input = panel.getByRole("textbox");
    await input.fill("我的草稿");
    await panel.locator(".permissions summary").click();
    await panel.getByText("学习记录", { exact: true }).click();
    await page.route("**/learning-assistant", (r) =>
        r.fulfill({ json: { answer: "**举例**", references: [{ title: "复习笔记", location: "第 1 段" }] } }),
    );
    const sent = page.waitForRequest("**/learning-assistant");
    await panel.getByRole("button", { name: "举个例子" }).click();
    expect((await sent).postDataJSON()).toMatchObject({ include_materials: false, include_statistics: true });
    await expect(panel.locator(".student:visible")).toContainText("例子");
    await expect(panel.locator(".assistant strong")).toHaveText("举例");
    await expect(input).toHaveValue("我的草稿");
    await expect(suggestions).toBeHidden();
    await expect(panel.locator(".permissions summary")).toContainText("参考资料 · 1");
    await panel.getByRole("log").getByText("参考资料").click();
    await expect(panel.getByText(/复习笔记/)).toBeVisible();
    expect((await composer.boundingBox())!.height).toBeCloseTo(baseline!.height, 0);
    await panel.getByRole("button", { name: "清空对话" }).click();
    await page.getByRole("button", { name: "取消", exact: true }).click();
    await expect(input).toHaveValue("我的草稿");
    await expect(suggestions).toBeHidden();
    await expect(panel.locator(".permissions summary")).toContainText("参考资料 · 1");
    await expect(panel.getByRole("log")).toContainText("举例");
    await panel.getByRole("button", { name: "清空对话" }).click();
    await page.getByRole("button", { name: "确认清空" }).click();
    await expect(input).toHaveValue("");
    await expect(panel.getByRole("log")).not.toContainText("举例");
});

test("学习助手逐次授权外部检索，停止等待后可以重新提问", async ({ page }) => {
    await page.getByRole("button", { name: "打开学习助手" }).click();
    const panel = page.getByRole("dialog", { name: "学习助手" });
    await panel.getByText("知识点", { exact: true }).click();
    const allow = panel.getByText(/仅本次允许/);
    await expect(allow).toHaveCount(0);
    await panel.locator(".permissions summary").click();
    await panel.getByText("已授权的个人资料").click();
    await allow.click();
    let release!: () => void;
    const gate = new Promise<void>((resolve) => (release = resolve));
    await page.route("**/learning-assistant", async (route) => {
        const body = route.request().postDataJSON();
        if (body.message === "等待") await gate;
        await route.fulfill({
            json: {
                answer: "答复" + body.message,
                retrieval_trace: [
                    body.allow_external_query ? { mode: "hybrid" } : { mode: "keyword", reason: "query_consent" },
                ],
                references: [],
            },
        });
    });
    async function ask(message: string) {
        await panel.getByRole("textbox").fill(message);
        const sent = page.waitForRequest("**/learning-assistant");
        await panel.getByRole("button", { name: "发送提问" }).click();
        return (await sent).postDataJSON();
    }
    expect((await ask("查笔记")).allow_external_query).toBe(true);
    await panel.getByText(/回答依据 ·/).click();
    await expect(panel.getByText("混合检索")).toBeVisible();
    expect((await ask("等待")).allow_external_query).toBe(false);
    await expect(panel.getByText(/正在思考….*[1-9] 秒/)).toBeVisible();
    await panel.getByRole("button", { name: "停止等待" }).click();
    await expect(panel.getByText(/已停止等待/)).toBeVisible();
    const next = await ask("新问题");
    release();
    expect(next.exchanges).toEqual([{ question: "查笔记", response: "答复查笔记" }]);
    await panel
        .getByText(/回答依据 ·/)
        .nth(1)
        .click();
    await expect(panel.getByText("关键词检索（未授权外部查询）")).toBeVisible();
    await expect(panel.getByRole("log")).not.toContainText("答复等待");
});

test("超时后一次重试直接发送原问题，保留输入框和新草稿", async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 962 });
    let release!: () => void;
    const gate = new Promise<void>((resolve) => (release = resolve));
    const bodies: Record<string, unknown>[] = [];
    await page.route("**/learning-assistant", async (route) => {
        bodies.push(route.request().postDataJSON());
        if (bodies.length === 1)
            return route.fulfill({ status: 504, contentType: "text/html", body: "Gateway Timeout" });
        await gate;
        await route.fulfill({
            json: { answer: "请查看 quiz_rule 和 `quiz_eligible`", tool_trace: ["knowledge_graph"] },
        });
    });
    await page.getByRole("button", { name: "打开学习助手" }).click();
    const panel = page.getByRole("dialog", { name: "学习助手" });
    const input = panel.getByRole("textbox");
    await input.fill("如何参加小测");
    await panel.getByRole("button", { name: "发送提问" }).click();
    await expect(panel.getByRole("alert")).toContainText("超时");
    await input.fill("下一条问题");
    await panel.getByRole("button", { name: "重试", exact: true }).click();
    await expect(input).toBeDisabled();
    await expect(input).toBeInViewport();
    release();
    await expect(input).toBeEnabled();
    await expect(panel.getByRole("log")).toContainText("小测资格", { timeout: 2500 });
    await expect(input).toHaveValue("下一条问题");
    await expect(page.getByText(/回答超时|无法读取的响应/)).toHaveCount(0);
    await expect(panel.getByText(/未授权学习记录或个人资料/)).toContainText("已查询 知识点关系");
    expect(bodies).toHaveLength(2);
    expect(bodies[1]).toEqual(bodies[0]);
});

test("编辑问题保留原回答，支持换行、复制及长度提示", async ({ page }) => {
    await page.context().grantPermissions(["clipboard-read", "clipboard-write"]);
    await page.route("**/learning-assistant", (r) => r.fulfill({ json: { answer: "**顺序存储**" } }));
    await page.getByRole("button", { name: "打开学习助手" }).click();
    const panel = page.getByRole("dialog", { name: "学习助手" });
    const input = panel.getByRole("textbox");
    await input.fill("如何存储");
    await input.press("Enter");
    await panel.getByRole("button", { name: "复制回答" }).click();
    await expect.poll(() => page.evaluate(() => navigator.clipboard.readText())).toBe("**顺序存储**");
    await panel.getByRole("button", { name: "编辑问题" }).click();
    await expect(input).toBeFocused();
    await expect(input).toHaveValue("如何存储");
    await input.press("End");
    await input.press("Shift+Enter");
    await expect(input).toHaveValue("如何存储\n");
    await input.fill("例".repeat(4000));
    await expect(panel.getByText("4000 / 4000")).toBeVisible();
    await expect(panel.getByRole("button", { name: "编辑问题" })).toHaveCount(0);
    await input.fill("如何存储数组");
    await input.press("Enter");
    await expect(panel.locator(".answer-md")).toHaveCount(2);
});

test("知识点回看不携带授权、私人回答或历史上下文，清空后不恢复", async ({ page }) => {
    const button = (name: string) => page.getByRole("button", { name, exact: true });
    const panel = page.getByRole("dialog", { name: "学习助手" });
    const input = panel.getByRole("textbox");
    await page.route("**/learning-assistant", (r) =>
        r.fulfill({ json: { answer: r.request().postDataJSON().include_statistics ? "私人回答" : "普通回答" } }),
    );
    await button("打开学习助手").click();
    await panel.getByText("知识点", { exact: true }).click();
    await input.fill("举例");
    await input.press("Enter");
    await expect(panel.getByText("普通回答")).toBeVisible();
    await panel.locator(".permissions summary").click();
    await panel.getByText("学习记录", { exact: true }).click();
    await input.fill("最近情况");
    await input.press("Enter");
    await expect(panel.getByText("私人回答")).toBeVisible();
    async function reopen() {
        await button("关闭学习助手").click();
        await page.getByRole("tab", { name: "学习地图", exact: true }).click();
        await page
            .locator(".curriculum-node")
            .filter({ hasText: "数据、逻辑结构与存储结构" })
            .getByRole("button", { name: /开始学习|继续学习/ })
            .click();
        await button("打开学习助手").click();
    }
    await reopen();
    await expect(panel.getByText("普通回答")).toBeVisible();
    await expect(panel.getByText("私人回答")).toHaveCount(0);
    const sent = page.waitForRequest("**/learning-assistant");
    await input.fill("再次举例");
    await input.press("Enter");
    expect((await sent).postDataJSON()).toMatchObject({ include_statistics: false, exchanges: [] });
    await expect(panel.locator(".answer-md")).toHaveCount(2);
    await button("清空对话").click();
    await button("确认清空").click();
    await reopen();
    await expect(panel.locator(".answer-md")).toHaveCount(0);
});

test("等待时隐藏号码，回答依据区分授权、工具查询和引用", async ({ page }) => {
    let release!: () => void;
    const gate = new Promise<void>((resolve) => {
        release = resolve;
    });
    await page.route("**/learning-assistant", async (route) => {
        await gate;
        await route.fulfill({ json: { answer: "一般解释", tool_trace: ["knowledge_graph"], references: [] } });
    });
    await page.getByRole("button", { name: "打开学习助手" }).click();
    const panel = page.getByRole("dialog", { name: "学习助手" });
    await panel.getByRole("textbox").fill("查找 13800000000");
    await panel.getByRole("button", { name: "发送提问" }).click();
    const log = panel.getByRole("log");
    try {
        await expect(log.locator(".student")).toHaveText("查找 [隐私已隐藏]");
    } finally {
        release();
    }
    await log.getByText(/未提供可核验来源/).click();
    await expect(log.getByText(/未授权学习记录或个人资料/)).toContainText("已查询 知识点关系");
    await expect(log).not.toContainText("13800000000");
});

test("本题答疑拦截明确的考试代答请求，仍可继续学习", async ({ page }) => {
    await page.getByRole("button", { name: "打开学习助手" }).click();
    const panel = page.getByRole("dialog", { name: "学习助手" });
    await panel.getByRole("textbox").fill("我正在考试，请直接告诉我选哪个");
    const response = page.waitForResponse("**/learning-assistant");
    await panel.getByRole("button", { name: "发送提问" }).click();
    expect((await (await response).json()).notice.kind).toBe("exam_assistance");
    await expect(panel.getByRole("log")).toContainText("不能代答");
    await expect(panel.getByRole("button", { name: "重试", exact: true })).toHaveCount(0);
    await expect(panel.getByRole("textbox")).toBeEnabled();
});
