import { describe, it, expect, vi } from "vitest";
import { jobError, jobLabel, citations, importMaterial, validateImport } from "../features/materials/materials";
describe("selected material import", () => {
    it("rejects missing targets and oversized text", () => {
        expect(() => validateImport([], "hello")).toThrow();
        expect(() => validateImport(["point:p"], "x".repeat(20001))).toThrow();
        expect(() => validateImport(["point:p"], "   ")).toThrow();
    });
    it("uses strict endpoint with all permissions disabled by default", async () => {
        const call = vi.fn().mockResolvedValue({ id: "j" });
        await importMaterial(call, {
            title: "资料",
            text: "正文",
            targets: ["chapter:c", "point:p"],
            permissions: { embedding: false, explanation: false, practice: false },
        });
        expect(call).toHaveBeenCalledWith("/material-imports/selected", "POST", {
            source_type: "text",
            title: "资料",
            text: "正文",
            targets: ["chapter:c", "point:p"],
            embedding_allowed: false,
            explanation_allowed: false,
            practice_allowed: false,
        });
    });
    it("keeps explicit independent permission values", async () => {
        const call = vi.fn().mockResolvedValue({});
        await importMaterial(call, {
            title: "a",
            text: "b",
            targets: ["point:p"],
            permissions: { embedding: true, explanation: false, practice: false },
        });
        expect(call.mock.calls[0][2]).toMatchObject({
            embedding_allowed: true,
            explanation_allowed: false,
            practice_allowed: false,
        });
    });
});

it("显示资料来源位置以及后台返回的失败原因", () => {
    const job = { id: "a", status: "failed", kind: "live_index", result: { error: "模型额度不足" } };
    expect(jobError(job)).toBe("模型额度不足");
    expect(jobLabel(job)).toBe("向量索引 · 失败");
    expect(citations({ citations: ["p1"], sources: [{ id: "p1", title: "讲义", location: "第 3 页" }] })).toEqual([
        "讲义 · 第 3 页",
    ]);
    expect(citations({ citations: ["p2"] })).toEqual(["p2"]);
});
