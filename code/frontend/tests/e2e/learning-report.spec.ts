import { test, expect } from "@playwright/test";

test("生成超时后可读取已有报告，更新失败仍保留正文和时间", async ({ page }) => {
    let saved = false;
    const report = { generated_at: 1760000000, data_cutoff: 1759990000, report: "已保存的学习报告正文" };
    await page.route("**/me/learning-report", (r) =>
        r.fulfill({
            json: r.request().method() === "POST" ? { id: "test-job" } : { report: saved ? report : null },
        }),
    );
    await page.route("**/me/learning-report/jobs/*", (r) =>
        r.fulfill({ json: { status: "failed", error_code: "timeout" } }),
    );
    await page.goto("/");
    await page.getByRole("textbox", { name: "账号" }).fill("student2");
    await page.getByRole("button", { name: /进入学习空间/ }).click();
    await page.getByRole("tab", { name: "学习记录", exact: true }).click();
    const panel = page.getByRole("region", { name: "整体学习报告" });
    const empty = panel.getByText("暂无已生成报告");
    await expect(empty).toBeVisible();
    await panel.getByRole("button", { name: "生成报告" }).click();
    const alert = panel.getByRole("alert");
    await expect(alert).toContainText("生成报告超时");
    await expect(empty).toHaveCount(0);
    const space = await panel.evaluate(
        (el) =>
            el.querySelector(".n-alert")!.getBoundingClientRect().top -
            el.querySelector("header")!.getBoundingClientRect().bottom,
    );
    expect(space).toBeGreaterThanOrEqual(16);
    await page.setViewportSize({ width: 360, height: 800 });
    saved = true;
    await alert.getByRole("button", { name: "重新读取已有报告" }).click();
    await expect(alert).toHaveCount(0);
    await expect(panel).toContainText(report.report);
    await panel.getByRole("button", { name: "更新报告" }).click();
    await expect(alert).toContainText("生成报告超时");
    await expect(panel).toContainText(report.report);
    await expect(panel).toContainText("数据截至");
    expect(await panel.evaluate((el) => el.scrollWidth - el.clientWidth)).toBe(0);
});
