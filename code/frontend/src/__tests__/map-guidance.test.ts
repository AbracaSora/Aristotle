import { expect, it } from "vitest";
import { directory, resumePoint } from "../features/map/journey";
import { practiceAction, practiceHint, prerequisiteTags, reachablePrerequisite } from "../features/map/mapGuidance";
import type { CourseProgress } from "../features/map/course";

const row: CourseProgress = {
    knowledge_id: "a",
    status: "available",
    unlocked: true,
    total_count: 3,
    completed_count: 0,
    latest_correct_count: 0,
    required_correct_count: 2,
    prerequisite_qualified: false,
    ai_test_eligible: false,
    unmet_prerequisite_ids: [],
};
const a = { id: "a", name: "起点", description: "", prerequisite_ids: [] };
const b = { ...a, id: "b", prerequisite_ids: ["a"] };
const c = { ...a, id: "c", prerequisite_ids: ["b"] };
const catalog = directory([
    {
        id: "ds",
        name: "数据结构",
        chapters: [
            { id: "one", name: "第一章", knowledge_points: [a] },
            { id: "two", name: "第二章", knowledge_points: [b, c] },
        ],
    },
]);
const partial = { ...row, completed_count: 1 };
const passed: CourseProgress = {
    ...row,
    status: "mastered",
    completed_count: 3,
    latest_correct_count: 1,
    ai_test_eligible: true,
};
const qualified = { ...passed, latest_correct_count: 2, prerequisite_qualified: true };
const locked: CourseProgress = {
    ...row,
    knowledge_id: "b",
    status: "locked",
    unlocked: false,
    unmet_prerequisite_ids: ["a"],
};

it("地图未做完时不展示剩余题数和先修门槛", () => {
    expect(practiceHint(row)).toBe("");
    expect(practiceHint({ ...partial, completed_count: 2, latest_correct_count: 2 })).toBe("");
});

it("小测通过后不再提示订正", () => {
    expect(practiceAction(passed)).toBe("复习");
    expect(practiceHint(passed)).toBe("");
    expect(resumePoint(catalog, { a: passed }, "a")?.point).toBe(a);
    expect(practiceAction(qualified)).toBe("复习");
    expect(resumePoint(catalog, { a: qualified }, "a")?.point).toBe(a);
    expect(practiceHint({ ...qualified, status: "completed" })).toContain("通过最终小测");
});

it("地图只恢复上次学习的位置，不自动推荐其他知识点", () => {
    expect(practiceAction(row)).toBe("开始学习");
    expect(practiceAction(partial)).toBe("继续学习");
    const rows = { a: row, b: { ...partial, knowledge_id: "b" }, c: { ...row, knowledge_id: "c" } };
    expect(resumePoint(catalog, rows, "")).toBeUndefined();
    expect(resumePoint(catalog, rows, "b")?.point).toBe(b);
    expect(resumePoint(catalog, { ...rows, b: { ...qualified, knowledge_id: "b" } }, "b")?.point).toBe(b);
});

it("沿未达标先修跨章找到可练习点，优先推荐直接可练的前驱", () => {
    const rows = { a: row, b: locked, c: { ...locked, knowledge_id: "c", unmet_prerequisite_ids: ["b"] } };
    expect(reachablePrerequisite(c, catalog, rows)).toEqual(catalog.get("a"));
    expect(reachablePrerequisite(c, catalog, { ...rows, b: partial })).toEqual(catalog.get("b"));
    expect(
        reachablePrerequisite(c, catalog, { ...rows, c: { ...rows.c, unmet_prerequisite_ids: [] } }),
    ).toBeUndefined();
    expect(reachablePrerequisite(a, catalog, rows)).toBeUndefined();
});

it("缺失、无题、异常依赖和循环不可创建练习或引导到不存在的点", () => {
    const empty = { ...row, total_count: 0 };
    expect(practiceAction(empty)).toBe("");
    expect(practiceHint(locked)).toBe("");
    expect(practiceAction()).toBe("");
    expect(resumePoint(catalog, { a: empty, b: locked }, "a")).toBeUndefined();
    expect(reachablePrerequisite(b, catalog, { a: empty, b: locked })).toBeUndefined();
    const cycle = { ...a, prerequisite_ids: ["b", "missing"] };
    const missing = { ...locked, knowledge_id: "a", unmet_prerequisite_ids: ["b", "missing", "c"] };
    expect(reachablePrerequisite(cycle, catalog, { a: missing, b: locked, c: row })).toBeUndefined();
});

it("已开放显示全部先修，未解锁只显示服务端确认未达标的先修", () => {
    const point = { ...c, prerequisite_ids: ["a", "b"] };
    const rows = { a: qualified, b: passed, c: row };
    expect(prerequisiteTags(a, rows)).toEqual([]);
    expect(prerequisiteTags(point, rows)).toEqual([
        { id: "a", qualified: true },
        { id: "b", qualified: false },
    ]);
    expect(prerequisiteTags(point, { ...rows, c: { ...locked, unmet_prerequisite_ids: ["b", "x"] } })).toEqual([
        { id: "b", qualified: false },
    ]);
    expect(prerequisiteTags(point, {})).toEqual([]);
});

it("原分不能代替独立答对数或后端小测资格", () => {
    const done: CourseProgress = { ...row, status: "completed", completed_count: 3, latest_correct_count: 2 };
    expect(practiceAction(done)).toBe("订正练习");
    expect(practiceHint(done)).toContain("补证");
    expect(practiceHint({ ...done, latest_correct_count: 1 })).toBe(practiceHint(done));
    expect(practiceHint({ ...done, prerequisite_qualified: true })).toContain("错题");
    const eligible = { ...done, ai_test_eligible: true };
    expect(practiceAction(eligible)).toBe("继续学习");
    expect(practiceHint(eligible)).toContain("可参加小测");
});
