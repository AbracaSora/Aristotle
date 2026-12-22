import { availableFlag, enterLinear, expectStudentRail } from "./fixtures/course";
import { expect, test } from "@playwright/test";

test("地图细分滑块可按名称操作并同步数量", async ({ page }) => {
    await page.goto("/knowledge-map-prototype.html");
    const generate = page.getByRole("button", { name: "生成地图" });
    await expect.soft(generate).toHaveCSS("font-weight", "600");
    await expect.soft(generate).toHaveCSS("font-size", "12px");
    const slider = page.getByRole("slider", { name: "底图细分数量" });
    await expect(slider).toBeVisible();
    await slider.press("Home");
    await expect(page.getByRole("spinbutton", { name: "底图细分数量" })).toHaveValue("300");
});

test("学生在地图直接练习、请求 AI 提示和加练并返回原章节", async ({ page }) => {
    await page.goto("/", { waitUntil: "domcontentloaded" });

    await page.getByRole("textbox", { name: "账号" }).fill("student1");
    await page.getByRole("textbox", { name: "密码" }).fill("demo-password");
    await page.getByRole("button", { name: /进入学习空间/ }).click();

    await expect(page.getByRole("region", { name: "408 课程地图" })).toBeVisible();
    const practice = await enterLinear(page);
    await page.getByRole("button", { name: "打开学习助手" }).click();
    const assistant = page.getByRole("dialog", { name: "学习助手" });
    await expect(assistant).toHaveClass(/n-drawer--right-placement/);
    await expect(assistant.getByRole("button", { name: "给我提示" })).toBeVisible();
    await expect(assistant.getByRole("button", { name: "解释本题" })).toHaveCount(0);
    await expect(assistant.getByRole("button", { name: "出道类似题" })).toBeEnabled();
    await expect(assistant.getByRole("group", { name: "快捷提问" }).getByRole("button")).toHaveCount(4);
    const firstStem = await practice.locator("legend span").innerText();
    await page.route("**/api/v1/retrieval/sources?*", (route) =>
        route.fulfill({
            json: { items: [{ id: "public-guide", source_type: "public", external_processing_allowed: true }] },
        }),
    );
    await page.route("**/api/v1/explanations", (route) => {
        const request = route.request().postDataJSON();
        if (request.query.includes("新的选择题")) expect(request.query).toContain(firstStem);
        expect(request.source_keys).toEqual(["public-guide"]);
        const answer = request.query.includes("新的选择题")
            ? "类似题：给定另一组元素，分析其关系。"
            : "先判断元素之间有几个直接前驱。";
        return route.fulfill({ json: { id: "assistant-test", status: "succeeded", result: { answer, sources: [] } } });
    });
    const input = assistant.getByRole("textbox", { name: "自由提问" });
    await input.fill("能提示第一步吗？");
    await assistant.getByRole("button", { name: "给我提示" }).click();
    await expect(assistant.locator(".student").last()).toHaveText("给我提示");
    await expect(input).toHaveValue("能提示第一步吗？");
    await expect(assistant.locator(".reply").last()).toContainText("先判断元素");
    await assistant.getByRole("button", { name: "出道类似题" }).click();
    await expect(assistant.locator(".reply").last()).toContainText("类似题：");
    await expect(input).toHaveValue("能提示第一步吗？");
    const send = assistant.getByRole("button", { name: "发送" });
    await expect(send).toHaveAttribute("type", "submit");
    await send.click();
    await expect(assistant.locator(".reply").last()).toContainText("能提示第一步吗？");
    await expect(assistant.locator(".reply").last()).toContainText("先判断元素");
    await expect(assistant.locator(".reply")).toHaveCount(3);
    await expect(input).toHaveValue("");
    await expect(assistant.getByRole("log")).not.toContainText(firstStem);
    await expect(assistant.locator(".reply").last()).toBeInViewport();
    await expect(input).toBeInViewport();
    await page.keyboard.press("Escape");
    for (let question = 0; question < 3; question += 1) {
        await expect(practice.locator("legend")).toContainText(`第 ${question + 1} 题`);
        const stem = await practice.locator("legend").innerText();
        await practice
            .locator(".option-row")
            .filter({ has: page.getByText(["一对一", "0", "连续存储空间"][question], { exact: true }) })
            .getByRole("radio")
            .check();
        await practice.getByRole("button", { name: "提交本题" }).click();
        await expect(practice.getByText(`本轮已答 ${question + 1} / 3 题`)).toBeVisible();
        await expect(practice.getByRole("status")).toContainText("正确选项");
        expect(await practice.locator("legend").innerText()).toBe(stem);
        await expect(practice.getByRole("radio").first()).toBeDisabled();
        if (question < 2) await practice.getByRole("button", { name: "下一题" }).click();
    }
    await page.getByRole("button", { name: "打开学习助手" }).click();
    await expect(assistant.locator(".reply")).toHaveCount(0);
    await assistant.getByRole("button", { name: "解释本题" }).click();
    await expect(assistant.locator(".reply p").last()).not.toBeEmpty();
    await assistant.getByRole("button", { name: "关闭学习助手" }).click();
    await practice.getByRole("button", { name: "查看本轮结果" }).click();
    await expect(practice.getByText("100%")).toBeVisible();
    await expect(practice.getByText(/新解锁.*栈的概念/)).toBeVisible();
    await page.getByRole("button", { name: "返回学习地图" }).click();
    const canvas = page
        .frameLocator('iframe[title="科目随机地形知识地图"]')
        .getByRole("img", { name: "知识点及其先修关系图" });
    await expect(canvas).toBeVisible();
    await expect(page.locator(".curriculum-node")).toHaveCount(2);
    await expectStudentRail(page);
    const successor = page.locator(".curriculum-node").filter({ has: page.getByText("栈的概念", { exact: true }) });
    await expect(successor.getByRole("button", { name: "开始学习" })).toBeEnabled();
    await canvas.hover();
    await page.mouse.wheel(0, -220);
    await canvas.dblclick();
    // A full-page capture temporarily changes Chromium's viewport while map clicks are in flight.
    await page.locator(".atlas").screenshot({ path: "../../.local/learning-map.png" });
    await expect(page.getByRole("dialog", { name: "知识点详情" })).toHaveCount(0);
    const root = page.locator(".curriculum-node").filter({ has: page.getByText("线性结构基础", { exact: true }) });
    const scopeChanges: string[] = [];
    page.on("request", (request) => {
        if (request.method() === "PATCH" && request.url().endsWith("/learning-scope")) {
            scopeChanges.push(request.postData() || "");
        }
    });
    await root.getByRole("button", { name: "继续学习" }).click();
    await page.getByRole("button", { name: "继续练习", exact: true }).click();
    await expect(page.getByRole("region", { name: "课程掌握进度" })).toBeVisible();
    expect(scopeChanges).toEqual([]);
});

