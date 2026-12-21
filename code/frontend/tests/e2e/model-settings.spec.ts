import { expect, test } from "@playwright/test";

test("管理员切换生成模型，刷新失败时仍可核实已保存的模型和限制", async ({ page }) => {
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
    await expect(panel.getByText(/当前配置为 browser-fixture/)).toBeVisible();
    await expect(panel.locator(".n-input-number input").nth(1)).toHaveValue("0");
    await panel.getByTestId("generation-model").click();
    await page.getByText("second-fixture", { exact: true }).click();
    await panel.locator(".n-input-number input").first().fill("9");
    await page.route("**/api/v1/admin/jobs", (route) =>
        route.fulfill({ status: 503, json: { error: { message: "任务列表暂不可用" } } }),
    );
    await panel.getByRole("button", { name: "保存配置" }).click();
    await expect(page.getByText(/配置版本已保存并记录审计。刷新工作台失败/)).toBeVisible();
    await expect(panel.getByText(/当前调用限制：单次 9 秒，最多重试 0 次/)).toBeVisible();
    await expect(panel.getByText(/当前配置为 second-fixture/)).toBeVisible();
    await expect(page.getByText(/生成：second-fixture/)).toBeVisible();
    const token = await page.evaluate(() => sessionStorage.getItem("aristotle-api-token"));
    const state = await page.request.get("/api/v1/model-status", {
        headers: { Authorization: "Bearer " + token },
    });
    expect((await state.json()).generation.model).toBe("second-fixture");
    await page.unroute("**/api/v1/admin/jobs");
    await page.reload();
    await expect(panel.getByText(/当前配置为 second-fixture/)).toBeVisible();
    const model = panel.getByTestId("generation-model");
    await model.hover();
    await model.locator(".n-base-clear").click();
    await panel.getByRole("button", { name: "保存配置" }).click();
    await expect(panel.getByText(/当前配置为 browser-fixture/)).toBeVisible();
});
