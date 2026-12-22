import { expect, test } from "@playwright/test";

test("未知版本只提示版本不兼容，重试和返回不会提交或重开", async ({ page }) => {
    const writes: string[] = [];
    await enter(page);
    // Explicit legacy contract fixture. Never submit this response to the live grading API.
    await page.route("**/api/v1/tasks", (route) =>
        route.fulfill({
            json: {
                id: "archived",
                policy_version: "mastery-v2",
                next_question_key: "q",
                attempts: [],
                questions: [
                    {
                        key: "q",
                        stem: "旧题",
                        options: [
                            { id: "A", text: "甲" },
                            { id: "B", text: "乙" },
                        ],
                    },
                ],
            },
        }),
    );
    page.on("request", (request) => {
        const path = new URL(request.url()).pathname;
        if (request.method() !== "GET" && path.includes("/tasks")) writes.push(path);
    });
    await page.getByRole("button", { name: /^(开始|继续)练习$/ }).click();
    const region = page.getByRole("region", { name: "课程预设练习" });
    await expect(region).toContainText("版本不受支持");
    await expect(region.getByRole("radio")).toHaveCount(0);
    await region.getByRole("button", { name: "重新加载题目" }).click();
    await expect(region).toContainText("版本不受支持");
    await region.getByRole("button", { name: "返回学习地图" }).click();
    await expect(page.getByRole("region", { name: "408 课程地图" })).toBeVisible();
    expect(writes).toEqual(["/api/v1/tasks", "/api/v1/tasks"]);
});

async function enter(page: import("@playwright/test").Page) {
    await page.goto("/");
    await page.getByRole("textbox", { name: "账号" }).fill("student2");
    await page.getByRole("textbox", { name: "密码" }).fill("demo-password");
    await page.getByRole("button", { name: /进入学习空间/ }).click();
    await page.getByRole("button", { name: "数据结构", exact: true }).click();
    await page.getByRole("button", { name: "线性结构与栈", exact: true }).click();
    const point = page.locator(".curriculum-node").filter({ hasText: "线性结构基础" }).first();
    await point.getByRole("button", { name: /开始学习|继续学习|订正练习|复习/ }).click();
}

test("旧卷逐题续做、重试原答案、查看结果和重练", async ({ page }) => {
    await enter(page);
    const question = {
        key: "q",
        stem: "旧题",
        options: [
            { id: "A", text: "甲" },
            { id: "B", text: "乙" },
        ],
    };
    const task = {
        id: "old",
        policy_version: "mastery-v3",
        next_question_key: "q",
        attempts: [],
        questions: [question, { ...question, key: "next", stem: "第二道题" }],
    };
    await page.route("**/api/v1/tasks", (route) => route.fulfill({ json: task }));
    await page.route("**/retrieval/sources?*", (r) =>
        r.fulfill({
            json: {
                items: [
                    { id: "public:1", source_type: "public", external_processing_allowed: true },
                    { id: "private", source_type: "personal", external_processing_allowed: true },
                ],
            },
        }),
    );
    await page.route("**/explanations", (r) => r.fulfill({ json: { id: "demo", status: "queued" } }));
    await page.route("**/jobs/demo", (r) =>
        r.fulfill({ json: { id: "demo", status: "succeeded", result: { answer: "**先看题干**" } } }),
    );
    const submissions: unknown[] = [];
    await page.route("**/api/v1/tasks/old/attempts", (route) => {
        const body = route.request().postDataJSON();
        submissions.push(body);
        if (submissions.length === 1) return route.fulfill({ status: 500 });
        return route.fulfill({
            json: {
                ...body,
                attempt_id: "test-attempt",
                correct: true,
                answer: { option_id: "A" },
                explanation: "测试解析",
            },
        });
    });
    await page.route("**/api/v1/tasks/old/retry-preset", (route) => route.fulfill({ json: { ...task, id: "again" } }));
    await page.getByRole("button", { name: /^(开始|继续)练习$/ }).click();
    const region = page.getByRole("region", { name: "课程预设练习" });
    const button = (name: string) => region.getByRole("button", { name, exact: true });
    await expect(region).toContainText("旧题");
    await expect(region.getByRole("button", { name: /获取提示|追问解析|出道类似题/ })).toHaveCount(0);
    const tutor = page.locator(".tutor");
    const open = page.getByRole("button", { name: "打开学习助手" });
    const close = tutor.getByRole("button", { name: "关闭学习助手" });
    await open.click();
    const ask = async (label: string) => {
        await tutor.getByRole("checkbox").check();
        const request = page.waitForRequest("**/explanations");
        await tutor.getByRole("button", { name: label, exact: true }).click();
        await expect(tutor.locator("strong").last()).toHaveText("先看题干");
        return (await request).postDataJSON();
    };
    expect(await ask("获取提示")).toMatchObject({ source_keys: ["public:1"], query: expect.stringContaining("旧题") });
    await close.click();
    await region.getByText("甲", { exact: true }).click();
    await button("提交本题").click();
    await button("重试原提交").click();
    await expect(region).toContainText("测试解析");
    await open.click();
    expect(await ask("追问解析")).toMatchObject({ attempt_id: "test-attempt" });
    await close.click();
    expect(submissions[1]).toEqual(submissions[0]);
    await button("下一题").click();
    await expect(region).toContainText("第二道题");
    await open.click();
    await expect(tutor.getByText("先看题干")).toHaveCount(0);
    expect((await ask("出道类似题")).query).toContain("第二道题");
    await close.click();
    await region.getByText("甲", { exact: true }).click();
    await button("提交本题").click();
    await button("查看本轮结果").click();
    await expect(region).toContainText("本轮练习已完成");
    await open.click();
    await expect(tutor.getByRole("button", { name: "出道类似题" })).toHaveCount(0);
    await close.click();
    await button("重新练习").click();
    await expect(region).toContainText("旧题");
    await expect(region.getByRole("radio").first()).not.toBeChecked();
});
