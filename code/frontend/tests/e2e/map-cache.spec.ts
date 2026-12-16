import { expect, test, type Page } from "@playwright/test";

test.use({ deviceScaleFactor: 2, reducedMotion: "reduce" });

const subjects = [7, 6, 5, 6].map((count, index) => ({
    seed: "course-" + index,
    regions: Array.from({ length: count }, (_, i) => ({
        id: "chapter-" + i,
        label: "章节" + i,
        type: "章节区域",
    })),
}));

async function selectSubject(page: Page, index: number) {
    const message = {
        type: "aristotle-knowledge-map",
        ...subjects[index],
        preload: subjects.filter((_, i) => i !== index),
    };
    return page.evaluate(async (data) => {
        const canvas = document.querySelector<HTMLCanvasElement>("#map")!;
        const ctx = canvas.getContext("2d")!;
        const draw = ctx.drawImage;
        await new Promise<void>((resolve) => {
            ctx.drawImage = function (...args: unknown[]) {
                Reflect.apply(draw, ctx, args);
                ctx.drawImage = draw;
                resolve();
            };
            window.postMessage(data, location.origin);
        });
        const pixels = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
        return Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", pixels)));
    }, message);
}

test("两倍像素比下预加载四科，切回时不重建底图且画面一致", async ({ page }) => {
    let started = 0,
        finished = 0;
    page.on("worker", (worker) => {
        if (!worker.url().endsWith("/map-world-worker.js")) return;
        started++;
        worker.on("close", () => finished++);
    });
    await page.goto("/knowledge-map-prototype.html?embedded=1");
    const first = await selectSubject(page, 0);
    await expect.poll(() => finished, { timeout: 12000 }).toBe(4);
    await expect(page.locator("body")).not.toHaveAttribute("data-renderer", "fallback");
    for (const index of [1, 2, 3]) expect(await selectSubject(page, index)).not.toEqual(first);
    expect(await selectSubject(page, 0)).toEqual(first);
    expect(started).toBe(4);
    await expect(page.locator("body")).not.toHaveAttribute("aria-busy", "true");
});
