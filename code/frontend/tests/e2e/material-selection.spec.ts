import { test, expect, type Page } from "@playwright/test";

async function openChat(page: Page) {
    await page.goto("/");
    await page.getByRole("textbox", { name: "账号" }).fill("student2");
    await page.getByRole("button", { name: /进入学习空间/ }).click();
    await page.getByRole("tab", { name: "我的资料", exact: true }).click();
    await page.getByRole("tab", { name: "资料问答" }).click();
}

test("可修改问题和推荐来源，发送失败后保留勾选", async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 812 });
    await openChat(page);
    const items = Array.from({ length: 5 }, (_, i) => ({
        id: String(i),
        title: "笔记" + i,
        text: "顺序表的存储位置连续。",
        location: "第 1 段",
        source_type: "personal",
        external_processing_allowed: i !== 1,
    }));
    const sent: unknown[] = [];
    await page.route("**/retrieval/search", (r) => r.fulfill({ json: { items } }));
    await page.route("**/explanations", (r) => {
        sent.push(r.request().postDataJSON());
        return r.fulfill({ status: 503, json: { error: { message: "暂不可用" } } });
    });
    await page.getByLabel("检索范围").selectOption("chapter:ds");
    const input = page.getByLabel("问题或关键词");
    const match = page.getByRole("button", { name: "匹配来源" });
    await input.fill("顺序表");
    await match.click();
    await page.getByRole("button", { name: "修改问题" }).click();
    await expect(input).toHaveValue("顺序表");
    await input.fill("顺序表如何存储？");
    await match.click();
    const checked = page.locator(".hit input:checked");
    await expect(checked).toHaveCount(3);
    await expect(page.getByLabel(/笔记1/)).toBeDisabled();
    await page.getByLabel(/笔记0/).uncheck();
    await page.getByLabel(/笔记4/).check();
    await page.getByLabel(/发送给问答模型/).check();
    expect(sent).toHaveLength(0);
    await expect(page.getByRole("dialog")).toHaveCount(0);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
    await page.getByRole("button", { name: "发送", exact: true }).click();
    await expect(page.locator(".qa [role=alert]")).toBeVisible();
    await expect(input).toHaveValue("");
    await expect(page.locator(".user-bubble")).toHaveText("顺序表如何存储？");
    expect(sent).toEqual([expect.objectContaining({ source_keys: ["2", "3", "4"], query: "顺序表如何存储？" })]);
    await expect(checked).toHaveCount(3);
    await page.getByRole("button", { name: "修改问题" }).click();
    await expect(input).toHaveValue("顺序表如何存储？");
    await expect(page.locator(".user-bubble")).toHaveCount(0);
});

test("长来源随页面滚动，输入框保持可见，改写问题后需重新匹配", async ({ page }) => {
    await openChat(page);
    const item = {
        id: "long",
        title: "线性表",
        text: "顺序表的存储位置连续。".repeat(200),
        source_type: "public",
        external_processing_allowed: true,
    };
    await page.route("**/retrieval/search", (r) => r.fulfill({ json: { items: [item] } }));
    await page.getByLabel("检索范围").selectOption("chapter:ds");
    const input = page.getByLabel("问题或关键词");
    await input.fill("顺序表");
    const match = page.getByRole("button", { name: "匹配来源" });
    await match.click();
    const snippet = page.locator(".snippet");
    await expect(snippet).toBeVisible();
    for (const width of [1440, 375]) {
        await page.setViewportSize({ width, height: 812 });
        expect(await snippet.evaluate((el) => el.scrollHeight - el.clientHeight)).toBeLessThanOrEqual(1);
        for (const y of [0, 600, 100000]) {
            await page.evaluate((top) => window.scrollTo(0, top), y);
            await expect(page.locator(".composer")).toBeInViewport({ ratio: 1 });
            await expect(page.getByRole("button", { name: "发送", exact: true })).toBeDisabled();
        }
        expect(await page.evaluate(() => window.scrollY)).toBeGreaterThan(600);
    }
    await input.fill("链表");
    await expect(snippet).toHaveCount(0);
    await expect(match).toBeEnabled();
});

test("问答许可始终显示，同一账号重新进入保留选择，取消后不再勾选", async ({ page, context }) => {
    await openChat(page);
    const consent = page.getByLabel(/允许将问题/);
    await expect(consent).toBeInViewport();
    await expect(consent).not.toBeChecked();
    await consent.check();
    const other = await context.newPage();
    await openChat(other);
    await expect(other.getByLabel(/允许将问题/)).toBeChecked();
    await other.getByLabel(/允许将问题/).uncheck();
    await expect(consent).not.toBeChecked();
    await other.close();
    await page.getByRole("tab", { name: "记录", exact: true }).click();
    await page.getByRole("tab", { name: "资料问答" }).click();
    await expect(consent).not.toBeChecked();
});

