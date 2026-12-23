import { expect, it } from "vitest";
import { questionHistory } from "../features/materials/questionHistory";
const first = {
    id: "a",
    query: "原问题",
    knowledge_id: "p",
    kind: "live_explanation",
    status: "succeeded",
    result: {},
};
const next = { ...first, id: "b", query: "第二问", previous_job_id: "a", status: "running" };
it("仅按上一轮编号回溯，旧问答独立展示", () => {
    const jobs = [next, { ...next, id: "c" }, first];
    expect(questionHistory(jobs, "b").turns.map((t) => t.text)).toEqual(["原问题", "第二问"]);
    expect(questionHistory(jobs, "a")).toEqual({ turns: [{ id: "a", scope: "p", text: "原问题" }], partial: false });
});
it("已撤销或超出记录范围的问答不恢复", () => {
    const revoked = { ...first, query: null };
    expect(questionHistory([revoked], "a").turns).toHaveLength(0);
    expect(questionHistory([next, revoked], "b").partial).toBe(true);
    expect(questionHistory([next], "b").turns).toHaveLength(1);
});
it("无效循环不会重复展开，其他类型任务不可恢复", () => {
    expect(questionHistory([{ ...next, previous_job_id: "b" }], "b").turns).toHaveLength(1);
    expect(questionHistory([{ ...first, kind: "import" }], "a").turns).toHaveLength(0);
});
