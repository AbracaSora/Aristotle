import { expect, test, type Page } from "@playwright/test";

const showPortrait = process.env.VITE_SHOW_POINT_PORTRAIT === "true";

async function openChapter(page: Page, account: string) {
    const button = (name: string) => page.getByRole("button", { name, exact: true });
    await page.goto("/");
    await page.getByRole("textbox", { name: "账号" }).fill(account);
    await page.getByRole("textbox", { name: "密码" }).fill("demo-password");
    await page.getByRole("button", { name: /进入学习空间/ }).click();
    await button("数据结构").click();
    await button("基本概念").click();
}

async function variantFixture(page: Page) {
    let created = 0;
    let ready = false;
    const id = "test-variant";
    await page.route("**/tasks/*/corrections/*", async (route) => {
        if (route.request().method() === "POST") {
            created++;
            await route.fulfill({ json: { practice_id: id } });
        } else {
            await route.fulfill({ json: { items: created ? [{ practice_id: id, status: "ready" }] : [] } });
        }
    });
    await page.route("**/ai-practices/" + id, (route) =>
        route.fulfill({
            json: {
                practice_id: id,
                status: ready ? "ready" : "generating",
                feedback: [],
                questions: ready
                    ? [
                          {
                              key: "variant",
                              stem: "已知一组数据依次入栈，全部入栈后再逐个弹出。".repeat(6) + "栈的出栈顺序是什么？",
                              options: [
                                  { id: "A", text: "后进先出" },
                                  { id: "B", text: "先进先出" },
                              ],
                          },
                      ]
                    : [],
            },
        }),
    );
    return {
        requests: () => created,
        finish: () => {
            ready = true;
        },
    };
}

async function checkVariant(page: Page) {
    const trigger = page.getByRole("button", { name: "错题变式", exact: true });
    const dialog = page.getByRole("dialog");
    const fixture = await variantFixture(page);
    await trigger.click();
    await expect(dialog.locator(".n-spin")).toBeVisible();
    await expect(dialog.getByText("申请变式")).toHaveCount(0);
    await expect.poll(fixture.requests).toBe(1);
    fixture.finish();
    await expect(dialog.locator("legend")).toContainText("栈的出栈顺序");
    await dialog.getByRole("radio").first().check();
    const submit = dialog.getByRole("button", { name: "提交本题" });
    const end = dialog.getByRole("button", { name: "结束本轮变式" });
    await expect(submit).toBeEnabled();
    await expect(submit).toBeInViewport({ ratio: 1 });
    const left = await end.boundingBox();
    const right = await submit.boundingBox();
    expect(left!.y).toBeCloseTo(right!.y, 0);
    expect(left!.x + left!.width).toBeLessThan(right!.x);
    await page.keyboard.press("Escape");
    await expect(dialog).toBeHidden();
    await trigger.click();
    await expect(dialog.locator("legend")).toContainText("栈的出栈顺序");
    expect(fixture.requests()).toBe(1);
    await page.keyboard.press("Escape");
    await expect(dialog).toBeHidden();
}

