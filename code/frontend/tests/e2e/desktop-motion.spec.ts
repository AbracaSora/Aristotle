import { expect, test, type Page } from "@playwright/test";
import { finishSheet, enterLinear } from "./fixtures/course";

async function openMap(page: Page) {
    const account = { username: "motion_" + Date.now(), password: crypto.randomUUID() };
    const response = await page.request.post("/api/v1/auth/register", { data: account });
    expect(response.ok()).toBeTruthy();
    await page.goto("/", { waitUntil: "domcontentloaded" });
    await page.getByLabel("账号", { exact: true }).fill(account.username);
    await page.getByLabel("密码", { exact: true }).fill(account.password);
    await page.getByRole("button", { name: "进入学习空间", exact: true }).click();
    await expect(page.getByRole("region", { name: "408 课程地图" })).toBeVisible({ timeout: 15000 });
    const canvas = page.frameLocator("iframe").getByRole("img");
    await expect(canvas).toBeVisible();
    await expect
        .poll(
            () =>
                canvas.evaluate((node) => {
                    const image = node as HTMLCanvasElement;
                    const pixel = image.getContext("2d")!.getImageData(0, 0, 1, 1);
                    return pixel.data[3];
                }),
            { timeout: 15000 },
        )
        .toBe(255);
    return canvas;
}

test("桌面地图和目录等高，随窗口一起伸展并为图例留出空间", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.setViewportSize({ width: 1366, height: 768 });
    await openMap(page);
    const measure = () =>
        page.locator(".atlas-grid").evaluate((grid) => {
            const rect = (selector: string) => grid.querySelector(selector)!.getBoundingClientRect();
            const map = rect(".atlas-frame");
            const list = rect(".route-panel");
            return {
                height: map.height,
                gap: innerHeight - map.bottom,
                aligned: map.top === list.top && map.bottom === list.bottom,
                canvasHeight: rect("iframe").height,
            };
        });
    const laptop = await measure();
    expect(laptop.aligned).toBe(true);
    expect(laptop.gap).toBeLessThanOrEqual(32);
    expect(laptop.gap).toBeGreaterThanOrEqual(0);
    expect(laptop.canvasHeight).toBeGreaterThanOrEqual(laptop.height - 2);
    await page.setViewportSize({ width: 1366, height: 900 });
    await expect.poll(async () => (await measure()).height).toBeGreaterThan(laptop.height + 120);
    await page.getByRole("button", { name: "数据结构", exact: true }).click();
    await page.getByRole("button", { name: "线性结构与栈", exact: true }).click();
    await expect(page.locator(".flag-key")).toBeInViewport({ ratio: 1 });
    await expect(page.locator(".flag-key")).toContainText("先修 → 后续");
    await expect(page.locator(".atlas-frame .atlas-hint")).toHaveCount(0);
    expect((await measure()).aligned).toBe(true);
});

test("桌面地图后台绘制，连续缩放有中间帧，减少动态效果时直接定位", async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await page.emulateMedia({ reducedMotion: "no-preference" });
    const canvas = await openMap(page);
    const zoom = (action: string) =>
        canvas.evaluate(async (el, action) => {
            const doc = el.ownerDocument;
            const view = doc.defaultView!;
            const ctx = (el as HTMLCanvasElement).getContext("2d")!;
            const draw = ctx.drawImage;
            const scales = new Set<number>();
            ctx.drawImage = function (...args: unknown[]) {
                scales.add(ctx.getTransform().a);
                Reflect.apply(draw, ctx, args);
            };
            try {
                view.parent.document.querySelector<HTMLButtonElement>(`[aria-label="${action}"]`)!.click();
                await new Promise((resolve) => view.setTimeout(resolve, 500));
                return { frames: scales.size, fallback: doc.body.dataset.renderer === "fallback" };
            } finally {
                ctx.drawImage = draw;
            }
        }, action);
    const result = await zoom("放大地图");
    expect(result.fallback).toBe(false);
    expect(result.frames).toBeGreaterThan(2);
    await page.emulateMedia({ reducedMotion: "reduce" });
    expect((await zoom("恢复地图视野")).frames).toBe(1);
    expect(errors).toEqual([]);
});

