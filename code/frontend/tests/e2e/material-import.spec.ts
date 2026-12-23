import { checkEmptyAnswer, checkQuestionHistory } from "./question-history";
import { readFile } from "node:fs/promises";
import { expect, test, type Page } from "@playwright/test";

async function openLibrary(page: Page, account = "student2") {
    await page.goto("/");
    await page.getByRole("textbox", { name: "账号" }).fill(account);
    await page.getByRole("button", { name: /进入学习空间/ }).click();
    await page.getByRole("tab", { name: "我的资料", exact: true }).click();
    const panel = page.getByRole("tabpanel", { name: "资料库" });
    const open = panel.getByRole("button", { name: "导入资料" });
    await expect(open).toBeVisible();
    const dialog = page.getByRole("dialog", { name: "导入资料" });
    await expect(dialog).toBeHidden();
    await open.click();
    await expect(dialog).toBeVisible();
    return dialog.locator("form");
}
async function selectChapter(page: Page) {
    await page.locator(".materials .n-base-selection-tags").first().click();
    await page.locator(".n-tree-node").filter({ hasText: "线性结构与栈" }).locator(".n-checkbox").first().click();
    await page.keyboard.press("Escape");
}
test("导入弹窗通过遮罩关闭，保留草稿并遵循减少动态效果设置", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "no-preference" });
    const form = await openLibrary(page);
    const title = form.getByLabel("标题");
    await expect(title).toBeFocused();
    await expect(page.locator(".import-sheet")).toHaveCSS("transition-property", "transform");
    await title.fill("未提交的笔记");
    await page.mouse.click(8, 8);
    await expect(form).toBeHidden();
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.getByRole("button", { name: "导入资料" }).click();
    await expect(page.locator(".import-sheet")).toHaveCSS("transition-duration", "0s");
    await expect(title).toHaveValue("未提交的笔记");
});
test("学生明确提交资料，保留所选章节且默认不向外部模型授权", async ({ page }) => {
    const form = await openLibrary(page);
    const send = form.getByRole("button", { name: "导入", exact: true });
    await expect(send).toHaveAttribute("type", "submit");
    await expect(send).toBeEnabled();
    await form.getByLabel("标题").fill("栈操作笔记");
    await form.getByLabel("正文").fill("先入栈的元素后出栈。");
    await selectChapter(page);
    const finished = page.waitForResponse(
        async (r) => /\/jobs\/[^/]+$/.test(r.url()) && (await r.json()).status === "succeeded",
    );
    const posted = page.waitForResponse(
        (r) => r.request().method() === "POST" && r.url().endsWith("/material-imports/selected"),
    );
    await send.click();
    const response = await posted;
    expect(response.ok()).toBeTruthy();
    expect(response.request().postDataJSON()).toMatchObject({
        targets: ["chapter:ds"],
        embedding_allowed: false,
        explanation_allowed: false,
        practice_allowed: false,
    });
    await finished;
    await expect(form).toBeHidden();
    const success = page.getByText("资料导入成功。", { exact: true });
    await expect(success).toBeVisible();
    await expect(page.getByRole("button", { name: "查看记录" })).toHaveCount(0);
    const note = page.locator(".materials article").filter({ hasText: "栈操作笔记" });
    await expect(note).toContainText("线性结构与栈", { timeout: 12000 });
    await expect(success).toBeHidden({ timeout: 6000 });
    const reader = page.getByRole("dialog");
    await expect(note).not.toContainText("先入栈的元素后出栈。");
    await note.getByRole("button", { name: "阅读 栈操作笔记" }).click();
    await expect(reader).toContainText("先入栈的元素后出栈。");
    await expect(reader).not.toContainText("第 1 段");
    await reader.getByRole("button", { name: /片段/ }).click();
    await expect(reader).toContainText("第 1 段");
    await expect(reader.getByText("先入栈的元素后出栈。")).toHaveCount(1);
    await page.keyboard.press("Escape");
    await expect(reader).toHaveCount(0);
    await page.getByLabel("搜索资料").fill("不存在的资料");
    await expect(note).toBeHidden();
    await page.getByRole("button", { name: "清除筛选" }).click();
    await page.getByLabel("按章节筛选").selectOption("subject:data-structures");
    await expect(note).toBeVisible();
    await page.getByLabel("按章节筛选").selectOption("ds");
    await expect(note).toBeVisible();
    await note.getByRole("button", { name: /更多操作/ }).click();
    await page.getByText("使用授权", { exact: true }).filter({ visible: true }).first().click();
    await expect(page.getByRole("dialog").getByRole("checkbox")).toHaveCount(3);
    await expect(page.getByRole("dialog").getByRole("checkbox", { checked: true })).toHaveCount(0);
});

