import { expect, it } from "vitest";
import { recordRows } from "../features/materials/materialRecords";
import type { Job } from "../features/materials/materials";

const ctx = {
    titles: new Map([
        ["one", "栈笔记"],
        ["two", "队列讲义"],
    ]),
    catalog: { points: { p: "线性表" }, chapters: {} },
};
const saved: Job = {
    kind: "import",
    id: "a",
    status: "succeeded",
    created_at: 1,
    result: { material_id: "one", chunk_count: 3, skipped_pages: ["第 2 页"] },
};
const index: Job = {
    kind: "live_index",
    id: "b",
    status: "failed",
    material_id: "one",
    created_at: 3,
    result: { error: "服务不可用" },
};

it("检索失败不会覆盖已导入的片段和跳过页", () => {
    const rows = recordRows([index, saved], ctx);
    expect(rows).toHaveLength(1);
    expect(rows[0]).toMatchObject({
        title: "栈笔记",
        summary: "已保存 3 个文字片段",
        status: "failed",
        reason: "服务不可用",
        skipped: "第 2 页",
        job: { status: "succeeded" },
    });
});
it.each(["queued", "running"])("准备中的语义检索合并到资料并替代旧失败 %s", (status) => {
    const rows = recordRows([{ ...index, id: "new", status, result: {} }, index, saved], ctx);
    expect(rows).toHaveLength(1);
    expect(rows[0]).toMatchObject({ status, hint: "正在准备语义检索", reason: "" });
});
it.each(["succeeded", "cancelled"])("最新索引结束后不再展示旧提示 %s", (status) => {
    const rows = recordRows([{ ...index, id: "new", status }, index, saved], ctx);
    expect(rows).toEqual(recordRows([saved], ctx));
});
it("其他资料和没有资料编号的任务不合并到当前导入", () => {
    const independent = { ...index, material_id: null, knowledge_id: "p", id: "scope", created_at: 2 };
    const rows = recordRows([{ ...index, material_id: "two" }, independent, saved], ctx);
    expect(rows.map((r) => r.title)).toEqual(["队列讲义", "线性表", "栈笔记"]);
    expect(rows[0].text).toBe("服务不可用");
    expect(rows[2].status).toBe("succeeded");
});
it("资料已删除时不再提示检索异常", () => {
    const result = { material_id: "one", source_deleted: true };
    const rows = recordRows([index, { ...saved, result }], ctx);
    expect(rows).toHaveLength(1);
    expect(rows[0]).toMatchObject({ summary: "资料已删除", hint: "" });
});
it("问答只展示命中引用的标题和位置，依据不足时标明原因", () => {
    const job = {
        ...saved,
        kind: "live_explanation",
        knowledge_id: "p",
        result: {
            answer: "回答",
            citations: ["y"],
            sources: [
                { id: "x", title: "无关" },
                { id: "y", title: "队列", location: "第 3 页" },
            ],
        },
    };
    expect(recordRows([job], ctx)[0]).toMatchObject({
        title: "队列",
        summary: "已生成回答 · 引用 1 条来源",
        refs: ["队列 · 第 3 页"],
    });
    expect(recordRows([{ ...job, result: { insufficient_evidence: true } }], ctx)[0]).toMatchObject({
        title: "线性表",
        summary: "资料依据不足",
    });
});
