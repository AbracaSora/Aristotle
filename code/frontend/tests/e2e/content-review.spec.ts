import { expect, test } from "@playwright/test";

test("审核一题时保留它的候选标签、理由和核验状态", async ({ page, request }) => {
    const api = "/api/v1";
    const session = await request.post(api + "/auth/login", {
        data: { username: "editor", password: "demo-password" },
    });
    const headers = { Authorization: "Bearer " + (await session.json()).access_token };
    for (const level of ["apply", "analyze"]) {
        const question_id = "review-" + level;
        expect(
            (
                await request.post(api + "/admin/questions", {
                    headers,
                    data: {
                        question_id,
                        version: 1,
                        knowledge_id: "stack_ops",
                        prompt: "入栈两项再弹出一项，余几项？",
                        options: ["一", "二"],
                        answer: "一",
                        explanation: "两项减一项。",
                        source: "自编测试",
                    },
                })
            ).status(),
        ).toBe(201);
        expect(
            (
                await request.post(api + "/admin/questions/" + question_id + ":v1/candidates", {
                    headers,
                    data: {
                        question_id,
                        question_version: 1,
                        primary_level: level,
                        secondary_levels: [],
                        rationale: "按步骤判断。",
                        confidence: 0.9,
                        ambiguity_note: "",
                    },
                })
            ).status(),
        ).toBe(201);
    }
    await page.goto("/");
    await page.getByRole("textbox", { name: "账号" }).fill("editor");
    await page.getByRole("button", { name: /进入学习空间/ }).click();
    const first = page.getByRole("article", { name: "review-apply:v1", exact: true });
    const second = page.getByRole("article", { name: "review-analyze:v1", exact: true });
    await first.getByRole("textbox").fill("已核对解题步骤");
    await first.getByRole("checkbox").check();
    await expect(second.getByRole("button", { name: "采纳候选并发布" })).toBeDisabled();
    await first.getByRole("button", { name: "采纳候选并发布" }).click();
    await expect(first).toHaveCount(0);
    const candidates = await (await request.get(api + "/admin/candidates", { headers })).json();
    expect(
        candidates.items.find((c: { question_key: string }) => c.question_key === "review-apply:v1").review.final_level,
    ).toBe("apply");
});

test("维护者录入候选标签并确认停用指定版本", async ({ page, request }) => {
    const login = await request.post("/api/v1/auth/login", { data: { username: "editor", password: "demo-password" } });
    const headers = { Authorization: "Bearer " + (await login.json()).access_token };
    const question = {
        question_id: "manual-review",
        version: 1,
        knowledge_id: "stack_ops",
        prompt: "一次入栈后有几项？",
        options: ["一", "二"],
        answer: "一",
        explanation: "从空栈开始。",
        source: "自编测试",
    };
    expect((await request.post("/api/v1/admin/questions", { headers, data: question })).status()).toBe(201);
    await page.goto("/");
    await page.getByRole("textbox", { name: "账号" }).fill("editor");
    await page.getByRole("button", { name: /进入学习空间/ }).click();
    await page.getByText(/^题目版本 ·/).click();
    const row = page.locator("details.history-details article.source-chunk").filter({ hasText: "manual-review:v1" });
    await row.getByText("手动录入候选标签").click();
    await row.locator(".n-base-selection-label").click();
    await page.locator(".n-base-select-option").first().click();
    await row.getByPlaceholder("置信度（0 至 1）").fill("0.8");
    await row.getByPlaceholder("标注理由").fill("辨认一次入栈后的数量");
    await row.getByRole("button", { name: "提交候选审核" }).click();
    await expect(row).toContainText("pending_review");
    await row.getByRole("button", { name: "停用版本" }).click();
    await page.locator(".n-popconfirm").getByRole("button").last().click();
    await expect(row).toContainText("retired");
});