test("手机端切换和拖放 PDF 后仅提交选中内容，可打开记录详情", async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 812 });
    const form = await openLibrary(page);
    await expect(form).toHaveCSS("font-size", "16px");
    await form.getByLabel("标题").fill("前驱与后继讲义");
    await form.getByLabel("正文").fill("暂不提交的文本");
    const grants = form.getByRole("checkbox");
    const toggle = form.getByRole("button", { name: /使用授权/ });
    await expect(toggle).toHaveAttribute("aria-expanded", "false");
    await toggle.click();
    await expect(grants).toHaveCount(3);
    await expect(form.locator("#import-grants label")).toHaveText(["语义检索", "资料问答", "个人加练"]);
    await expect(grants.first()).toHaveAccessibleDescription(/向量服务/);
    await grants.first().check();
    await toggle.click();
    await expect(toggle).toContainText("已开 1 项");
    await expect(form.locator("#import-grants")).toBeHidden();
    await toggle.click();
    await expect(grants.first()).toBeChecked();
    await form.getByRole("button", { name: "上传 PDF" }).click();
    await expect(form.getByRole("checkbox", { checked: true })).toHaveCount(0);
    const zone = form.locator(".dropzone");
    await form
        .locator('input[type="file"]')
        .setInputFiles({ name: "text.txt", mimeType: "text/plain", buffer: Buffer.from("test") });
    await expect(form.getByRole("alert")).toContainText("请选择 PDF");
    const bytes = await readFile("tests/e2e/fixtures/linear-notes.pdf");
    const transfer = await page.evaluateHandle((data) => {
        const dt = new DataTransfer();
        dt.items.add(new File([new Uint8Array(data)], "notes.pdf", { type: "application/pdf" }));
        return dt;
    }, Array.from(bytes));
    await zone.dispatchEvent("drop", { dataTransfer: transfer });
    await transfer.dispose();
    await expect(zone).toContainText("notes.pdf");
    await page.keyboard.press("Escape");
    await expect(page.getByRole("button", { name: "导入资料" })).toBeFocused();
    await page.getByRole("tab", { name: "资料库" }).press("ArrowRight");
    await expect(page.getByRole("tab", { name: "资料问答" })).toHaveAttribute("aria-selected", "true");
    await expect(form).toBeHidden();
    await page.getByRole("tab", { name: "资料库" }).click();
    await page.getByRole("button", { name: "导入资料" }).click();
    await expect(zone).toContainText("notes.pdf");
    await selectChapter(page);
    const sent = page.waitForResponse((r) => r.url().endsWith("/material-imports/pdf/selected"));
    await form.getByRole("button", { name: "导入", exact: true }).click();
    const result = await sent;
    expect(result.status()).toBe(202);
    expect(result.request().headers()["content-type"]).toContain("multipart/form-data");
    await page.getByRole("button", { name: "导入资料", exact: true }).click();
    await form.getByRole("button", { name: "粘贴文本" }).click();
    await expect(form.getByLabel("正文")).toHaveValue("暂不提交的文本");
    await page.getByRole("button", { name: "关闭导入" }).click();
    await page.getByRole("tab", { name: "记录", exact: true }).click();
    const item = page.getByRole("button", { name: /前驱与后继讲义/ }).first();
    await expect(item).toContainText("完成", { timeout: 12000 });
    await expect(item).toContainText("文字片段");
    const drawer = page.getByRole("dialog", { name: "任务详情" });
    await expect(drawer).toBeHidden();
    await item.click();
    await expect(drawer).toContainText("出处 1 · 前驱与后继讲义");
    await drawer.getByRole("button", { name: "关闭详情" }).click();
    await expect(drawer).toBeHidden();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(375);
    await page.getByRole("tab", { name: "资料库" }).click();
    const saved = page.locator(".materials article").filter({ hasText: "前驱与后继讲义" });
    await saved.getByRole("button", { name: /阅读/ }).click();
    const reader = page.getByRole("dialog");
    await expect(reader).toHaveCSS("width", "375px");
    await expect(reader).toContainText("one immediate predecessor");
    await expect(reader).not.toContainText("暂不提交的文本");
});

