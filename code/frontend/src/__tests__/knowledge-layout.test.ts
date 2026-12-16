import { describe, expect, it } from "vitest";
import { chapterEdges, reachablePrerequisite } from "../features/map/mapGuidance";
import { directory } from "../features/map/journey";
import type { CourseProgress } from "../features/map/course";

function point(id: string, ...prerequisite_ids: string[]) {
    return { id, name: id, description: "", prerequisite_ids };
}
const nodes = [
    point("linear"),
    point("stack", "linear"),
    point("queue", "linear"),
    point("application", "stack", "queue"),
];

describe("正式课程先修关系", () => {
    it("多个先修点都指向后续知识点", () => {
        expect(chapterEdges(nodes).filter(([, to]) => to === "application")).toEqual([
            ["stack", "application"],
            ["queue", "application"],
        ]);
    });
    it("刷新改变输入顺序后仍保留相同的有向边", () => {
        expect(chapterEdges([...nodes].reverse()).sort()).toEqual(chapterEdges(nodes).sort());
    });
    it("只连接真实前驱和后继，不虚构兄弟节点依赖", () => {
        expect(chapterEdges(nodes).filter((edge) => edge.includes("stack"))).toEqual([
            ["linear", "stack"],
            ["stack", "application"],
        ]);
    });
    it("遇到循环先修关系时停止查找，不提供无效解锁入口", () => {
        const a = point("a", "b"),
            b = point("b", "a");
        const catalog = directory([
            { id: "s", name: "s", chapters: [{ id: "c", name: "c", knowledge_points: [a, b] }] },
        ]);
        const locked = (id: string, parent: string): CourseProgress => ({
            knowledge_id: id,
            total_count: 1,
            completed_count: 0,
            latest_correct_count: 0,
            required_correct_count: 1,
            unlocked: false,
            ai_test_eligible: false,
            status: "locked",
            unmet_prerequisite_ids: [parent],
        });
        expect(reachablePrerequisite(a, catalog, { a: locked("a", "b"), b: locked("b", "a") })).toBeUndefined();
    });
    it("不为缺失的边界节点创建假连线", () => {
        expect(chapterEdges([point("stack", "outside")])).toEqual([]);
    });
});