test("先清空输入并形成气泡，再选片段，发送复用气泡且保留授权", async ({ page }) => {
    await openChat(page);
    const consent = page.getByLabel(/允许将问题/);
    await consent.check();
    const item = {
        id: "1",
        title: "线性表",
        text: "连续存储",
        location: "待人工审核 · 字符 1–107",
        source_type: "public",
        external_processing_allowed: true,
    };
    await page.route("**/retrieval/search", (r) => r.fulfill({ json: { items: [item] } }));
    const job = {
        id: "qa-demo",
        kind: "live_explanation",
        status: "running",
        knowledge_id: "chapter:ds",
        query: "顺序表",
    };
    let finish!: () => void;
    const wait = new Promise<void>((resolve) => {
        finish = resolve;
    });
    await page.route("**/explanations", async (r) => {
        await wait;
        await r.fulfill({ json: job, status: 202 });
    });
    await page.route("**/jobs", (r) =>
        r.fulfill({
            json: {
                items: [
                    { ...job, status: "succeeded", result: { answer: "**连续存储** $O(1)$\n\n```cpp\nint a;\n```" } },
                ],
            },
        }),
    );
    await page.getByLabel("检索范围").selectOption("chapter:ds");
    await page.getByLabel("问题或关键词").fill("顺序表");
    const input = page.getByLabel("问题或关键词");
    const bubble = page.locator(".user-bubble");
    await expect(bubble).toHaveCount(0);
    const origin = await input.evaluate((el) => {
        const rect = el.getBoundingClientRect();
        return { x: rect.left + parseFloat(getComputedStyle(el).paddingLeft), y: rect.top };
    });
    await page.getByRole("button", { name: "匹配来源" }).click();
    const start = await bubble.evaluate((el) => {
        const flight = el.getAnimations().find((animation) => animation.id === "question-flight")!;
        flight.pause();
        flight.currentTime = 0;
        const rect = el.getBoundingClientRect();
        const style = getComputedStyle(el);
        const x = rect.left + parseFloat(style.paddingLeft);
        const y = rect.top + parseFloat(style.paddingTop);
        const beforeSources = !document.querySelector(".hit");
        const empty = document.querySelector<HTMLTextAreaElement>(".composer textarea")?.value === "";
        flight.finish();
        return { x, y, beforeSources, empty };
    });
    expect(start.beforeSources && start.empty).toBe(true);
    expect(start.x).toBeCloseTo(origin.x, 0);
    expect(start.y).toBeCloseTo(origin.y, 0);
    await expect(input).toHaveValue("");
    await expect(page.locator(".toolbar .mat-hint")).toHaveText("0 / 500");
    await expect(bubble).toHaveText("顺序表");
    await expect(page.locator(".hit")).not.toContainText(/公共资料|待人工审核|字符/);
    await expect(page.locator(".hit")).toContainText("连续存储");
    const original = await bubble.elementHandle();
    await page.getByRole("button", { name: "发送", exact: true }).click();
    await expect(bubble).toHaveCount(1);
    expect(await bubble.evaluate((el, first) => el === first && !el.getAnimations().length, original)).toBe(true);
    const dot = page.locator(".qa .thinking");
    await expect(dot).toBeVisible();
    await expect(consent).toBeChecked();
    const animation = () => dot.evaluate((el) => getComputedStyle(el, "::before").animationName);
    expect(await animation()).toContain("breathe");
    await page.emulateMedia({ reducedMotion: "reduce" });
    expect(await animation()).toBe("none");
    await page.emulateMedia({ reducedMotion: "no-preference" });
    finish();
    await expect(page.locator(".answer-md strong")).toHaveText("连续存储");
    await expect(page.locator(".answer-md .katex")).toHaveCount(1);
    await expect(page.locator(".answer-md pre code span").first()).toBeVisible();
    await expect(page.locator(".answer-md")).toHaveCSS("animation-name", /arrive/);
    await expect(bubble).toHaveText("顺序表");
    expect((await bubble.boundingBox())!.y).toBeLessThan(origin.y);
    await page.getByRole("button", { name: "新问题" }).click();
    await expect(consent).toBeChecked();
});
