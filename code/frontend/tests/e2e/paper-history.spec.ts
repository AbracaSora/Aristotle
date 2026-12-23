import { finishSheet, enterLinear } from "./fixtures/course";
import { expect, test, type Page } from "@playwright/test";

async function openPaper(page: Page) {
    const account = { username: "paper_" + crypto.randomUUID().slice(0, 12), password: crypto.randomUUID() };
    expect((await page.request.post("/api/v1/auth/register", { data: account })).ok()).toBeTruthy();
    await page.goto("/");
    await page.getByRole("textbox", { name: "账号" }).fill(account.username);
    await page.getByRole("textbox", { name: "密码" }).fill(account.password);
    await page.getByRole("button", { name: /进入学习空间/ }).click();
    const practice = await enterLinear(page);
    await finishSheet(practice);
    await expect(practice.locator(".qualifications")).toContainText("可参加");
    return page.getByRole("region", { name: "最终小测" });
}

async function openHistory(page: Page) {
    const paper = await openPaper(page);
    await expect(paper.getByRole("button", { name: "第 5 卷" })).toBeHidden();
    await paper.locator("summary").click();
    return paper;
}

test("翻页保留正在查看的试卷，可以打开第二页的旧卷", async ({ page }) => {
    const sheets = Array.from({ length: 23 }, (_, i) => ({
        test_id: "history-" + (23 - i),
        version: 23 - i,
        status: i === 0 || i === 1 ? "generation_failed" : "abandoned",
    }));
    const offsets: number[] = [];
    await page.route("**/knowledge-points/*/ai-tests?*", async (route) => {
        const offset = Number(new URL(route.request().url()).searchParams.get("offset"));
        offsets.push(offset);
        await route.fulfill({ json: { items: sheets.slice(offset, offset + 20), total: 23, limit: 20, offset } });
    });
    await page.route("**/api/v1/ai-tests/history-*", async (route) => {
        const row = sheets.find((s) =>
            route
                .request()
                .url()
                .endsWith("/" + s.test_id),
        )!;
        await route.fulfill({
            json: { ...row, questions: [], result: null, error: { message: "历史记录 " + row.version } },
        });
    });
    const paper = await openHistory(page);
    await expect(paper.getByText("历史记录 21")).toBeVisible();
    await expect(paper.getByRole("button", { name: /第 2[23] 卷/ })).toHaveCount(0);
    await paper.getByRole("button", { name: "第 5 卷 · 已失效", exact: true }).click();
    await paper.getByRole("button", { name: "加载更早试卷" }).click();
    await expect(paper.getByText("历史记录 5", { exact: true })).toBeVisible();
    await paper.getByRole("button", { name: "第 1 卷 · 已失效", exact: true }).click();
    await expect(paper.getByText("历史记录 1", { exact: true })).toBeVisible();
    await expect(paper.getByRole("button", { name: "加载更早试卷" })).toHaveCount(0);
    expect(offsets).toContain(20);
});

function gate() {
    let release!: () => void;
    const wait = new Promise<void>((resolve) => {
        release = resolve;
    });
    return { wait, release };
}