test("仅有旧图谱时提示等待课程发布，不回退到诊断", async ({ page }) => {
    const calls: string[] = [];
    page.on("request", (r) => {
        if (/\/(diagnostics|tasks|knowledge-map|curriculum-progress)$/.test(r.url())) calls.push(r.url());
    });
    for (const path of ["subjects", "progress"]) {
        await page.route("**/api/v1/" + path, (route) => route.fulfill({ json: [] }));
    }
    await page.goto("/", { waitUntil: "domcontentloaded" });
    await page.getByRole("button", { name: /进入学习空间/ }).click();
    await expect(page.getByText(/暂无已发布课程/)).toBeVisible();
    expect(calls).toEqual([]);
});

test("有图谱和已发布课程时只创建预设任务，断网重试和返回续做保留进度", async ({ page }) => {
    const username = "地图_" + Date.now();
    const password = crypto.randomUUID();
    const response = await page.request.post("/api/v1/auth/register", { data: { username, password } });
    expect(response.ok()).toBeTruthy();
    const calls: string[] = [];
    const tasks: unknown[] = [];
    page.on("request", (r) => {
        if (/\/(diagnostics|learning-scope|recommendations|knowledge-map|curriculum-progress)$/.test(r.url()))
            calls.push(r.url());
        if (r.method() === "POST" && r.url().endsWith("/tasks")) tasks.push(r.postDataJSON());
    });
    await page.goto("/", { waitUntil: "domcontentloaded" });
    await page.getByLabel("账号", { exact: true }).fill(username);
    await page.getByLabel("密码", { exact: true }).fill(password);
    await page.getByRole("button", { name: /进入学习空间/ }).click();
    const quiz = await enterLinear(page);
    const submissions: string[] = [];
    await page.route("**/tasks/*/attempts", async (route) => {
        submissions.push(route.request().postDataJSON().submission_id);
        if (submissions.length === 1) return route.abort("internetdisconnected");
        return route.continue();
    });
    await quiz.getByRole("radio").first().check();
    await quiz.getByRole("button", { name: "提交本题" }).click();
    await expect(quiz.getByRole("button", { name: "重试提交" })).toBeVisible();
    await page.reload();
    await enterLinear(page);
    await expect(quiz.getByRole("radio").first()).toBeChecked();
    await quiz.getByRole("button", { name: "重试提交" }).click();
    await expect(quiz.getByText("本轮已答 1 / 3 题")).toBeVisible();
    expect(submissions).toHaveLength(2);
    expect(submissions[1]).toBe(submissions[0]);
    await page.getByRole("button", { name: "返回学习地图" }).click();
    await page
        .locator(".curriculum-node")
        .filter({ hasText: "线性结构基础" })
        .first()
        .getByRole("button", { name: "继续学习" })
        .click();
    await page.getByRole("button", { name: "继续练习", exact: true }).click();
    await expect(quiz.getByText("本轮已答 1 / 3 题")).toBeVisible();
    expect(tasks).toEqual(Array(3).fill({ mode: "practice", knowledge_id: "linear" }));
    expect(calls).toEqual([]);
});

