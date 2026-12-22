import { expect, test, type Page } from "@playwright/test";
import { enterLinear } from "./fixtures/course";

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

test("桌面换题按新题号更新，过渡期间操作区和题目分别由浏览器处理", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "no-preference" });
    await openMap(page);
    await expect(page.getByRole("navigation", { name: "科目" })).toBeVisible();
    await expect(page.getByRole("button", { name: /^(开始练习|继续学习|复习知识点)$/ })).toHaveCount(0);
    const quiz = await enterLinear(page);
    const submit = quiz.getByRole("button", { name: "提交本题" });
    await expect(submit).toBeDisabled();
    await expect(quiz.getByRole("button", { name: /获取提示/ })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "打开学习助手" })).toBeVisible();
    await expect(page.locator(".milestone")).toBeHidden();
    await expect(page.getByRole("region", { name: "最终小测" })).toBeHidden();
    const position = await submit.boundingBox();
    const rows = quiz.locator(".option-row");
    const last = await rows.last().boundingBox();
    expect(position!.y - last!.y - last!.height).toBeCloseTo(40, 0);
    await expect(quiz).toHaveCSS("box-shadow", "none");
    await expect(rows.first()).toHaveCSS("border-radius", "0px");
    const correct = rows.filter({ has: page.getByText("一对一", { exact: true }) }).getByRole("radio");
    await correct.check();
    await expect(correct).toBeChecked();
    await expect.poll(() => submit.boundingBox()).toEqual(position);
    await submit.click();
    await expect(quiz.getByRole("status")).toContainText("答对了");
    await expect(quiz.getByRole("button", { name: /追问解析/ })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "打开学习助手" })).toBeVisible();
    await expect(quiz.locator(".verdict p")).not.toBeEmpty();
    const next = quiz.getByRole("button", { name: "下一题" });
    // 解析在选项下方展开，主按钮随内容下移并保持横向对齐。
    await expect
        .poll(async () => {
            const feedback = await quiz.locator(".verdict").boundingBox();
            const button = await next.boundingBox();
            if (!feedback || !button) return null;
            return { ...button, y: Math.round(button.y - feedback.y - feedback.height) };
        })
        .toEqual({ ...position, y: 40 });
    const snapshots = page.evaluate(
        () =>
            new Promise<string[]>((resolve) => {
                const names = new Set<string>();
                function collect(e: AnimationEvent) {
                    if (e.pseudoElement) names.add(e.pseudoElement);
                }
                document.addEventListener("animationstart", collect);
                setTimeout(() => {
                    document.removeEventListener("animationstart", collect);
                    resolve([...names]);
                }, 1500);
            }),
    );
    await next.click();
    await expect(quiz.locator("legend")).toContainText("第 2 题");
    await expect(quiz.getByRole("button", { name: /获取提示/ })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "打开学习助手" })).toBeVisible();
    await expect(quiz.locator(".verdict")).toHaveCount(0);
    await expect(quiz.getByRole("radio").first()).not.toBeChecked();
    expect(await snapshots).toEqual(
        expect.arrayContaining(["::view-transition-new(practice-question)", "::view-transition-group(answer-actions)"]),
    );
});

test("窄屏答错后解析完整显示在操作栏上方", async ({ page }) => {
    await openMap(page);
    const quiz = await enterLinear(page);
    await page.setViewportSize({ width: 320, height: 568 });
    await quiz
        .locator(".option-row")
        .filter({ has: page.getByText("一对多", { exact: true }) })
        .getByRole("radio")
        .check();
    await quiz.getByRole("button", { name: "提交本题" }).click();
    const verdict = quiz.getByRole("status");
    await expect(verdict).toBeFocused();
    await expect(verdict).toBeInViewport({ ratio: 1 });
    await expect
        .poll(async () => {
            const panel = await verdict.boundingBox();
            const controls = await quiz.locator(".study-controls").boundingBox();
            return panel && controls && panel.y + panel.height <= controls.y;
        })
        .toBe(true);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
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