for (const switchPaper of [false, true]) {
    test(
        switchPaper ? "切到旧卷后迟到的生成结果不抢回焦点" : "历史页仍在加载时新卷就绪会自动显示",
        async ({ page }) => {
            const olderPage = gate();
            const detailPoll = gate();
            const pollStarted = gate();
            const listStarted = gate();
            const sheets = Array.from({ length: 21 }, (_, i) => ({
                test_id: "paper-" + (21 - i),
                version: 21 - i,
                status: i ? "abandoned" : "generating",
            }));
            let reads = 0;
            await page.route("**/knowledge-points/*/ai-tests?*", async (route) => {
                const offset = Number(new URL(route.request().url()).searchParams.get("offset"));
                if (offset && !switchPaper) {
                    listStarted.release();
                    await olderPage.wait;
                }
                await route.fulfill({ json: { items: sheets.slice(offset, offset + 20), offset, total: 21 } });
            });
            await page.route("**/api/v1/ai-tests/paper-*", async (route) => {
                const row = sheets.find((sheet) =>
                    route
                        .request()
                        .url()
                        .endsWith("/" + sheet.test_id),
                )!;
                let status = row.status;
                if (row.version === 21 && ++reads > 1) {
                    pollStarted.release();
                    await detailPoll.wait;
                    status = "ready";
                }
                const questions =
                    status === "ready"
                        ? [
                              {
                                  key: "ready-1",
                                  stem: "测试题",
                                  options: [
                                      { id: "A", text: "甲" },
                                      { id: "B", text: "乙" },
                                  ],
                              },
                          ]
                        : [];
                await route.fulfill({ json: { ...row, status, questions, result: null, error: null } });
            });
            const paper = await openHistory(page);
            await expect(paper.getByRole("status")).toContainText("正在生成");
            try {
                if (switchPaper) {
                    await pollStarted.wait;
                    await paper.getByRole("button", { name: "第 5 卷 · 已失效", exact: true }).click({ timeout: 5500 });
                    const returned = page.waitForResponse((response) => response.url().endsWith("/ai-tests/paper-21"));
                    detailPoll.release();
                    await (await returned).finished();
                    await page.evaluate(
                        () =>
                            new Promise<void>((done) =>
                                requestAnimationFrame(() => requestAnimationFrame(() => done())),
                            ),
                    );
                    await expect(paper.getByRole("button", { name: "第 5 卷 · 已失效", exact: true })).toHaveAttribute(
                        "aria-current",
                        "true",
                    );
                    await expect(paper.getByRole("button", { name: "提交整卷" })).toHaveCount(0);
                    await paper.getByRole("button", { name: "返回第 21 卷" }).click();
                    await paper.getByRole("button", { name: "开始小测" }).click();
                    await expect(paper.getByRole("button", { name: "提交整卷" })).toBeDisabled();
                } else {
                    await paper.getByRole("button", { name: "加载更早试卷" }).click();
                    await listStarted.wait;
                    detailPoll.release();
                    await expect(paper.getByRole("button", { name: "开始小测" })).toBeVisible({ timeout: 8000 });
                    olderPage.release();
                    await expect(paper.getByRole("button", { name: "第 1 卷 · 已失效", exact: true })).toBeVisible();
                    await expect(paper.getByRole("button", { name: "第 21 卷 · 可作答", exact: true })).toHaveAttribute(
                        "aria-current",
                        "true",
                    );
                }
            } finally {
                olderPage.release();
                detailPoll.release();
            }
        },
    );
}

test("隐藏历史超时卷，本次失败仍能重试并作答", async ({ page }) => {
    const items = [3, 2, 1].map((version) => ({
        test_id: "timeout-" + version,
        version,
        status: "generation_failed",
    }));
    await page.route("**/knowledge-points/*/ai-tests?*", (route) =>
        route.fulfill({ json: { items, total: items.length, offset: 0 } }),
    );
    await page.route("**/knowledge-points/*/ai-tests", (route) => {
        const version = items.length + 1;
        items.unshift({
            test_id: "timeout-" + version,
            version,
            status: version === 4 ? "generation_failed" : "ready",
        });
        return route.fulfill({ json: items[0] });
    });
    await page.route("**/api/v1/ai-tests/timeout-*", (route) => {
        const row = items.find((item) =>
            route
                .request()
                .url()
                .endsWith("/" + item.test_id),
        )!;
        const ready = row.status === "ready";
        const questions = ready ? [{ key: "new", stem: "新卷题目", options: [{ id: "a", text: "选项" }] }] : [];
        const error = ready ? null : { message: "无法在时间预算内连接模型服务。" };
        return route.fulfill({ json: { ...row, questions, error, result: null } });
    });
    const paper = await openPaper(page);
    const generate = paper.getByRole("button", { name: "生成并开始" });
    await expect(generate).toBeEnabled();
    await expect(paper.locator("summary")).toHaveCount(0);
    await expect(paper.getByText(/时间预算/)).toHaveCount(0);
    await generate.click();
    await expect(paper.getByText("无法在时间预算内连接模型服务。")).toBeVisible();
    await expect(paper.locator("summary")).toHaveCount(0);
    await paper.getByRole("button", { name: "重新生成小测" }).click();
    await expect(paper.getByRole("group", { name: /新卷题目/ })).toBeVisible();
    await expect(paper.locator("summary")).toHaveCount(0);
    await expect(paper.getByText(/时间预算/)).toHaveCount(0);
});