test("检索遵守逐份授权与页面许可，问答记录展示来源", async ({ page }) => {
    const form = await openLibrary(page);
    await form.getByLabel("标题").fill("线性表笔记");
    await form.getByLabel("正文").fill("顺序表的存储位置连续。");
    await selectChapter(page);
    await form.getByRole("button", { name: "导入", exact: true }).click();
    const note = page.locator(".materials article").filter({ hasText: "线性表笔记" });
    await expect(note).toBeVisible({ timeout: 12000 });
    const search = page.getByRole("tab", { name: "资料问答" });
    await search.click();
    await page.getByLabel("检索范围").selectOption("chapter:ds");
    const query = page.getByLabel("问题或关键词");
    await query.fill("存储位置连续");
    const send = page.getByRole("button", { name: "发送", exact: true });
    const consent = page.getByRole("checkbox", { name: /允许将问题/ });
    const match = page.getByRole("button", { name: "匹配来源" });
    let answers = 0;
    page.on("request", (r) => {
        if (r.url().endsWith("/explanations")) answers++;
    });
    await page.getByLabel("检索方式").selectOption("semantic");
    await expect(match).toBeDisabled();
    await page.getByLabel(/允许将查询/).check();
    await query.pressSequentially("性");
    await expect(match).toBeEnabled();
    await query.press("Backspace");
    await expect(page.getByLabel(/允许将查询/)).toBeChecked();
    await page.getByLabel("检索方式").selectOption("keyword");
    await match.click();
    await expect(consent).not.toBeChecked();
    await expect(send).toBeDisabled();
    const hit = page.getByRole("checkbox", { name: /线性表笔记/ });
    await expect(hit).toBeDisabled();
    await page.getByRole("tab", { name: "资料库" }).click();
    await note.getByRole("button", { name: /更多操作/ }).click();
    await page.getByText("使用授权", { exact: true }).filter({ visible: true }).first().click();
    const permission = page.getByRole("dialog").getByRole("checkbox", { name: "资料问答" });
    await page.route(
        "**/materials/*/external-consent",
        (route) => route.fulfill({ status: 503, json: { error: { message: "授权保存失败" } } }),
        { times: 1 },
    );
    await permission.click();
    await expect(page.getByText(/授权保存失败/).first()).toBeVisible();
    await expect(permission).not.toBeChecked();
    await permission.click();
    await expect(permission).toBeChecked();
    await page.getByRole("dialog").getByRole("button", { name: "关闭" }).click();
    await search.click();
    await match.click();
    await expect(hit).toBeChecked();
    await consent.check();
    await page.getByLabel("筛选本次检索来源").selectOption("personal");
    expect(answers).toBe(0);
    await expect(send).toBeDisabled();
    await hit.check();
    await expect(consent).toBeChecked();
    await send.click();
    const answer = page.getByRole("region", { name: "本次回答" });
    await expect(answer).toContainText("请核对所引段落", { timeout: 12000 });
    await expect(answer).toContainText("线性表笔记");
    await answer.getByText("查看引用原文").click();
    await expect(answer.locator(".passage p")).toContainText("顺序表的存储位置连续");
    const bubble = page.locator(".user-bubble");
    await expect(bubble).toHaveText("存储位置连续");
    await expect(answer.locator(".answer-md p").first()).toContainText("请核对所引段落");
    await expect(query).toHaveValue("");
    await query.fill("顺序表");
    await match.click();
    await expect(query).toHaveValue("");
    await expect(bubble).toHaveText(["存储位置连续", "顺序表"]);
    expect(answers).toBe(1);
    await expect(consent).toBeChecked();
    await consent.uncheck();
    await expect(send).toBeDisabled();
    await consent.check();
    await expect(send).toBeEnabled();
    await page.route(
        "**/explanations",
        (route) =>
            route.fulfill({
                status: 409,
                json: { error: { message: "原来源已失效" } },
            }),
        { times: 1 },
    );
    await send.click();
    await expect(page.locator(".materials [role=alert]").filter({ hasText: "原来源已失效" }).first()).toBeVisible();
    await expect(send).toBeDisabled();
    await expect(consent).toBeChecked();
    await expect(hit).not.toBeChecked();
    await hit.check();
    expect(answers).toBe(2);
    const sent = page.waitForRequest((r) => r.url().endsWith("/explanations"));
    await send.click();
    const body = (await sent).postDataJSON();
    expect(answers).toBe(3);
    await expect(page.locator(".source-panel")).toBeHidden();
    expect(body.allow_external).toBe(true);
    expect(body.source_keys.length).toBeGreaterThan(0);
    expect(body.source_keys.length).toBeLessThanOrEqual(3);
    await expect(bubble).toHaveText(["存储位置连续", "顺序表"]);
    await expect(answer.last()).toContainText("请核对所引段落", { timeout: 12000 });
    await page.getByRole("button", { name: "新问题" }).click();
    await expect(query).toHaveValue("");
    await expect(answer).toBeHidden();
    await page.getByRole("tab", { name: "记录", exact: true }).click();
    await checkQuestionHistory(page);
    expect(answers).toBe(3);
});

