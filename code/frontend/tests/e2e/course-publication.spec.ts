import { expect, test } from "@playwright/test";

test("维护者可以更正发布包并核对发布结果", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("textbox", { name: "账号" }).fill("editor");
    await page.getByRole("button", { name: /进入学习空间/ }).click();
    const form = page.getByRole("region", { name: "发布 408 课程" });
    const input = form.getByRole("textbox");
    const submit = form.getByRole("button", { name: "发布课程版本" });
    const body = { graph_version: "test-publication", subjects: [], chapters: [], knowledge_points: [], questions: [] };
    await input.fill("{");
    await expect(submit).toBeDisabled();
    await input.fill(JSON.stringify(body));
    await form.getByRole("checkbox").check();
    await submit.click();
    await expect(form.getByRole("alert")).toContainText("输入校验失败");
    const subject_id = "data-structures";
    const sample = {
        graph_version: "checked-publication",
        subjects: [subject_id, "computer-networks", "computer-organization", "operating-systems"].map((id, order) => ({
            id,
            name: id,
            order,
        })),
        chapters: [{ id: "ds", name: "数据结构", subject_id, order: 0 }],
        knowledge_points: [
            {
                id: "linear",
                name: "线性表",
                chapter_id: "ds",
                subject_id,
                order: 0,
                prerequisite_ids: [],
                preset_set: { id: "linear-v2", version: 1, question_keys: [] },
            },
        ],
        questions: [],
    };
    await page.route("**/api/v1/admin/curriculum", async (route) => {
        expect(route.request().postDataJSON()).toEqual(sample);
        await route.fulfill({ json: { graph_version: sample.graph_version, knowledge_points: 1 } });
    });
    await input.fill(JSON.stringify(sample));
    await expect(submit).toBeDisabled();
    await form.getByRole("checkbox").check();
    await submit.click();
    await expect(form.getByRole("status")).toContainText("已发布 checked-publication");
});
