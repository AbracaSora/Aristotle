import { expect, test, type Page } from "@playwright/test";
import { expectStudentRail } from "./fixtures/course";

async function enter(page: Page, width: number) {
    await page.setViewportSize({ width, height: 800 });
    await page.goto("/");
    await page.getByRole("textbox", { name: "账号" }).fill("student2");
    await page.getByRole("button", { name: /进入学习空间/ }).click();
    await expectStudentRail(page);
    return page.getByRole("tablist", { name: "学习导航" });
}
async function expectMaterialsBar(page: Page) {
    await expect(page.getByRole("tablist", { name: "我的资料" })).toBeVisible();
    await expect(page.getByRole("button", { name: "返回学习地图" })).toHaveCount(0);
    await expect(page.getByRole("heading", { name: "我的资料" })).toHaveCount(0);
    const bar = await page.locator(".mat-nav").boundingBox();
    const workspace = await page.locator(".workspace").boundingBox();
    expect(bar?.x).toBe(workspace?.x);
    expect(bar?.width).toBe(workspace?.width);
}
test("桌面展开与收起有中间帧，三页可从图标和键盘进入", async ({ page }) => {
    const nav = await enter(page, 1366);
    const aside = page.locator(".student-rail");
    const width = () => aside.evaluate((el) => el.getBoundingClientRect().width);
    await expect.poll(width).toBe(216);
    const middle = await aside.evaluate(async (el) => {
        el.querySelector<HTMLButtonElement>(".rail-toggle")!.click();
        await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));
        return el.getBoundingClientRect().width;
    });
    expect(middle).toBeGreaterThan(68);
    expect(middle).toBeLessThan(216);
    await expect.poll(width).toBe(68);
    const files = nav.getByRole("tab", { name: "我的资料" });
    await files.click();
    await expect(files).toHaveAttribute("aria-selected", "true");
    await expect(page.getByRole("tab", { name: "资料库" })).toBeVisible();
    await page.setViewportSize({ width: 1920, height: 900 });
    await expectMaterialsBar(page);
    await files.press("ArrowDown");
    await expect(page.getByRole("heading", { name: "学习记录", exact: true })).toBeVisible();
    await expect(nav.getByRole("tab", { name: "学习记录" })).toBeFocused();
    await page.getByRole("button", { name: "展开导航" }).click();
    await expect.poll(width).toBe(216);
    await nav.getByRole("tab", { name: "学习地图" }).click();
    await expect(page.getByRole("heading", { name: "学习地图", exact: true })).toBeVisible();
    await page.getByRole("button", { name: /的用户菜单/ }).click();
    await expect(page.getByRole("menuitem")).toHaveText(["退出登录"]);
});
test("窄屏导航直接访问三页，减少动态效果时立即伸缩", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    const nav = await enter(page, 375);
    await expect(nav).toHaveAttribute("aria-orientation", "horizontal");
    for (const name of ["我的资料", "学习记录", "学习地图"]) {
        await nav.getByRole("tab", { name }).click();
        if (name === "我的资料") await expectMaterialsBar(page);
        else await expect(page.getByRole("heading", { name, exact: true })).toBeVisible();
        expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(375);
    }
    await page.setViewportSize({ width: 1140, height: 800 });
    await expect(nav).toHaveAttribute("aria-orientation", "vertical");
    await page.getByRole("button", { name: "展开导航" }).click();
    await expect(page.locator(".student-rail")).toHaveCSS("transition-duration", "0s");
});