test("树形搜索选择单点，修改关联并删除本人资料", async ({ page }) => {
    const form = await openLibrary(page, "review-learner");
    const empty = page.locator("#materials-panel-0 .n-empty");
    await expect(empty).toHaveText("暂无资料");
    await form.getByLabel("标题").fill("单点关联测试");
    await form.getByLabel("正文").fill("栈顶元素最先出栈。");
    await form.locator(".n-base-selection-tags").click();
    await page.keyboard.type("栈的概念");
    await page.locator(".n-tree-node").filter({ hasText: "栈的概念" }).locator(".n-checkbox").first().click();
    await page.keyboard.press("Escape");
    await form.getByRole("button", { name: "导入", exact: true }).click();
    const entry = page.locator(".materials article").filter({ hasText: "单点关联测试" });
    await expect(entry).toContainText("栈的概念", { timeout: 12000 });
    await expect(empty).toHaveCount(0);
    const more = entry.getByRole("button", { name: /更多操作/ });
    await more.click();
    await page.getByText("修改关联", { exact: true }).click();
    await page.getByRole("dialog").getByLabel("搜索章节或知识点").fill("线性结构");
    await page.locator(".n-tree-node").filter({ hasText: "线性结构与栈" }).locator(".n-checkbox").first().click();
    await page.getByRole("dialog").getByRole("button", { name: "保存关联并撤销许可" }).click();
    await expect(entry.locator(".tags")).toHaveAttribute("title", /线性结构与栈/);
    const dialog = page.getByRole("dialog", { name: "删除资料" });
    const confirm = dialog.getByRole("button", { name: "确认删除" });
    let deletes = 0;
    let release!: () => void;
    const pending = new Promise<void>((resolve) => {
        release = resolve;
    });
    await page.route("**/materials/*", async (route) => {
        if (route.request().method() !== "DELETE") return route.continue();
        deletes++;
        if (deletes !== 1) return route.continue();
        await pending;
        await route.fulfill({ status: 409, json: { error: { message: "资料暂时无法删除" } } });
    });
    async function openDelete() {
        await more.click();
        await page.getByText("删除资料", { exact: true }).click();
        await expect(dialog).toContainText("单点关联测试");
    }
    await openDelete();
    await dialog.getByRole("button", { name: "取消" }).click();
    await expect(dialog).toBeHidden();
    expect(deletes).toBe(0);
    await openDelete();
    await confirm.click();
    await expect(dialog.getByRole("button", { name: "正在删除…" })).toBeDisabled();
    await page.keyboard.press("Escape");
    await expect(dialog).toBeVisible();
    const conflictRefresh = page.waitForResponse((r) => r.url().endsWith("/materials") && r.ok(), { timeout: 4000 });
    release();
    await conflictRefresh;
    expect(deletes).toBe(1);
    await expect(page.getByText("删除失败，资料暂时无法删除")).toBeVisible();
    await expect(entry).toBeVisible();
    const refreshed = page.waitForResponse((r) => r.url().endsWith("/materials") && r.ok());
    await confirm.click();
    await expect(page.getByText("资料已删除。", { exact: true })).toBeVisible();
    await refreshed;
    await expect(dialog).toBeHidden();
    await expect(entry).toHaveCount(0);
    await expect(empty).toBeVisible();
    await expect(page.getByRole("button", { name: "导入资料" })).toBeEnabled();
    expect(deletes).toBe(2);
});

test("导入失败保留草稿，进度查询中断可恢复且不重复提交", async ({ page }) => {
    const form = await openLibrary(page);
    const submit = form.getByRole("button", { name: "导入", exact: true });
    await submit.click();
    await expect(form.getByRole("alert")).toContainText("请填写资料标题");
    await form.getByLabel("标题").fill("失败后重试");
    await form.getByLabel("正文").fill("未保存的笔记");
    await selectChapter(page);
    let posts = 0;
    const job = { id: "test-import", kind: "import", status: "queued", result: {} };
    await page.route("**/material-imports/selected", (route) => {
        posts++;
        return route.fulfill({ status: 202, json: job });
    });
    await page.route("**/jobs/test-import", (route) =>
        route.fulfill({
            json: { ...job, status: "failed", result: { error: { message: "资料解析失败" } } },
        }),
    );
    // 首次读取和两次自动续查都断网后，手动恢复同一任务。
    await page.route("**/jobs/test-import", (route) => route.abort(), { times: 3 });
    await submit.click();
    await expect(form.getByRole("button", { name: "正在导入…" })).toBeDisabled();
    await page.keyboard.press("Escape");
    await page.mouse.click(8, 8);
    await expect(form.getByRole("alert")).toContainText("无法连接", { timeout: 8000 });
    await form.getByRole("button", { name: "查询进度" }).click();
    await expect(form.getByRole("alert")).toContainText("资料解析失败");
    await expect(submit).toBeEnabled();
    await expect(form.getByLabel("正文")).toHaveValue("未保存的笔记");
    await expect(form.getByLabel("标题")).toHaveValue("失败后重试");
    await expect(form).toContainText("线性结构与栈");
    expect(posts).toBe(1);
});

