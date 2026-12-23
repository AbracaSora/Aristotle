import { expect, type Page } from "@playwright/test";

export async function checkQuestionHistory(page: Page) {
    const row = page.getByRole("button", { name: /顺序表.*资料问答/ }).first();
    await expect(row).toContainText("顺序表", { timeout: 12000 });
    await page.getByRole("button", { name: "查看任务详情 · 顺序表" }).click();
    const record = page.getByRole("dialog", { name: "任务详情" });
    await expect(record).toContainText("请核对所引段落");
    await expect(record).toContainText("线性表笔记");
    await expect(record).toContainText("第 1 段");
    await expect(record.locator(".passage summary")).not.toContainText("第 1 段");
    await expect(record.locator(".passage .location")).toBeHidden();
    await record.getByText("查看引用原文").click();
    await expect(record.locator(".passage .location")).toHaveText(/第 1 段/);
    await expect(record.locator(".passage p")).toContainText("顺序表的存储位置连续");
    await page.keyboard.press("Escape");
    await expect(record).toBeHidden();
    await row.click();
    const bubble = page.locator(".user-bubble");
    await expect(bubble).toHaveText(["存储位置连续", "顺序表"]);
    await expect(page.getByLabel("检索范围")).toHaveValue("chapter:ds");
    await expect(page.locator(".chosen")).toHaveCount(2);
    await page.locator(".chosen summary").first().click();
    await expect(page.locator(".chosen").first()).toContainText("线性表笔记");
    await expect(page.getByRole("region", { name: "本次回答" }).last()).toContainText("请核对所引段落");
    const input = page.getByLabel("问题或关键词");
    await input.fill("未发送的问题");
    await page.getByRole("button", { name: "返回记录" }).click();
    await page
        .getByRole("button", { name: /存储位置连续.*资料问答/ })
        .first()
        .click();
    await expect(bubble).toHaveText(["存储位置连续"]);
    await page.getByRole("button", { name: "恢复草稿" }).click();
    await expect(input).toHaveValue("未发送的问题");
}

export async function checkEmptyAnswer(page: Page) {
    const input = page.getByLabel("问题或关键词");
    await page.route("**/retrieval/search", (route) => route.fulfill({ json: { items: [] } }), { times: 1 });
    await input.fill("你好");
    await input.press("Control+Enter");
    await expect(page.locator(".user-bubble").last()).toHaveText("你好");
    await expect(page.getByRole("region", { name: "本次回答" }).last().locator(".answer-md")).toContainText(
        "没有找到相关资料",
    );
    await expect(input).toHaveValue("");
    await expect(page.locator(".source-panel")).toBeHidden();
    await input.fill("继续提问");
    await expect(page.getByRole("button", { name: "匹配来源" })).toBeEnabled();
}
