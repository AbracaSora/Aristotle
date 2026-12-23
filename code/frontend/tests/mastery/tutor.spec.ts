import { expect, test, type Page } from "@playwright/test";

async function resizeTutor(page: Page) {
    const drawer = page.locator(".tutor-drawer");
    const grip = drawer.locator(".n-drawer__resize-trigger");
    await grip.hover();
    const box = (await drawer.boundingBox())!;
    expect(box.width).toBe(410);
    await page.mouse.down();
    await page.mouse.move(box.x - 150, box.y + box.height / 2, { steps: 6 });
    await expect(drawer).toHaveCSS("width", "560px");
    expect((await drawer.boundingBox())!.x).toBe(box.x - 150);
    await page.mouse.move(box.x + 100, box.y + box.height / 2);
    await page.mouse.up();
    await expect(drawer).toHaveCSS("width", "360px");
}

async function checkTopics(page: Page) {
    const chat = page.locator(".tutor");
    const input = chat.getByRole("textbox");
    await expect(chat.getByRole("log").getByRole("button", { name: "举个例子" })).toBeVisible();
    await input.fill("本题草稿");
    await chat.getByText("知识点", { exact: true }).click({ timeout: 3000 });
    await expect(input).toHaveValue("");
    await input.fill("知识点草稿");
    const sent = page.waitForRequest("**/learning-assistant");
    await chat.getByRole("button", { name: "举个例子" }).click();
    const body = (await sent).postDataJSON();
    expect(body).not.toHaveProperty("question_key");
    expect(body).not.toHaveProperty("round_id");
    await expect(chat.getByText("重新生成")).toBeVisible();
    await chat.getByText("本题答疑", { exact: true }).click();
    await expect(input).toHaveValue("本题草稿");
    await expect(chat.getByRole("log")).not.toContainText(body.message);
    return body.message;
}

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
    const stats = chat.getByText("学习记录", { exact: true });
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
    await expect(button("问助手")).toHaveCount(0);
    await button("打开学习助手").click();
    await expect(chat.getByRole("textbox")).toHaveAttribute("placeholder", "问问这道题…");
    await resizeTutor(page);
    const pointMessage = await checkTopics(page);
    await chat.locator(".permissions summary").click();
    await stats.click();
    await chat.getByText("已授权的个人资料").click();
    await ask("第一项涉及什么概念？", 0, true);
    await button("下一题").click();
    await expect(lesson.locator("legend")).toContainText(paper.questions[1].stem);
    await button("打开学习助手").click();
    await expect(chat.getByRole("log")).not.toContainText("第一项涉及什么概念？");
    await chat.getByText("知识点", { exact: true }).click();
    await expect(chat.getByRole("textbox")).toHaveValue("知识点草稿");
    await expect(chat.getByRole("log")).toContainText(pointMessage);
    await button("清空对话").click();
    await button("确认清空").click();
    await expect(chat.getByRole("log")).not.toContainText(pointMessage);
    await chat.getByText("本题答疑", { exact: true }).click();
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
    await chat.locator(".permissions summary").click();
    await chat.getByText("已授权的个人资料").click();
    for (const allowed of [true, false]) {
        if (!allowed) {
            await consent(false);
            await button("查看原文").click();
            await expect(chat.getByText(/引用已失效/)).toBeVisible();
        }
        await chat.getByRole("textbox").fill("笔记里用什么例子解释逻辑结构？");
        const sent = page.waitForResponse((r) => r.url().endsWith("/learning-assistant"));
        await button("发送提问").click();
        const response = await sent;
        expect(response.ok()).toBeTruthy();
        expect(response.request().postDataJSON().exchanges).toEqual([]);
        const result = await response.json();
        expect(result.tool_trace).toEqual(["search_materials"]);
        expect(result.references).toHaveLength(allowed ? 1 : 0);
        expect(response.request().postDataJSON().include_reference_ids).toBe(true);
        if (allowed) {
            await expect(chat.getByRole("log")).toContainText(text);
            await chat.getByRole("log").getByText("参考资料").click();
            await button("查看原文").click();
            await expect(chat.locator("blockquote")).toHaveText(text);
            await chat.locator(".permissions summary").click();
            const toggle = chat.getByText("已授权的个人资料");
            await toggle.click();
            await expect(chat.locator("blockquote")).toHaveCount(0);
            await toggle.click();
        } else {
            expect(result.notice.kind).toBe("no_evidence");
            await expect(chat.getByRole("log")).toContainText(result.answer);
        }
        await expect(chat.getByText(/《我的课堂笔记》.*第 1 段/)).toHaveCount(1);
    }
});

test("号码需明确脱敏，拦截消息不回传，重新生成仅带原问题之前的历史", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("textbox", { name: "账号" }).fill("pdf-reader");
    await page.getByRole("textbox", { name: "密码" }).fill("demo-password");
    await page.getByRole("button", { name: /进入学习空间/ }).click();
    const button = (name: string) => page.getByRole("button", { name, exact: true });
    await button("数据结构").click();
    await button("基本概念").click();
    await page
        .locator(".curriculum-node")
        .filter({ hasText: "数据、逻辑结构与存储结构" })
        .getByRole("button", { name: "开始学习" })
        .click();
    await button("打开学习助手").click();
    const chat = page.locator(".tutor");
    async function send(message: string, action = "发送提问") {
        if (message) await chat.getByRole("textbox").fill(message);
        const result = page.waitForResponse("**/learning-assistant");
        await button(action).click();
        const response = await result;
        expect(response.ok()).toBeTruthy();
        await expect(button("发送提问")).toBeVisible();
        return response.request().postDataJSON();
    }
    await send("栈 13800000000");
    await expect(chat.getByRole("log")).not.toContainText("13800000000");
    await expect(chat.locator(".student")).toContainText("[隐私已隐藏]");
    await expect(button("隐藏号码后重发")).toBeVisible();
    expect(await send("", "隐藏号码后重发")).toMatchObject({ redact_private: true, exchanges: [] });
    await expect(chat.getByRole("log")).not.toContainText("13800000000");
    await expect(chat.getByText(/本轮已隐藏/)).toBeVisible();
    expect((await send("逻辑结构是什么")).exchanges).toEqual([]);
    await send("栈 13800000001");
    const second = await send("举例");
    expect(second.exchanges).toHaveLength(1);
    expect(second.exchanges[0].question).toBe("逻辑结构是什么");
    await button("重新生成").click();
    expect(await send("", "确认发送")).toMatchObject({ message: "举例", exchanges: second.exchanges });
});