test("手机端示例只填充问题，全部资料模式只检索", async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 812 });
    await openLibrary(page);
    await page.keyboard.press("Escape");
    await page.getByRole("tab", { name: "资料问答" }).click();
    let calls = 0;
    page.on("request", (r) => {
        if (r.url().endsWith("/retrieval/search") || r.url().endsWith("/explanations")) calls++;
    });
    await page.getByRole("button", { name: /有哪些要点/ }).click();
    await expect(page.getByLabel("问题或关键词")).toHaveValue(/有哪些要点/);
    const scope = page.getByLabel("检索范围");
    await expect(scope).not.toHaveValue("");
    expect(calls).toBe(0);
    await scope.selectOption("all");
    await page.getByLabel("问题或关键词").fill("栈");
    await page.getByRole("button", { name: "检索资料" }).click();
    await expect(page.getByRole("heading", { name: "检索结果" })).toBeVisible();
    await expect(page.getByRole("button", { name: "发送", exact: true })).toHaveCount(0);
    expect(calls).toBe(1);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(375);
});

test("外部检索来源冲突后保留输入和授权，不自动再次外发", async ({ page }) => {
    await openLibrary(page);
    await page.keyboard.press("Escape");
    await page.getByRole("tab", { name: "资料问答" }).click();
    await page.getByLabel("检索范围").selectOption("chapter:ds");
    await page.getByLabel("检索方式").selectOption("semantic");
    const question = page.getByLabel("问题或关键词");
    await question.fill("线性表有哪些特点");
    const external = page.getByLabel(/允许将查询/);
    const consent = page.getByLabel(/允许将问题/);
    await external.check();
    await consent.check();
    let searches = 0,
        answers = 0;
    await page.route("**/retrieval/search", (route) => {
        searches++;
        return route.fulfill({
            json: {
                items: [
                    {
                        id: "old",
                        title: "旧来源",
                        text: "片段",
                        source_type: "personal",
                        external_processing_allowed: true,
                    },
                ],
            },
        });
    });
    await page.route("**/explanations", (route) => {
        answers++;
        return route.fulfill({ status: 409, json: { error: { message: "来源已撤销" } } });
    });
    await page.getByRole("button", { name: "匹配来源" }).click();
    await page.getByRole("button", { name: "发送", exact: true }).click();
    await expect(page.locator(".materials [role=alert]")).toContainText("来源已撤销");
    await expect(question).toHaveValue("线性表有哪些特点");
    await expect(external).toBeChecked();
    await expect(consent).toBeChecked();
    await expect(page.locator(".source-panel")).toBeHidden();
    expect([searches, answers]).toEqual([1, 1]);
});

test("没有可用片段时发送只检索，不调用问答模型", async ({ page }) => {
    await openLibrary(page);
    await page.keyboard.press("Escape");
    await page.getByRole("tab", { name: "资料问答" }).click();
    await page.getByLabel("检索范围").selectOption("chapter:ds");
    await page.getByLabel("问题或关键词").fill("测试问题");
    let sent = false;
    page.on("request", (r) => {
        if (r.url().endsWith("/explanations")) sent = true;
    });
    await checkEmptyAnswer(page);
    const item = {
        id: "not-allowed",
        title: "未授权资料",
        text: "正文",
        source_type: "personal",
        external_processing_allowed: false,
    };
    await page.route("**/retrieval/search", (route) => route.fulfill({ json: { items: [item] } }));
    const send = page.getByRole("button", { name: "发送", exact: true });
    await page.getByRole("button", { name: "匹配来源" }).click();
    await page.getByRole("checkbox", { name: /允许将问题/ }).check();
    await expect(page.getByRole("checkbox", { name: /未授权资料/ })).toBeDisabled();
    await expect(send).toBeDisabled();
    expect(sent).toBe(false);
});
