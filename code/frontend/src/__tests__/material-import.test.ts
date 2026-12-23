import { pollIntervalMs } from "../modelTasks";
import { describe, it, expect, vi } from "vitest";
import {
    recommendedSources,
    subjectGroups,
    targetTree,
    targetNames,
    matchesChapter,
    jobError,
    jobStatus,
    citations,
    importMaterial,
    waitForImport,
    importFailure,
    validateImport,
} from "../features/materials/materials";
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
    expect(jobStatus(job)).toBe("失败");
    expect(citations({ citations: ["p1"], sources: [{ id: "p1", title: "讲义", location: "第 3 页" }] })).toEqual([
        "讲义 · 第 3 页",
    ]);
    expect(citations({ citations: ["p2"] })).toEqual(["p2"]);
});

it("拒绝同时提交两种内容、错误类型及超限 PDF", () => {
    const file = { name: "lectures.PDF", size: 20971520 } as File;
    const targets = ["chapter:ds"];
    expect(() => validateImport(targets, "", file)).not.toThrow();
    expect(() => validateImport(targets, "草稿", file)).toThrow("分开导入");
    expect(() => validateImport(targets, "", { ...file, size: file.size + 1 })).toThrow("20 MiB");
    expect(() => validateImport(targets, "", { ...file, name: "notes.txt" })).toThrow("请选择 PDF");
});

describe("资料关联与筛选", () => {
    const catalog = {
        chapters: {
            a: { name: "数据结构 · 第一章", points: ["x", "y"] },
            b: { name: "数据结构 · 第二章", points: ["y"] },
            c: { name: "旧目录", points: [] },
        },
        points: { x: "链表", y: "顺序表", z: "栈" },
    };
    it("层级目录保留独立知识点，共用节点不产生重复键", () => {
        const tree = targetTree(catalog);
        expect(tree[0]).toMatchObject({ key: "chapter:a", children: [{ key: "point:x" }, { key: "point:y" }] });
        expect(tree[1]).toMatchObject({ children: [] });
        expect(tree[3]).toEqual({ key: "point:z", label: "栈" });
        expect(subjectGroups(catalog).get("数据结构")).toEqual(["a", "b"]);
    });
    it("章和点独立匹配，历史资料保留名称和未知目标", () => {
        const doc = { targets: ["point:x", "chapter:b", "point:gone"] };
        expect(targetNames(doc, catalog)).toEqual(["链表", "数据结构 · 第二章", "point:gone"]);
        expect(matchesChapter(doc, "a", catalog)).toBe(true);
        expect(matchesChapter(doc, "b", catalog)).toBe(true);
        expect(matchesChapter(doc, "c", catalog)).toBe(false);
        const legacy = { targets: [], knowledge_id: "y" };
        expect(matchesChapter(legacy, "a", catalog)).toBe(true);
        expect(targetNames(legacy, catalog)).toEqual(["顺序表"]);
        expect(matchesChapter(legacy, "", catalog)).toBe(true);
    });
});

describe("导入任务确认", () => {
    const job = { id: "abc", kind: "import", status: "queued", result: {} };
    it("排队和处理中均继续查询同一任务", async () => {
        vi.useFakeTimers();
        try {
            const call = vi
                .fn()
                .mockResolvedValueOnce({ ...job, status: "running" })
                .mockResolvedValueOnce({ ...job, status: "succeeded" });
            const result = waitForImport(call, job, new AbortController().signal);
            await vi.advanceTimersByTimeAsync(2 * pollIntervalMs.materialImport);
            await expect(result).resolves.toMatchObject({ status: "succeeded" });
            expect(call.mock.calls).toEqual([["/jobs/abc"], ["/jobs/abc"]]);
        } finally {
            vi.useRealTimers();
        }
    });
    it("超时后停止查询", async () => {
        vi.useFakeTimers();
        try {
            const call = vi.fn().mockResolvedValue(job);
            const result = expect(waitForImport(call, job, new AbortController().signal)).rejects.toThrow("稍后查询");
            await vi.advanceTimersByTimeAsync(120000);
            await result;
            expect(call).toHaveBeenCalledTimes(120000 / pollIntervalMs.materialImport);
        } finally {
            vi.useRealTimers();
        }
    });
    it("离开页面后停止请求", async () => {
        const call = vi.fn();
        const controller = new AbortController();
        controller.abort();
        await expect(waitForImport(call, job, controller.signal)).rejects.toThrow();
        expect(call).not.toHaveBeenCalled();
    });
    it("展示失败和取消原因", () => {
        expect(importFailure({ ...job, status: "failed", result: { error: "无有效文字" } })).toBe("无有效文字");
        expect(importFailure({ ...job, status: "failed", error: { message: "文件受损" } })).toBe("文件受损");
        expect(importFailure({ ...job, status: "cancelled" })).toContain("取消");
        expect(importFailure({ ...job, status: "failed" })).toContain("导入失败");
    });
});

it("按检索排名取前三条不同的可用来源，未授权时不选", () => {
    const hit = (id: string, allowed = true) => ({ id, external_processing_allowed: allowed });
    expect(recommendedSources([hit("d", false), hit("b"), hit("b"), hit("a"), hit("e"), hit("c")])).toEqual([
        "b",
        "a",
        "e",
    ]);
    expect(recommendedSources([hit("private", false)])).toEqual([]);
    expect(recommendedSources([])).toEqual([]);
});

it("在线解析缺少许可时拒绝提交，本地解析忽略残留的在线许可", async () => {
    const call = vi.fn().mockResolvedValue({});
    const input = {
        title: "讲义",
        text: "",
        targets: ["chapter:ds"],
        file: new File(["pdf"], "notes.pdf"),
        permissions: { embedding: true, explanation: false, practice: false },
    };
    await expect(importMaterial(call, { ...input, parser: "mineru" })).rejects.toThrow("授权");
    expect(call).not.toHaveBeenCalled();
    await importMaterial(call, { ...input, allowMineru: true });
    const body = call.mock.calls[0][2] as FormData;
    expect(body.get("parser")).toBe("local");
    expect(body.get("allow_mineru")).toBe("false");
    expect(body.get("embedding_allowed")).toBe("true");
});
