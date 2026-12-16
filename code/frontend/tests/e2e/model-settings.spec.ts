import { expect, test } from "@playwright/test";

test("管理员看到真实调用计数和保存后生效的限制", async ({ page }) => {
    await page.route("**/api/v1/admin/model-calls", (route) =>
        route.fulfill({
            json: {
                items: [
                    {
                        id: "fixture-call",
                        purpose: "annotation",
                        model: "test",
                        status: "succeeded",
                        external_calls: 2,
                        usage: { total_tokens: 12 },
                    },
                ],
            },
        }),
    );
    await page.goto("/");
    await page.getByRole("textbox", { name: "账号" }).fill("admin");
    await page.getByRole("button", { name: /进入学习空间/ }).click();
    await expect(page.getByText("最近 1 条模型记录共发出 2 次外部请求。")).toBeVisible();
    const panel = page
        .locator("section")
        .filter({ has: page.getByRole("heading", { name: "模型调用设置" }) })
        .last();
    await panel.locator("input").first().fill("9");
    await page.route("**/api/v1/admin/jobs", (route) =>
        route.fulfill({ status: 503, json: { error: { message: "任务列表暂不可用" } } }),
    );
    await panel.getByRole("button", { name: "保存配置" }).click();
    await expect(page.getByText(/配置版本已保存并记录审计。刷新工作台失败/)).toBeVisible();
    await expect(panel.getByText(/当前调用限制：单次 9 秒/)).toBeVisible();
});
