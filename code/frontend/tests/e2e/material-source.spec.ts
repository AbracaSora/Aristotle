import { expect, test } from "@playwright/test";
import path from "node:path";
import { readFile } from "node:fs/promises";

test("PDF 经确认和授权后解释可追溯至原页，删除后停止检索", async ({ page }, info) => {
    const title = "线性序列的前驱";
    await page.goto("/");
    await page.getByRole("textbox", { name: "账号" }).fill("pdf-reader");
    await page.getByRole("textbox", { name: "密码" }).fill("demo-password");
    await page.getByRole("button", { name: /进入学习空间/ }).click();
    await expect(page.getByRole("heading", { name: "学习地图" })).toBeVisible();
    // The private material-management UI is WIP. Prepare the fixture through its API.
    const token = await page.evaluate(() => sessionStorage.getItem("aristotle-api-token"));
    const headers = { Authorization: "Bearer " + token };
    const scopes = await (await page.request.get("/api/v1/scopes", { headers })).json();
    const scope = scopes.items.find((s: { title: string }) => s.title === "data-structures · 线性结构与栈");
    expect(
        (await page.request.patch("/api/v1/learning-scope", { headers, data: { scope_id: scope.id } })).ok(),
    ).toBeTruthy();
    const pdf = await readFile(path.join(path.dirname(info.file), "fixtures", "linear-notes.pdf"));
    const upload = await page.request.post("/api/v1/material-imports/pdf", {
        headers,
        multipart: {
            title,
            file: { name: "linear-notes.pdf", mimeType: "application/pdf", buffer: pdf },
        },
    });
    expect(upload.ok()).toBeTruthy();
    const job = await upload.json();
    await expect
        .poll(async () => (await (await page.request.get("/api/v1/jobs/" + job.id, { headers })).json()).status)
        .toBe("succeeded");
    const list = await (await page.request.get("/api/v1/materials", { headers })).json();
    const material = list.items.find((item: { title: string }) => item.title === title);
    const chunk = material.chunks[0];
    const materialPath = "/api/v1/materials/" + material.id;
    expect(
        (
            await page.request.patch(materialPath + "/chunks/" + chunk.id, {
                headers,
                data: {
                    knowledge_id: chunk.knowledge_id,
                    status: "confirmed",
                },
            })
        ).ok(),
    ).toBeTruthy();
    async function findSource() {
        const response = await page.request.post("/api/v1/retrieval/search", {
            headers,
            data: {
                query: "predecessor",
                knowledge_id: chunk.knowledge_id,
                mode: "keyword",
                allow_external_query: false,
            },
        });
        expect(response.ok()).toBeTruthy();
        return (await response.json()).items.find((hit: { title: string }) => hit.title === title);
    }
    const hit = await findSource();
    expect(hit.external_processing_allowed).toBe(false);
    expect(hit.text).toContain("one immediate predecessor");
    expect(
        (await page.request.patch(materialPath + "/external-consent", { headers, data: { allowed: true } })).ok(),
    ).toBeTruthy();
    expect((await findSource()).external_processing_allowed).toBe(true);
    const explanation = await page.request.post("/api/v1/explanations", {
        headers,
        data: {
            knowledge_id: chunk.knowledge_id,
            query: "predecessor",
            source_keys: [hit.id],
            allow_external: true,
        },
    });
    expect(explanation.ok()).toBeTruthy();
    const jobId = (await explanation.json()).id;
    const result = async () => (await page.request.get("/api/v1/jobs/" + jobId, { headers })).json();
    await expect.poll(async () => (await result()).status).toBe("succeeded");
    expect((await result()).result.sources).toContainEqual(
        expect.objectContaining({
            id: hit.id,
            location: hit.location,
            text: expect.stringContaining("one immediate predecessor"),
        }),
    );
    expect((await page.request.delete(materialPath, { headers })).ok()).toBeTruthy();
    expect(await findSource()).toBeUndefined();
});