test("地图用雾蓝和松绿色区分做完有错和全部正确", async ({ page }) => {
    await page.route("**/api/v1/progress", async (route) => {
        const response = await route.fetch();
        const rows = await response.json();
        for (const row of rows) {
            row.unlocked = true;
            row.status = row.knowledge_id === "stack" ? "completed" : "available";
            row.completed_count = row.total_count;
            row.latest_correct_count = row.knowledge_id === "stack" ? row.total_count : row.total_count - 1;
        }
        await route.fulfill({ response, json: rows });
    });
    await page.goto("/", { waitUntil: "domcontentloaded" });
    await page.getByRole("button", { name: "进入学习空间", exact: true }).click();
    await page.getByRole("button", { name: "数据结构", exact: true }).click();
    await page.getByRole("button", { name: "线性结构与栈", exact: true }).click();
    const surface = page.frameLocator('iframe[title="科目随机地形知识地图"]').getByRole("img");
    await expect
        .poll(() =>
            surface.evaluate((element) => {
                const canvas = element as HTMLCanvasElement;
                const pixels = canvas.getContext("2d")!.getImageData(0, 0, canvas.width, canvas.height).data;
                const colors = new Set<number>();
                for (let i = 0; i < pixels.length; i += 4) {
                    const rgb = pixels[i] * 65536 + pixels[i + 1] * 256 + pixels[i + 2];
                    if (rgb === 0x8caabd || rgb === 0x40876c) colors.add(rgb);
                }
                return colors.size;
            }),
        )
        .toBe(2);
});

