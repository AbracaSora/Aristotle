import { expect, test, type Page } from "@playwright/test";
import { openLibrary, selectChapter } from "./material-form";

const pdf = "tests/e2e/fixtures/linear-notes.pdf";
async function openPdf(page: Page, available: boolean) {
    await page.route("**/material-targets", async (route) => {
        const response = await route.fetch();
        await route.fulfill({ response, json: { ...(await response.json()), mineru_available: available } });
    });
    const form = await openLibrary(page);
    await form.getByLabel("标题").fill("解析练习");
    await form.getByRole("button", { name: "上传 PDF" }).click();
    await form.getByLabel("PDF 文件").setInputFiles(pdf);
    await selectChapter(page);
    return form;
}

test("未启用 MinerU 时仍可在本地解析 PDF", async ({ page }) => {
    const form = await openPdf(page, false);
    await expect(form.getByLabel("本地解析")).toBeChecked();
    await expect(form.getByLabel(/MinerU 智能解析/)).toBeDisabled();
    const response = page.waitForResponse("**/material-imports/pdf/selected");
    await form.locator("[type=submit]").click();
    expect((await response).status()).toBe(202);
    await expect(form).toBeHidden({ timeout: 12000 });
    await expect(page.getByText("资料导入成功。", { exact: true })).toBeVisible();
});

test("MinerU 授权只适用于当前文件和本次导入", async ({ page }) => {
    const form = await openPdf(page, true);
    const online = form.getByLabel(/MinerU 智能解析/);
    const consent = form.getByLabel(/同意将本次整份/);
    await expect(form.getByLabel("本地解析")).toBeChecked();
    await online.check();
    await expect(form.locator("[type=submit]")).toBeDisabled();
    await consent.check();
    await form.getByLabel("PDF 文件").setInputFiles(pdf);
    await expect(consent).not.toBeChecked();
    await consent.check();
    await form.getByLabel("本地解析").check();
    await online.check();
    await expect(consent).not.toBeChecked();
    await consent.check();
    await page.getByRole("button", { name: "关闭导入" }).click();
    await page.getByRole("button", { name: "导入资料" }).click();
    await expect(form.getByLabel("本地解析")).toBeChecked();
    await online.check();
    await expect(consent).not.toBeChecked();
    await consent.check();
    await form.getByRole("button", { name: "粘贴文本" }).click();
    await expect(online).toHaveCount(0);
    await form.getByRole("button", { name: "上传 PDF" }).click();
    await expect(form.getByLabel("本地解析")).toBeChecked();
});

test("MinerU 失败后需重新授权，查询进度不重复上传", async ({ page }) => {
    const requests: string[] = [];
    await page.route("**/material-imports/pdf/selected", async (route) => {
        requests.push(route.request().postDataBuffer()!.toString("latin1"));
        await route.fulfill({ status: 202, json: { id: "mineru-" + requests.length, status: "queued" } });
    });
    await page.route("**/jobs/mineru-1", (route) =>
        route.fulfill({ json: { id: "mineru-1", status: "failed", error: "解析失败" } }),
    );
    await page.route("**/jobs/mineru-2", (route) => route.fulfill({ json: { id: "mineru-2", status: "succeeded" } }));
    await page.route("**/jobs/mineru-2", (route) => route.fulfill({ status: 502, json: { detail: "查询失败" } }), {
        times: 3, // 首次查询及统一轮询的两次自动重试均失败。
    });
    const form = await openPdf(page, true);
    await form.getByLabel(/MinerU 智能解析/).check();
    const consent = form.getByLabel(/同意将本次整份/);
    const send = form.locator("[type=submit]");
    await consent.check();
    await send.click();
    await expect(form.getByRole("alert")).toContainText("解析失败");
    await expect(consent).not.toBeChecked();
    await expect(send).toBeDisabled();
    await consent.check();
    await send.click();
    await form.getByRole("button", { name: "查询进度" }).click();
    await expect(form).toBeHidden();
    expect(requests).toHaveLength(2);
    for (const body of requests) {
        for (const [key, value] of Object.entries({
            parser: "mineru",
            allow_mineru: "true",
            targets: "chapter:ds",
            embedding_allowed: "false",
            practice_allowed: "false",
            explanation_allowed: "false",
        }))
            expect(body).toContain(`name="${key}"\r\n\r\n${value}\r\n`);
    }
});