test("知识点首练保存两道草稿、续做、整卷提交并回看", async ({ page }) => {
    const button = (name: string) => page.getByRole("button", { name, exact: true });
    const point = page.locator(".curriculum-node").filter({ hasText: "数据、逻辑结构与存储结构" }).first();
    const enter = async () => {
        await point.getByRole("button", { name: /^(开始学习|继续学习|订正练习|复习)$/ }).click();
        const intro = page.getByRole("region", { name: "知识点简介" });
        const sheet = page.getByRole("navigation", { name: "本轮题号" });
        await expect(intro).toBeVisible();
        if (showPortrait) await expect(intro.getByLabel("知识点画像")).toContainText("完成练习后");
        else await expect(intro.getByLabel("知识点画像")).toHaveCount(0);
        await button("个人 AI 加练").click();
        await expect(button("申请加练")).toBeEnabled();
        await expect(page.getByRole("spinbutton")).toHaveValue("3");
        await expect(sheet).toHaveCount(0);
        await button("返回知识点简介").click();
        await intro.getByRole("button", { name: /^(开始|继续)练习$/ }).click();
        await expect(button("申请加练")).toHaveCount(0);
        await expect(sheet.getByRole("button")).toHaveCount(12);
    };
    await openChapter(page, "student2");
    await enter();
    const previous = button("上一题");
    const next = button("下一题");
    await expect(previous).toBeDisabled();
    await expect(page.locator(".lesson-top")).toHaveCount(0);
    await expect(button("返回学习地图")).toHaveCount(0);
    const bounds = await page.locator(".mastery legend").boundingBox();
    const left = await previous.boundingBox();
    const right = await next.boundingBox();
    expect(left!.x + left!.width).toBeLessThan(bounds!.x);
    expect(right!.x).toBeGreaterThan(bounds!.x + bounds!.width);
    const radios = page.locator(".mastery").getByRole("radio");
    const submissions: string[] = [];
    page.on("request", (req) => {
        if (req.method() === "POST" && /\/tasks\/[^/]+\/submit$/.test(req.url())) submissions.push(req.url());
    });
    await radios.first().check();
    await expect(button("知识点简介")).toHaveCount(0);
    await expect(radios.first()).toBeChecked();
    await button("下一题").click();
    await expect(page.locator(".mastery legend")).toContainText("第 2 题");
    await radios.nth(1).check();
    await expect(button("整卷提交")).toBeDisabled();
    await button("保存并暂停").click();
    await enter();
    await expect(page.getByText("本轮已答 2 / 12 题")).toBeVisible();
    await expect(page.locator(".mastery legend")).toContainText("第 2 题");
    await expect(radios.nth(1)).toBeChecked();
    await previous.click();
    await expect(page.locator(".mastery legend")).toContainText("第 1 题");
    await expect(radios.first()).toBeChecked();
    await button("下一题").click();
    await expect(page.locator(".mastery legend")).toContainText("第 2 题");
    await expect(radios.nth(1)).toBeChecked();
    await button("保存并暂停").click();
    await page.evaluate(() => {
        for (const key of Object.keys(localStorage)) {
            if (key.startsWith("aristotle:practice-position:")) localStorage.removeItem(key);
        }
    });
    await enter();
    for (let i = 3; i <= 12; i++) {
        if (i > 3) await button("下一题").click();
        await expect(page.locator(".mastery legend")).toContainText(`第 ${i} 题`);
        if (i === 12) await page.locator('.mastery input[type="radio"][value="B"]').check();
        else await radios.nth(i % 3).check();
    }
    await expect(next).toBeDisabled();
    await previous.click();
    await expect(page.locator(".mastery legend")).toContainText("第 11 题");
    await next.click();
    expect(submissions).toHaveLength(0);
    await button("整卷提交").click();
    const summary = page.getByRole("heading", { name: "本轮练习已完成" });
    const paper = page.getByRole("region", { name: "最终小测" });
    await expect(summary).toBeVisible();
    const qualifications = page.getByLabel("学习资格");
    await expect(qualifications).toContainText("待解锁");
    await expect(qualifications).toContainText("未掌握");
    await expect(button("回看试卷")).toBeEnabled();
    await expect(page.locator(".round-score strong")).toHaveText(/^\d+%$/);
    const correctCount = Number((await page.locator(".round-counts").innerText()).match(/\d+/)?.[0]);
    await expect(page.locator(".round-score strong")).toHaveText(Math.round((correctCount * 100) / 12) + "%");
    await expect(paper).toBeVisible();
    await expect(page.locator(".mastery")).toHaveCount(0);
    await expect(page.locator(".round-summary")).toContainText(/本卷有 [1-9]\d* 题可做变式/);
    await button("回看试卷").click();
    await expect(paper).toBeHidden();
    await expect(page.locator(".mastery .feedback")).toContainText("答错了");
    await expect(page.getByText(/橙色题号可做变式/)).toHaveCount(0);
    await expect(page.getByText(/本卷答对.*独立答对 \d+/)).toBeVisible();
    await expect(page.getByText("本轮已答 12 / 12 题")).toBeVisible();
    await expect(page.locator(".sheet-actions").getByRole("button", { name: "错题变式" })).toBeVisible();
    await checkVariant(page);
    await expect(button("申请加练")).toHaveCount(0);
    await page.getByRole("button", { name: /^第 1 题，/ }).click();
    await expect(page.locator(".mastery legend")).toContainText("第 1 题");
    await expect(radios.first()).toBeChecked();
    await expect(radios.first()).toBeDisabled();
    await button("返回本轮结果").click();
    await expect(summary).toBeVisible();
    await expect(paper).toBeVisible();
    await expect(button("开始变式")).toHaveCount(0);
    await expect(button("回看试卷")).toBeEnabled();
    expect(submissions).toHaveLength(1);
});