test("地图展开后按卷号直达作答或解析，不创建预设任务", async ({ page }) => {
    const paper = await openPaper(page);
    const items = [
        { test_id: "draft", version: 5, status: "ready" },
        { test_id: "done", version: 4, status: "submitted" },
        ...[3, 2, 1].map((version) => ({ test_id: "bad-" + version, version, status: "generation_failed" })),
    ];
    const writes: string[] = [];
    page.on("request", (request) => {
        if (request.method() === "POST" && /tasks|ai-tests/.test(request.url())) writes.push(request.url());
    });
    await page.route("**/knowledge-points/*/ai-tests?*", (route) =>
        route.fulfill({ json: { items, total: items.length, offset: 0 } }),
    );
    await page.route("**/api/v1/ai-tests/*", (route) => {
        const row = items.find((item) =>
            route
                .request()
                .url()
                .endsWith("/" + item.test_id),
        )!;
        const questions = [
            {
                key: "q",
                stem: "第二卷题目",
                options: [
                    { id: "A", text: "甲" },
                    { id: "B", text: "乙" },
                ],
            },
        ];
        const result =
            row.status === "submitted"
                ? {
                      score: 0,
                      passed: false,
                      feedback: [
                          {
                              question_key: "q",
                              selected_option_id: "B",
                              answer: { option_id: "A" },
                              correct: false,
                              explanation: "第一题说明",
                          },
                      ],
                      events: [],
                      learning_feedback: { summary: "第一卷解析", suggestions: [] },
                  }
                : null;
        return route.fulfill({ json: { ...row, questions, result, error: null } });
    });
    const back = page.getByRole("button", { name: "返回学习地图", exact: true });
    await page.getByRole("tab", { name: "学习地图", exact: true }).click();
    const point = page.locator(".curriculum-node").filter({ has: page.getByText("线性结构基础", { exact: true }) });
    await point.locator(".point-toggle").click();
    const enter = point.getByRole("button", { name: "开始小测" });
    await expect(point.locator(".n-select")).toContainText("第 2 卷 · 未作答");
    await enter.click();
    await expect(paper.locator("legend")).toContainText("第二卷题目");
    await expect(page.locator(".round-summary")).toHaveCount(0);
    await page.goBack();
    await expect(enter).toBeEnabled();
    await point.locator(".n-select").click();
    await expect(page.getByText(/第 [345] 卷/)).toHaveCount(0);
    await expect(page.getByText("新增小测", { exact: true })).toHaveCount(0);
    await expect(point.getByText(/完成当前卷后才能新增/)).toBeVisible();
    await page.getByText("第 1 卷 · 已提交", { exact: true }).click();
    await point.getByRole("button", { name: "查看结果" }).click();
    await expect(paper.getByText("第一卷解析")).toBeVisible();
    await paper.getByRole("button", { name: /第 1 题 · 错误/ }).click();
    await expect(paper.getByText("你的答案 B 乙")).toBeVisible();
    await expect(paper.getByText("正确答案 A 甲")).toBeVisible();
    await expect(paper.getByRole("heading", { name: "小测结果 · 第 1 卷" })).toBeVisible();
    await expect(paper.getByRole("radio")).toHaveCount(0);
    await back.click();
    await expect(enter).toBeEnabled();
    expect(writes).toEqual([]);
});

