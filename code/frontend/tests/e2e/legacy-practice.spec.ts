import { expect, test } from "@playwright/test";

test("旧练习只提示版本不兼容，重试和返回不会提交或重开", async ({ page }) => {
    const writes: string[] = [];
    await page.goto("/");
    await page.getByRole("textbox", { name: "账号" }).fill("student2");
    await page.getByRole("textbox", { name: "密码" }).fill("demo-password");
    await page.getByRole("button", { name: /进入学习空间/ }).click();
    await page.getByRole("button", { name: "数据结构", exact: true }).click();
    await page.getByRole("button", { name: "线性结构与栈", exact: true }).click();
    const point = page.locator(".curriculum-node").filter({ hasText: "线性结构基础" }).first();
    await point.getByRole("button", { name: /开始学习|继续学习|订正练习|复习/ }).click();
    // Explicit legacy contract fixture. Never submit this response to the live grading API.
    await page.route("**/api/v1/tasks", (route) =>
        route.fulfill({
            json: {
                id: "archived",
                policy_version: "mastery-v3",
                next_question_key: "q",
                attempts: [],
                questions: [
                    {
                        key: "q",
                        stem: "旧题",
                        options: [
                            { id: "A", text: "甲" },
                            { id: "B", text: "乙" },
                        ],
                    },
                ],
            },
        }),
    );
    page.on("request", (request) => {
        const path = new URL(request.url()).pathname;
        if (request.method() !== "GET" && path.includes("/tasks")) writes.push(path);
    });
    await page.getByRole("button", { name: /^(开始|继续)练习$/ }).click();
    const region = page.getByRole("region", { name: "课程预设练习" });
    await expect(region).toContainText("版本不受支持");
    await expect(region.getByRole("radio")).toHaveCount(0);
    await region.getByRole("button", { name: "重新加载题目" }).click();
    await expect(region).toContainText("版本不受支持");
    await region.getByRole("button", { name: "返回学习地图" }).click();
    await expect(point).toBeVisible();
    expect(writes).toEqual(["/api/v1/tasks", "/api/v1/tasks"]);
});
