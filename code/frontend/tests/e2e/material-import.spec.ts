import { expect, test } from "@playwright/test";

test("学生明确提交资料，保留所选章节且默认不向外部模型授权", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("textbox", { name: "账号" }).fill("student2");
    await page.getByRole("button", { name: /进入学习空间/ }).click();
    await page.getByRole("button", { name: "student2 的用户菜单" }).click();
    await page.getByRole("menuitem", { name: "我的资料" }).click();

    const form = page.locator(".materials form");
    const send = form.getByRole("button", { name: "导入", exact: true });
    await expect(send).toHaveAttribute("type", "submit");
    await expect(send).toBeEnabled();
    await form.getByLabel("标题").fill("栈操作笔记");
    await form.getByLabel("正文").fill("先入栈的元素后出栈。");
    await form.locator(".n-base-selection-tags").click();
    await page.locator(".n-base-select-option").filter({ hasText: "线性结构与栈" }).click();
    await page.keyboard.press("Escape");
    const posted = page.waitForResponse(
        (r) => r.request().method() === "POST" && r.url().endsWith("/material-imports/selected"),
    );
    await send.click();
    const response = await posted;
    expect(response.ok()).toBeTruthy();
    expect(response.request().postDataJSON()).toMatchObject({
        targets: ["chapter:ds"],
        embedding_allowed: false,
        explanation_allowed: false,
        practice_allowed: false,
    });
    const note = page.locator(".materials article").filter({ hasText: "栈操作笔记" });
    await expect(note).toContainText("线性结构与栈", { timeout: 12000 });
    await note.getByText("查看原文与片段").click();
    await expect(note).toContainText("先入栈的元素后出栈。");
    await expect(note.getByRole("checkbox", { checked: true })).toHaveCount(0);
});
