import { expect, test } from "@playwright/test";

test("知识点首练保存两道草稿、续做、整卷提交并回看", async ({ page }) => {
    const button = (name: string) => page.getByRole("button", { name, exact: true });
    const point = page.locator(".curriculum-node").filter({ hasText: "数据、逻辑结构与存储结构" }).first();
    const enter = async () => {
        await point.getByRole("button", { name: /^(开始学习|继续学习|订正练习|复习)$/ }).click();
        const intro = page.getByRole("region", { name: "知识点简介" });
        const sheet = page.getByRole("navigation", { name: "本轮题号" });
        await expect(intro.or(sheet)).toBeVisible();
        if (await intro.isVisible()) await button("开始练习").click();
        await expect(sheet.getByRole("button")).toHaveCount(12);
    };
    await page.goto("/");
    await page.getByRole("textbox", { name: "账号" }).fill("student2");
    await page.getByRole("textbox", { name: "密码" }).fill("demo-password");
    await page.getByRole("button", { name: /进入学习空间/ }).click();
    await button("数据结构").click();
    await button("基本概念").click();
    await enter();
    const radios = page.locator(".mastery").getByRole("radio");
    const submissions: string[] = [];
    page.on("request", (req) => {
        if (req.method() === "POST" && /\/tasks\/[^/]+\/submit$/.test(req.url())) submissions.push(req.url());
    });
    await radios.first().check();
    await button("下一题").click();
    await expect(page.locator(".mastery legend")).toContainText("第 2 题");
    await radios.nth(1).check();
    await expect(button("整卷提交")).toBeDisabled();
    await button("保存并暂停").click();
    await enter();
    await expect(page.getByText("本轮已答 2 / 12 题")).toBeVisible();
    await expect(page.locator(".mastery legend")).toContainText("第 1 题");
    await expect(radios.first()).toBeChecked();
    await button("下一题").click();
    await expect(page.locator(".mastery legend")).toContainText("第 2 题");
    await expect(radios.nth(1)).toBeChecked();
    for (let i = 3; i <= 12; i++) {
        await button("下一题").click();
        await expect(page.locator(".mastery legend")).toContainText(`第 ${i} 题`);
        await radios.nth(i % 3).check();
    }
    expect(submissions).toHaveLength(0);
    await button("整卷提交").click();
    await expect(page.getByText(/本卷答对.*独立答对 \d+/)).toBeVisible();
    await expect(page.getByText("本轮已答 12 / 12 题")).toBeVisible();
    await page.getByRole("button", { name: /^第 1 题，/ }).click();
    await expect(page.locator(".mastery legend")).toContainText("第 1 题");
    await expect(radios.first()).toBeChecked();
    await expect(radios.first()).toBeDisabled();
    expect(submissions).toHaveLength(1);
});