test("地图新增小测先加载，生成失败后重试自动进入第一题，失败卷不占号", async ({ page }) => {
    const paper = await openPaper(page);
    await expect(paper.getByRole("button", { name: "生成并开始" })).toBeEnabled();
    const items = [3, 2, 1].map((version) => ({ test_id: "failed-" + version, version, status: "generation_failed" }));
    const requests: string[] = [];
    const pending = gate();
    await page.route("**/knowledge-points/*/ai-tests?*", (route) =>
        route.fulfill({ json: { items, total: items.length, offset: 0 } }),
    );
    await page.route("**/knowledge-points/*/ai-tests", async (route) => {
        requests.push(route.request().postDataJSON().request_id);
        const version = items.length + 1;
        items.unshift({ test_id: "created-" + version, version, status: "generating" });
        await pending.wait;
        await route.fulfill({ json: items[0] });
    });
    let reads = 0;
    await page.route("**/api/v1/ai-tests/created-*", (route) => {
        const row = items[0];
        if (row.version === 4) row.status = "generation_failed";
        else if (++reads > 1) row.status = "ready";
        const questions =
            row.status === "ready"
                ? [
                      {
                          key: "first",
                          stem: "自动进入的第一题",
                          options: [
                              { id: "A", text: "甲" },
                              { id: "B", text: "乙" },
                          ],
                      },
                  ]
                : [];
        return route.fulfill({
            json: {
                ...row,
                questions,
                result: null,
                error: row.status === "generation_failed" ? { message: "模拟生成超时" } : null,
            },
        });
    });
    const back = page.getByRole("button", { name: "返回学习地图", exact: true });
    await page.getByRole("tab", { name: "学习地图", exact: true }).click();
    const point = page.locator(".curriculum-node").filter({ has: page.getByText("线性结构基础", { exact: true }) });
    await point.locator(".point-toggle").click();
    await expect(point.locator(".n-select")).toContainText("新增小测");
    expect(requests).toHaveLength(0);
    await point.getByRole("button", { name: "生成并开始" }).click();
    try {
        await expect(paper.getByRole("status")).toContainText("正在生成小测");
        await expect(back).toHaveCount(0);
        await expect(paper.getByRole("radio")).toHaveCount(0);
        await expect(page.getByText("小测不存在")).toHaveCount(0);
    } finally {
        pending.release();
    }
    await expect(paper.getByText("模拟生成超时")).toBeVisible();
    await paper.getByRole("button", { name: "重新生成小测" }).click();
    await expect(paper.getByRole("status")).toContainText("正在生成小测");
    await expect(paper.locator("legend")).toContainText("自动进入的第一题");
    await expect(paper.getByRole("radio")).toHaveCount(2);
    await back.click();
    await expect(point.locator(".n-select")).toContainText("第 1 卷 · 未作答");
    expect(new Set(requests).size).toBe(2);
    expect(requests).toHaveLength(2);
});

test("从已交卷切换到新增时只接受新卷，旧卷回执不会打开旧卷", async ({ page }) => {
    const paper = await openPaper(page);
    await expect(paper.getByRole("button", { name: "生成并开始" })).toBeEnabled();
    const past = { test_id: "past", version: 4, status: "submitted" };
    const fresh = { test_id: "fresh", version: 5, status: "ready" };
    const reads: string[] = [];
    const creates: string[] = [];
    await page.route("**/knowledge-points/*/ai-tests?*", (route) =>
        route.fulfill({ json: { items: [past], total: 1, offset: 0 } }),
    );
    await page.route("**/knowledge-points/*/ai-tests", (route) => {
        creates.push(route.request().postDataJSON().request_id);
        return route.fulfill({ status: 202, json: creates.length === 1 ? past : fresh });
    });
    await page.route("**/api/v1/ai-tests/*", (route) => {
        const id = route.request().url().split("/").pop()!;
        reads.push(id);
        const questions = [
            {
                key: "fresh-1",
                stem: "本次新增题目",
                options: [
                    { id: "A", text: "甲" },
                    { id: "B", text: "乙" },
                ],
            },
        ];
        return route.fulfill({ json: { ...fresh, questions, result: null, error: null } });
    });
    await page.getByRole("tab", { name: "学习地图", exact: true }).click();
    const point = page.locator(".curriculum-node").filter({ has: page.getByText("线性结构基础", { exact: true }) });
    await point.locator(".point-toggle").click();
    const select = point.locator(".n-select");
    await expect(select).toContainText("新增小测");
    await select.click();
    await page.getByText("第 1 卷 · 已提交", { exact: true }).click();
    await select.click();
    await page.getByText("新增小测", { exact: true }).click();
    await expect(select).toContainText("新增小测");
    await point.getByRole("button", { name: "生成并开始" }).click();
    await expect(paper.getByText(/未取得新试卷/)).toBeVisible();
    expect(reads).toEqual([]);
    await paper.getByRole("button", { name: "刷新试卷" }).click();
    await expect(paper.locator("legend")).toContainText("本次新增题目");
    expect(reads).toEqual(["fresh"]);
    expect(new Set(creates).size).toBe(2);
});

