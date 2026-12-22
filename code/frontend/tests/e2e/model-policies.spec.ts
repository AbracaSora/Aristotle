import { expect, test } from "@playwright/test";

test("管理页保存长任务和向量时限，清空后可恢复继承", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("textbox", { name: "账号" }).fill("admin");
    await page.getByRole("button", { name: /进入学习空间/ }).click();
    const panel = page.getByTestId("limits-long_generation");
    await expect(panel).toContainText("120 秒", { timeout: 6500 });
    const fields = panel.locator("input");
    await fields.first().fill("98");
    await fields.nth(1).fill("160");
    const vector = page.getByTestId("limits-embedding");
    await vector.locator("input").first().fill("8");
    const save = page.getByRole("button", { name: "保存配置" });
    await save.click();
    await expect(panel).toContainText("单次 98 秒，合计 160 秒");
    await page.reload();
    await expect(fields.first()).toHaveValue("98");
    await expect(vector).toContainText("单次 8 秒");
    await panel.getByRole("button", { name: "恢复默认" }).click();
    await vector.getByRole("button", { name: "跟随普通交互" }).click();
    await save.click();
    await expect(panel).toContainText("单次 120 秒，合计 240 秒");
    await expect(vector.locator("input").first()).toHaveValue("");
});

test("短暂断网只续查原任务，报告超时保留上次结果", async ({ page }) => {
    let posts = 0;
    let queries = 0;
    await page.route("**/api/v1/me/learning-report", async (route) => {
        if (route.request().method() === "POST") {
            posts++;
            return route.fulfill({ json: { id: "check-timeout" } });
        }
        await route.fulfill({ json: { report: { report: "上次成功报告", generated_at: 1, data_cutoff: 1 } } });
    });
    await page.route("**/api/v1/me/learning-report/jobs/check-timeout", async (route) => {
        queries++;
        if (queries === 1) return route.fulfill({ status: 503, json: {} });
        await route.fulfill({ json: { status: "failed", error_code: "timeout" } });
    });
    await page.goto("/");
    await page.getByRole("button", { name: /进入学习空间/ }).click();
    await page.getByRole("button", { name: /的用户菜单/ }).click();
    await page.getByRole("menuitem", { name: "学习记录" }).click();
    const panel = page.locator(".report-panel");
    await expect(panel).toContainText("上次成功报告");
    await panel.getByRole("button", { name: "生成 / 更新整体报告" }).click();
    await expect(panel).toContainText("生成报告超时", { timeout: 6500 });
    await expect(panel).toContainText("上次成功报告");
    expect(queries).toBe(2);
    expect(posts).toBe(1);
});

test("回到学习记录自动续查进行中的报告，无需再次申请", async ({ page }) => {
    let pending = true;
    let posts = 0;
    await page.route("**/api/v1/me/learning-report", (route) => {
        if (route.request().method() === "POST") posts++;
        return route.fulfill({
            json: pending
                ? { report: null, pending_job: { id: "inflight" } }
                : { report: { report: "续查完成", generated_at: 2, data_cutoff: 1 } },
        });
    });
    await page.route("**/api/v1/me/learning-report/jobs/inflight", (route) => {
        pending = false;
        return route.fulfill({ json: { status: "succeeded" } });
    });
    await page.goto("/");
    await page.getByRole("button", { name: /进入学习空间/ }).click();
    await page.getByRole("button", { name: /的用户菜单/ }).click();
    await page.getByRole("menuitem", { name: "学习记录" }).click();
    await expect(page.locator(".report-panel")).toContainText("续查完成");
    expect(posts).toBe(0);
});