test("桌面换题按新题号更新，保留选择且顶部操作区不跳动", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "no-preference" });
    await openMap(page);
    await expect(page.getByRole("navigation", { name: "科目" })).toBeVisible();
    await expect(page.getByRole("button", { name: /^(开始练习|继续学习|复习知识点)$/ })).toHaveCount(0);
    const quiz = await enterLinear(page);
    const buttons = quiz.locator(".sheet-index button");
    await expect(buttons).toHaveCount(12);
    await expect(quiz.getByRole("button", { name: /提交本题|问助手/ })).toHaveCount(0);
    const submit = quiz.getByRole("button", { name: "整卷提交" });
    await expect(submit).toBeDisabled();
    const top = (await submit.boundingBox())!.y;
    const next = quiz.getByRole("button", { name: "下一题" });
    const previous = quiz.getByRole("button", { name: "上一题" });
    await expect(previous).toBeDisabled();
    await quiz.getByRole("radio").first().check();
    await next.click();
    await expect(quiz.locator("legend")).toContainText("第 2 题");
    await expect(buttons.nth(1)).toHaveAttribute("aria-current", "step");
    expect((await submit.boundingBox())!.y).toBeCloseTo(top, 0);
    await expect(quiz.getByRole("radio").first()).not.toBeChecked();
    await previous.click();
    await expect(quiz.getByRole("radio").first()).toBeChecked();
    await expect(quiz.getByText("本轮已答 1 / 12 题")).toBeVisible();
    await page.emulateMedia({ reducedMotion: "reduce" });
    await buttons.last().click();
    await expect(next).toBeDisabled();
    await expect(quiz.locator("legend")).toContainText("第 12 题");
});

test("窄屏交卷回看时错题解析完整显示", async ({ page }) => {
    await openMap(page);
    const quiz = await enterLinear(page);
    await page.setViewportSize({ width: 320, height: 568 });
    await finishSheet(quiz, 12);
    await quiz.getByRole("button", { name: "回看试卷" }).click();
    await expect(quiz.locator(".wrong")).toContainText("你的选择");
    const feedback = quiz.locator(".feedback").last();
    await feedback.scrollIntoViewIfNeeded();
    await expect(feedback).toBeInViewport();
    expect(await feedback.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBeTruthy();
});

test("地图指南可跳过和重开，跨章解锁只定位可练的先修点", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "no-preference" });
    const tasks: string[] = [];
    page.on("request", (req) => {
        if (req.method() === "POST" && req.url().endsWith("/tasks")) tasks.push(req.url());
    });
    await openMap(page);
    const button = (name: string) => page.getByRole("button", { name, exact: true });
    await button("数据结构").click();
    await expect(button("线性结构与栈")).not.toContainText(/推荐起点|推荐下一步/);
    await expect(button("栈操作")).toContainText("待解锁");
    const guide = button("地图指南");
    await expect(guide).toHaveAttribute("aria-expanded", "true");
    const frame = page.locator(".atlas-frame");
    const size = await frame.boundingBox();
    await button("跳过引导").click();
    await expect(guide).toHaveAttribute("aria-expanded", "false");
    await expect.poll(() => frame.boundingBox()).toEqual(size);
    await page.reload();
    await expect(guide).toHaveAttribute("aria-expanded", "false");
    await button("数据结构").click();
    await button("栈操作").click();
    await expect(guide).toHaveAttribute("aria-expanded", "false");
    await guide.click();
    await expect(page.locator(".guide-copy")).toContainText("先修点");
    await expect(page.locator(".locked-chapter")).toContainText("线性结构基础");
    await button("前往解锁").first().click();
    const target = page.locator(".curriculum-node.current");
    await expect(target.locator(".point-title")).toBeFocused();
    await expect(target).toHaveAttribute("style", /background-color/);
    await expect(target).not.toHaveAttribute("style", /background-color/);
    await expect(target).toContainText("线性结构基础");
    await expect(target.getByRole("button", { name: "开始学习" })).toBeEnabled();
    expect(tasks).toHaveLength(0);
});