test("手机列表与地图切换，键盘作答后从地图继续未完成练习", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/", { waitUntil: "domcontentloaded" });
    const button = (name: string) => page.getByRole("button", { name, exact: true });
    await page.getByRole("link", { name: "注册学生账号" }).click();
    const password = crypto.randomUUID();
    await page.getByLabel("账号", { exact: true }).fill("mobile_" + Date.now());
    await page.getByLabel("密码", { exact: true }).fill(password);
    await page.getByLabel("确认密码", { exact: true }).fill(password);
    await button("注册并进入学习空间").click();
    await button("数据结构").click();
    const errors: string[] = [];
    page.on("pageerror", (error) => errors.push(error.message));
    const frame = page.locator("iframe");
    await expect(frame).toBeVisible();
    await page.frameLocator("iframe").getByRole("img").waitFor();
    const original = await frame.evaluateHandle((el) => (el as HTMLIFrameElement).contentDocument);
    await button("列表").click();
    await expect(frame).toBeHidden();
    await expect(frame).toHaveCount(1);
    await button("线性结构与栈").click();
    await button("地图").click();
    await expect(frame).toBeVisible();
    expect(await frame.evaluate((el, doc) => (el as HTMLIFrameElement).contentDocument === doc, original)).toBe(true);
    await button("放大地图").click();
    await button("恢复地图视野").click();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
    const canvas = page.frameLocator("iframe").getByRole("img");
    await expect.poll(async () => availableFlag(canvas).catch(() => null)).not.toBeNull();
    await canvas.click({ position: await availableFlag(canvas) });
    const info = page.getByRole("dialog", { name: "知识点详情" });
    await expect(info).toHaveClass(/n-drawer--bottom-placement/);
    await expect(info).toContainText("线性结构基础");
    const title = info.getByRole("heading", { name: "线性结构基础" });
    await expect(title).toHaveAttribute("style", /background-color/);
    await expect(title).not.toHaveAttribute("style", /background-color/);
    await info.getByRole("button", { name: "开始学习" }).click();
    await button("开始练习").click();
    const practice = page.getByRole("region", { name: "课程预设练习" });
    const radio = practice.getByRole("radio").first();
    await radio.focus();
    await radio.press("Space");
    await radio.press("Enter");
    await expect(practice.getByRole("progressbar", { name: "本轮进度" })).toHaveAttribute("aria-valuenow", "33");
    await expect(practice.getByRole("status")).toContainText("正确选项");
    await button("返回学习地图").click();
    await expectStudentRail(page);
    await expect(frame).toBeVisible();
    expect(await frame.evaluate((el, doc) => (el as HTMLIFrameElement).contentDocument === doc, original)).toBe(true);
    await original.dispose();
    expect(errors).toEqual([]);
    const current = page.locator(".curriculum-node.current");
    await expect(current).toContainText("线性结构基础");
    await expect(current).toContainText("已答 1/3");
    await expect(current.locator(".n-progress")).toBeVisible();
    await expect(current.locator(".waymark")).toHaveCount(0);
    await expect(current.locator(".point-toggle")).toHaveCount(0);
    await expect(current.locator(".point-details")).toHaveCount(0);
    await expect(current).not.toContainText("最近答对");
    await expect(current).not.toContainText("还剩");
    await expect(page.locator(".atlas > .trail")).toHaveCount(0);
    await current.getByRole("button", { name: "继续学习" }).click();
    await page.getByRole("button", { name: "继续练习", exact: true }).click();
    await expect(practice.getByText("本轮已答 1 / 3 题")).toBeVisible();
    await expect(practice.locator("legend")).toContainText("第 2 题");
});

test("调整窗口后科目指示条仍对准选中的科目", async ({ page }) => {
    await page.goto("/", { waitUntil: "domcontentloaded" });
    await page.getByRole("button", { name: "进入学习空间", exact: true }).click();
    const subjects = page.getByRole("navigation", { name: "科目" });
    await subjects.getByRole("button", { name: "数据结构" }).waitFor();
    await page.setViewportSize({ width: 390, height: 844 });
    await expect
        .poll(() =>
            subjects.evaluate((nav) => {
                const active = nav.querySelector('[aria-pressed="true"]')!.getBoundingClientRect();
                const bar = nav.querySelector(".n-tabs-bar")!.getBoundingClientRect();
                return Math.abs(active.left + active.width / 2 - bar.left - bar.width / 2);
            }),
        )
        .toBeLessThan(2);
    await subjects.getByRole("button", { name: "操作系统" }).press("Enter");
    await expect(subjects.getByRole("button", { name: "操作系统" })).toHaveAttribute("aria-pressed", "true");
});