test("首练全对后先展示小测入口，回看和返回不改变资格", async ({ page }) => {
    await openChapter(page, "review-learner");
    const button = (name: string) => page.getByRole("button", { name, exact: true });
    await page
        .locator(".curriculum-node")
        .filter({ hasText: "数据、逻辑结构与存储结构" })
        .getByRole("button", { name: "开始学习" })
        .click();
    await button("开始练习").click();
    for (let i = 1; i <= 12; i++) {
        await expect(page.locator(".mastery legend")).toContainText(`第 ${i} 题`);
        await page.locator('.mastery input[type="radio"][value="A"]').check();
        if (i < 12) await button("下一题").click();
    }
    await page.route("**/knowledge-points/*/progress-detail", (r) => r.fulfill({ status: 503, json: {} }), {
        times: 1,
    });
    await button("整卷提交").click();
    await button("重新查询").click();
    await expect(page.locator(".round-summary")).toContainText("答对 12 题");
    await expect(button("开始变式")).toHaveCount(0);
    await expect(page.getByLabel("学习资格")).toContainText("已满足");
    await expect(page.getByLabel("学习资格")).toContainText("可参加");
    await expect(button("生成并开始")).toBeEnabled();
    await button("回看试卷").click();
    await expect(page.locator(".feedback")).toContainText("答对了");
    await expect(button("错题变式")).toHaveCount(0);
    await button("返回本轮结果").click();
    await expect(button("生成并开始")).toBeEnabled();
    await button("重新练习").click();
    await expect(page.locator(".mastery legend")).toContainText("第 1 题");
    await expect(button("整卷提交")).toBeDisabled();
});

test(
    showPortrait ? "画像读取失败可重试，四维数据按服务端标记展示" : "简介和加练返回后均不显示或请求画像",
    async ({ page }) => {
        await openChapter(page, "student1");
        const path = "**/knowledge-points/*/portrait";
        let requests = 0;
        await page.route(
            path,
            (r) => {
                requests++;
                return r.fulfill({ status: 503, json: {} });
            },
            { times: 1 },
        );
        await page
            .locator(".curriculum-node")
            .filter({ hasText: "数据、逻辑结构与存储结构" })
            .getByRole("button", { name: "开始学习" })
            .click();
        const profile = page.getByLabel("知识点画像");
        if (!showPortrait) {
            await expect(page.getByRole("button", { name: "开始练习" })).toBeVisible();
            await expect(profile).toHaveCount(0);
            await page.getByRole("button", { name: "个人 AI 加练" }).click();
            await page.getByRole("button", { name: "返回知识点简介" }).click();
            await expect(page.getByRole("button", { name: "开始练习" })).toBeEnabled();
            await expect(profile).toHaveCount(0);
            expect(requests).toBe(0);
            return;
        }
        await expect(profile).toContainText("暂时无法加载");
        const dimensions = ["remember", "understand", "apply", "analyze"].map((level, i) => ({
            level,
            total: 10,
            correct: 9 - i,
            accuracy: [0.94, 0.8, 0.62, 0.48][i],
            weak: i >= 2,
        }));
        await page.route(path, (r) => r.fulfill({ json: { knowledge_id: "DS-basics", threshold: 0.8, dimensions } }));
        await profile.getByRole("button", { name: "重试" }).click();
        await expect(profile).toContainText("达标线 80%");
        await expect(profile.getByText("需加强")).toHaveCount(2);
        await expect(profile).toContainText("94%");
        await expect(page.getByRole("alert")).toHaveCount(0);
        expect((await profile.locator("svg[aria-hidden=true]").last().boundingBox())!.width).toBeGreaterThan(180);
        expect((await profile.getByRole("heading").boundingBox())!.height).toBeLessThan(36);
        await page.getByRole("button", { name: "个人 AI 加练" }).click();
        const partial = [
            ...dimensions.slice(0, 3),
            { level: "analyze", total: 0, correct: 0, accuracy: null, weak: false },
        ];
        await page.route(path, (r) =>
            r.fulfill({ json: { knowledge_id: "DS-basics", threshold: 0.8, dimensions: partial } }),
        );
        await page.getByRole("button", { name: "返回知识点简介" }).click();
        await expect(profile).toContainText("未作答");
        await expect(profile.getByText("需加强")).toHaveCount(1);
        await expect(profile.locator("circle")).toHaveCount(3);
    },
);