test("同章重复前往解锁时仅目标卡片高亮，减少动态效果时直接定位", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "no-preference" });
    await openMap(page);
    const button = (name: string) => page.getByRole("button", { name, exact: true });
    await button("数据结构").click();
    await button("线性结构与栈").click();
    const card = page.locator(".curriculum-node").filter({ has: page.locator("#map-point-linear") });
    const resting = await card.evaluate((el) => getComputedStyle(el).backgroundColor);
    for (let i = 0; i < 2; i++) {
        await button("前往解锁").click();
        await expect(card).not.toHaveCSS("background-color", resting);
        await expect(page.locator(".curriculum-node[style*='background-color']")).toHaveCount(1);
        await expect(card).toHaveCSS("background-color", resting);
        await expect(card).not.toHaveAttribute("style", /background-color/);
    }
    await page.emulateMedia({ reducedMotion: "reduce" });
    await button("前往解锁").click();
    await expect(card.locator(".point-title")).toBeFocused();
    await expect(card).not.toHaveAttribute("style", /background-color/);
});

test("点击先修知识标签后仅高亮对应卡片并恢复", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "no-preference" });
    await openMap(page);
    await page.getByRole("button", { name: "数据结构", exact: true }).click();
    await page.getByRole("button", { name: "线性结构与栈", exact: true }).click();
    await page.locator(".point-toggle").first().click();
    await page.locator(".prerequisites button").filter({ hasText: "线性结构基础" }).click();
    const target = page.locator(".curriculum-node").filter({ has: page.locator("#map-point-linear") });
    await expect(target.locator(".point-title")).toBeFocused();
    await expect(target).toHaveAttribute("style", /background-color/);
    await expect(page.locator(".curriculum-node[style*='background-color']")).toHaveCount(1);
    await expect(target).not.toHaveAttribute("style", /background-color/);
});

test("手机从旗帜详情前往解锁，抽屉关闭后高亮先修卡片", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.emulateMedia({ reducedMotion: "no-preference" });
    const canvas = await openMap(page);
    await page.getByRole("button", { name: "数据结构", exact: true }).click();
    await page.getByRole("button", { name: "栈操作", exact: true }).click();
    await expect(page.locator(".curriculum-node")).toHaveCount(1);
    await expect(canvas).not.toHaveAttribute("data-moving", /.*/);
    const center = await canvas.evaluate((el) => ({ x: el.clientWidth / 2, y: el.clientHeight / 2 - 15 }));
    await canvas.click({ position: center });
    const drawer = page.getByRole("dialog", { name: "知识点详情" });
    await drawer.getByRole("button", { name: "前往解锁" }).click();
    await expect(drawer).toBeHidden();
    const card = page.locator(".curriculum-node.current");
    await expect(card).toHaveAttribute("style", /background-color/);
    await expect(card).toBeInViewport();
    await expect(card.locator(".point-title")).toBeFocused();
    await expect(card).not.toHaveAttribute("style", /background-color/);
});

test("普通卷直达加练并返回原题，平台提示与助手共享", async ({ page }) => {
    await openMap(page);
    const quiz = await enterLinear(page);
    const button = (name: string) => page.getByRole("button", { name, exact: true });
    await button("下一题").click();
    await quiz.getByRole("radio").first().check();
    await button("AI 加练").click();
    await expect(button("申请加练")).toBeEnabled();
    await button("返回练习").click();
    await expect(quiz.locator("legend")).toContainText("第 2 题");
    await expect(quiz.getByRole("radio").first()).toBeChecked();
    let requests = 0;
    page.on("request", (r) => {
        if (r.url().includes("/hints/")) requests++;
    });
    await button("平台提示").click();
    await expect(quiz.locator(".tip")).toContainText("约束条件");
    await button("打开学习助手").click();
    await expect(page.locator(".tutor .platform-result")).toContainText("约束条件");
    expect(requests).toBe(1);
});
