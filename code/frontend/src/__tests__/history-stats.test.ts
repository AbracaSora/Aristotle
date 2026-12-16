import { describe, expect, it, vi } from "vitest";
import { loadHistoryStats } from "../features/records/historyStats";
import type { HistoryPage } from "../types";

describe("学习记录统计", () => {
    it("跨页统计重复作答，按每道题的知识点划分科目", async () => {
        const first = {
            total: 3,
            items: [{ id: "1", task_id: "t", question_key: "q", level: "apply", correct: true }],
        } as HistoryPage;
        const call = vi.fn(async (path: string) => {
            if (path.startsWith("/history?"))
                return {
                    items: [
                        { ...first.items[0], id: "2", correct: false },
                        { id: "3", task_id: "t", question_key: "other", level: "understand", correct: false },
                    ],
                };
            if (path === "/subjects") return [];
            if (path === "/tasks/t")
                return {
                    questions: [
                        { key: "q", knowledge_id: "DS-basics" },
                        { key: "other", knowledge_id: "unknown" },
                    ],
                };
            throw new Error(path);
        });
        const result = await loadHistoryStats(
            first,
            <T>(path: string) => call(path) as Promise<T>,
            () => true,
        );
        expect(result.accuracy).toContainEqual({ label: "应用", correct: 1, total: 2, rate: 0.5 });
        expect(result.accuracy).toContainEqual({ label: "理解", correct: 0, total: 1, rate: 0 });
        expect(result.accuracy).toContainEqual({ label: "记忆", correct: 0, total: 0, rate: null });
        const ds = result.subjectAccuracy.find((s) => s.name === "数据结构");
        expect(ds).toMatchObject({ correct: 1, total: 2 });
        expect(ds?.chapters).toContainEqual({ label: "基本概念", correct: 1, total: 2 });
        expect(result.total).toBe(3);
        expect(Object.fromEntries(result.subjects)).toMatchObject({ 数据结构: 2, 未归类: 1 });
        expect(Object.fromEntries(result.levels)).toMatchObject({ 应用: 2, 理解: 1, 评价: 0 });
        expect(call.mock.calls.filter(([path]) => path === "/tasks/t")).toHaveLength(1);
    });
});
