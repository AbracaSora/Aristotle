import { expect, test } from "@playwright/test";

test("本题答疑绑定当前题，换题清空聊天与统计选择，不提交答案或记为平台提示", async ({ page }) => {
    const button = (name: string) => page.getByRole("button", { name, exact: true });
    const writes: string[] = [];
    await page.goto("/");
    await page.getByRole("textbox", { name: "账号" }).fill("student1");
    await page.getByRole("textbox", { name: "密码" }).fill("demo-password");
    await page.getByRole("button", { name: /进入学习空间/ }).click();
    await button("数据结构").click();
    await button("基本概念").click();
    const point = page.locator(".curriculum-node").filter({ hasText: "数据、逻辑结构与存储结构" });
    await point.getByRole("button", { name: "开始学习" }).click();
    const opened = page.waitForResponse((r) => r.request().method() === "POST" && r.url().endsWith("/tasks"));
    await button("开始练习").click();
    const paper = await (await opened).json();
    const lesson = page.locator(".mastery");
    const chat = page.locator(".tutor");
    const stats = chat.getByText("本次参考这个知识点的学习记录");
    page.on("request", (req) => {
        if (req.method() === "POST" && !req.url().endsWith("/learning-assistant")) writes.push(req.url());
    });
    async function ask(message: string, index: number, include: boolean) {
        await chat.getByRole("textbox").fill(message);
        const sent = page.waitForResponse((r) => r.url().endsWith("/learning-assistant"));
        await button("发送提问").click();
        const response = await sent;
        expect(response.ok()).toBeTruthy();
        expect(response.request().postDataJSON()).toMatchObject({
            message,
            knowledge_id: "DS-basics",
            question_key: paper.questions[index].key,
            round_id: "task:" + paper.id,
            include_statistics: include,
            include_materials: include,
            exchanges: [],
        });
        const reply = await response.json();
        expect(reply.sources.includes("statistics")).toBe(include);
        expect(reply.tool_trace).toEqual(include ? ["learning_statistics"] : []);
        await expect(chat.getByRole("log")).toContainText(reply.answer);
        if (include) await expect(chat.getByRole("log")).toContainText("已查询 认知维度统计");
        await button("关闭学习助手").click();
        await expect(chat).toBeHidden();
    }
    await expect(lesson.locator("legend")).toContainText(paper.questions[0].stem);
    await button("问助手").click();
    await stats.click();
    await chat.getByText("允许查阅本点及本章已授权解释的个人资料").click();
    await ask("第一项涉及什么概念？", 0, true);
    await button("下一题").click();
    await expect(lesson.locator("legend")).toContainText(paper.questions[1].stem);
    await button("问助手").click();
    await expect(chat.getByRole("log")).not.toContainText("第一项涉及什么概念？");
    await ask("给我提示", 1, false);
    await expect(lesson).toContainText("本轮已答 0 / 12 题");
    expect(writes).toEqual([]);
});

test("助手显示本人授权资料的实际出处，撤权后不重发旧引文", async ({ page }) => {
    const button = (name: string) => page.getByRole("button", { name, exact: true });
    await page.goto("/");
    await page.getByRole("textbox", { name: "账号" }).fill("map-check");
    await page.getByRole("textbox", { name: "密码" }).fill("demo-password");
    await page.getByRole("button", { name: /进入学习空间/ }).click();
    await button("数据结构").click();
    await button("基本概念").click();
    const point = page.locator(".curriculum-node").filter({ hasText: "数据、逻辑结构与存储结构" });
    await point.getByRole("button", { name: "开始学习" }).click();
    const token = await page.evaluate(() => sessionStorage.getItem("aristotle-api-token"));
    const headers = { Authorization: "Bearer " + token };
    const text = "用蓝色卡片排队来理解逻辑结构。";
    const upload = await page.request.post("/api/v1/material-imports/selected", {
        headers,
        data: { source_type: "text", title: "我的课堂笔记", text, targets: ["point:DS-basics"] },
    });
    expect(upload.ok()).toBeTruthy();
    const job = await upload.json();
    const read = async () => (await page.request.get("/api/v1/jobs/" + job.id, { headers })).json();
    await expect.poll(async () => (await read()).status, { timeout: 15000 }).toBe("succeeded");
    const id = (await read()).result.material_id;
    async function consent(allowed: boolean) {
        const res = await page.request.patch("/api/v1/materials/" + id + "/external-consent", {
            headers,
            data: { purpose: "explanation", allowed },
        });
        expect(res.ok()).toBeTruthy();
    }
    await consent(true);
    await button("打开学习助手").click();
    const chat = page.locator(".tutor");
    await chat.getByText("允许查阅本点及本章已授权解释的个人资料").click();
    for (const allowed of [true, false]) {
        if (!allowed) await consent(false);
        await chat.getByRole("textbox").fill("笔记里用什么例子解释逻辑结构？");
        const sent = page.waitForResponse((r) => r.url().endsWith("/learning-assistant"));
        await button("发送提问").click();
        const response = await sent;
        expect(response.ok()).toBeTruthy();
        expect(response.request().postDataJSON().exchanges).toEqual([]);
        const result = await response.json();
        expect(result.tool_trace).toEqual(["search_materials"]);
        expect(result.references).toHaveLength(allowed ? 1 : 0);
        await expect(chat.getByRole("log")).toContainText(allowed ? text : "未找到对应资料");
        await expect(chat.getByText(/《我的课堂笔记》.*第 1 段/)).toHaveCount(1);
    }
});
