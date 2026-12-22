import { expect, type Locator, type Page } from "@playwright/test";

export async function enterLinear(page: Page) {
    await page.getByRole("button", { name: "数据结构", exact: true }).click();
    await page.getByRole("button", { name: "线性结构与栈", exact: true }).click();
    await expect(page.getByRole("button", { name: /当前学习安排|预设练习与小测|返回连续答题/ })).toHaveCount(0);
    const point = page.locator(".curriculum-node").filter({ hasText: "线性结构基础" }).first();
    const action = point.getByRole("button", { name: /^(开始学习|继续学习|订正练习|复习)$/ });
    await action.click();
    await page.getByRole("button", { name: /^(开始|继续)练习$/ }).click();
    const practice = page.getByRole("region", { name: "课程预设练习" });
    await expect(practice.locator("legend")).toBeVisible();
    return practice;
}

export async function availableFlag(canvas: Locator) {
    return canvas.evaluate((element) => {
        const surface = element as HTMLCanvasElement;
        if (surface.hasAttribute("data-moving") || surface.ownerDocument.body.hasAttribute("aria-busy"))
            throw new Error("地图尚未就绪");
        const pixels = surface.getContext("2d")!.getImageData(0, 0, surface.width, surface.height).data;
        for (let i = 0; i < pixels.length; i += 4) {
            if (pixels[i] === 255 && pixels[i + 1] === 249 && pixels[i + 2] === 235) {
                return {
                    x: ((((i / 4) % surface.width) + 0.5) * surface.clientWidth) / surface.width,
                    y: ((Math.floor(i / 4 / surface.width) + 0.5) * surface.clientHeight) / surface.height,
                };
            }
        }
        throw new Error("可学习旗帜未绘制");
    });
}

export async function expectStudentRail(page: Page) {
    const shell = page.locator(".student-shell");
    await expect(shell).toBeVisible();
    const sidebar = shell.locator("aside.student-rail");
    const navigation = sidebar.getByRole("tablist", { name: "学习导航" });
    await expect(navigation.getByRole("tab")).toHaveCount(3);
    for (const name of ["学习地图", "我的资料", "学习记录"]) {
        await expect(navigation.getByRole("tab", { name })).toBeVisible();
    }
    await expect(sidebar.getByRole("button", { name: /的用户菜单/ })).toBeVisible();
}

// The isolated browser bank places the correct option under A before display shuffling.
export async function answerSheet(practice: Locator, misses = 0) {
    const numbers = practice.locator(".sheet-index button");
    await expect(numbers.first()).toBeVisible();
    const count = await numbers.count();
    expect([12, 9, 6]).toContain(count);
    for (let i = 0; i < count; i++) {
        await numbers.nth(i).click();
        await expect(practice.locator("legend")).toContainText(`第 ${i + 1} 题`);
        await practice.locator(`input[value="${i < misses ? "B" : "A"}"]`).check();
    }
    await expect(practice.getByRole("button", { name: "整卷提交" })).toBeEnabled();
    return count;
}

export async function finishSheet(practice: Locator, misses = 0) {
    const count = await answerSheet(practice, misses);
    await practice.getByRole("button", { name: "整卷提交" }).click();
    await expect(practice.getByText("本轮练习已完成")).toBeVisible();
    await expect(practice.locator(".round-counts")).toContainText(`答对 ${count - misses} 题`);
    return count;
}