test("小测交卷冲突后只读结果，同步断线可手动刷新且不重交", async ({ page }) => {
    const paper = await openPaper(page);
    await paper.getByRole("button", { name: "生成并开始" }).click();
    for (let i = 1; i <= 6; i++) {
        await paper.getByRole("radio").first().check();
        if (i < 6) await paper.getByRole("button", { name: "下一题" }).click();
    }
    let writes = 0;
    await page.route("**/ai-tests/*/submit", async (route) => {
        writes++;
        expect((await route.fetch()).ok()).toBeTruthy();
        await route.fulfill({
            status: 409,
            json: { error: { message: "已提交试卷不能修改，重试必须使用原 submission_id 与原内容" } },
        });
    });
    await page.route("**/ai-tests/*", (r) => r.fulfill({ status: 503, json: {} }), { times: 3 });
    await paper.getByRole("button", { name: "提交整卷" }).click();
    await page.getByRole("button", { name: "确认交卷" }).click();
    await expect(paper).toContainText("未能同步最新试卷", { timeout: 10000 });
    await expect(paper).not.toContainText("submission_id");
    await expect(paper.getByRole("button", { name: "重试提交" })).toBeDisabled();
    await paper.getByRole("button", { name: "刷新试卷" }).click();
    await expect(paper.getByRole("heading", { name: /小测结果/ })).toBeVisible();
    await expect(paper).toContainText("已为你同步最新结果");
    expect(writes).toBe(1);
});

test("小测申请冲突后从历史恢复在途卷，不重发申请", async ({ page }) => {
    const paper = await openPaper(page);
    let writes = 0;
    await page.route("**/knowledge-points/*/ai-tests", async (route) => {
        writes++;
        expect((await route.fetch()).ok()).toBeTruthy();
        await route.fulfill({ status: 409, json: { error: { message: "已有试卷" } } });
    });
    await paper.getByRole("button", { name: "生成并开始" }).click();
    await expect(paper).toContainText("已有试卷");
    await expect(paper.getByRole("radio").first()).toBeVisible();
    expect(writes).toBe(1);
});

test("小测重开遇到其他窗口已放弃时重读原卷，不再次申请", async ({ page }) => {
    const paper = await openPaper(page);
    await paper.getByRole("button", { name: "生成并开始" }).click();
    await paper.getByRole("radio").last().check();
    const writes: string[] = [];
    page.on("request", (r) => {
        if (r.method() === "POST" && r.url().includes("/ai-tests")) writes.push(r.url());
    });
    await page.route("**/ai-tests/*/abandon", async (route) => {
        expect((await route.fetch()).ok()).toBeTruthy();
        await route.fulfill({ status: 409, json: { error: { message: "其他窗口已放弃本卷" } } });
    });
    await paper.getByRole("button", { name: "放弃本卷并重开" }).click();
    await expect(paper).toContainText("其他窗口已放弃本卷");
    await expect(paper).toContainText("已失效");
    await expect(paper.getByRole("radio")).toHaveCount(0);
    expect(writes).toHaveLength(1);
});

test("从地图返回和刷新后恢复同一卷的题号与选择", async ({ page }) => {
    const paper = await openPaper(page);
    await paper.getByRole("button", { name: "生成并开始" }).click();
    await paper.getByRole("radio").last().check();
    await paper.getByRole("button", { name: "下一题" }).click();
    await page.getByRole("button", { name: "返回本轮结果" }).click();
    await page.getByRole("tab", { name: "学习地图", exact: true }).click();
    const point = page.locator(".curriculum-node").filter({ has: page.getByText("线性结构基础", { exact: true }) });
    await point.locator(".point-toggle").click();
    await expect(point).toContainText("已取得小测资格，通过最终小测即可掌握");
    await expect(point.getByRole("button", { name: "继续小测" })).toBeEnabled();
    await expect(point.locator(".n-select")).toContainText("已答 1/6");
    await point.getByRole("button", { name: "继续学习" }).click();
    await page.getByRole("button", { name: "继续练习", exact: true }).click();
    await expect(page.getByText("本轮练习已完成")).toBeVisible();
    await page.getByRole("tab", { name: "学习地图", exact: true }).click();
    await point.locator(".point-toggle").click();
    const resume = point.getByRole("button", { name: "继续小测" });
    await expect(point.locator(".n-select")).toContainText("已答 1/6");
    await resume.click();
    await expect(paper.locator("legend")).toContainText("第 2 题");
    await paper.getByRole("button", { name: "第 4 题，未答" }).click();
    await page.reload();
    await page.getByRole("button", { name: "数据结构", exact: true }).click();
    await page.getByRole("button", { name: "线性结构与栈", exact: true }).click();
    await point.locator(".point-toggle").click();
    await resume.click();
    await expect(paper.locator("legend")).toContainText("第 4 题");
    await paper.getByRole("button", { name: "第 1 题，已答" }).click();
    await expect(paper.getByRole("radio").last()).toBeChecked();
});
