import { expect, type Page } from "@playwright/test";

export async function openLibrary(page: Page, account = "student2") {
    await page.goto("/");
    await page.getByRole("textbox", { name: "账号" }).fill(account);
    await page.getByRole("button", { name: /进入学习空间/ }).click();
    await page.getByRole("tab", { name: "我的资料", exact: true }).click();
    const panel = page.getByRole("tabpanel", { name: "资料库" });
    const open = panel.getByRole("button", { name: "导入资料" });
    await expect(open).toBeVisible();
    const dialog = page.getByRole("dialog", { name: "导入资料" });
    await expect(dialog).toBeHidden();
    await open.click();
    await expect(dialog).toBeVisible();
    return dialog.locator("form");
}
export async function selectChapter(page: Page) {
    await page.locator(".materials .n-base-selection-tags").first().click();
    await page.locator(".n-tree-node").filter({ hasText: "线性结构与栈" }).locator(".n-checkbox").first().click();
    await page.keyboard.press("Escape");
}
